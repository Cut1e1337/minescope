"""SQLite: схема і допоміжні функції."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from .classify import CLASSIFIER_VERSION, classify, mc_score, niche_match
from .config import DB_PATH

_local = threading.local()
_write_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY,
    title TEXT,
    description TEXT,
    channel_id TEXT,
    channel_title TEXT,
    published_at INTEGER,
    published_exact INTEGER DEFAULT 0,
    duration INTEGER,
    view_count INTEGER,
    views_exact INTEGER DEFAULT 0,
    like_count INTEGER,
    comment_count INTEGER,
    tags TEXT,
    categories TEXT,
    primary_cat TEXT,
    yt_category TEXT,
    language TEXT,
    is_short INTEGER DEFAULT 0,
    is_music INTEGER DEFAULT 0,
    music TEXT,
    chapters INTEGER,
    first_seen INTEGER,
    last_seen INTEGER,
    enriched_at INTEGER,
    sources TEXT
);
CREATE INDEX IF NOT EXISTS idx_videos_pub ON videos(published_at);
CREATE INDEX IF NOT EXISTS idx_videos_views ON videos(view_count);
CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id);
CREATE INDEX IF NOT EXISTS idx_videos_primary ON videos(primary_cat);

CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY,
    title TEXT,
    handle TEXT,
    subscribers INTEGER,
    avatar TEXT,
    verified INTEGER,
    country TEXT,
    video_count INTEGER,
    total_views INTEGER,
    description TEXT,
    first_seen INTEGER,
    last_seen INTEGER,
    updated_at INTEGER
);

CREATE TABLE IF NOT EXISTS video_snapshots (
    video_id TEXT,
    ts INTEGER,
    views INTEGER,
    likes INTEGER,
    comments INTEGER,
    PRIMARY KEY (video_id, ts)
);

CREATE TABLE IF NOT EXISTS channel_snapshots (
    channel_id TEXT,
    ts INTEGER,
    subscribers INTEGER,
    PRIMARY KEY (channel_id, ts)
);

CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    kind TEXT,
    title TEXT,
    input TEXT,
    thumb TEXT,
    created_at INTEGER,
    status TEXT,
    result TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at INTEGER,
    finished_at INTEGER,
    status TEXT,
    depth TEXT,
    videos INTEGER,
    new_videos INTEGER,
    message TEXT
);
"""


def _connect() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.execute("PRAGMA foreign_keys=OFF")
    # LIKE у SQLite не знає регістру кирилиці — даємо Python-функцію
    c.create_function("ulower", 1, lambda s: s.lower() if isinstance(s, str) else s, deterministic=True)
    return c


def get() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        c = _connect()
        _local.conn = c
    return c


@contextmanager
def conn():
    """Транзакція: комміт при успіху, відкат при помилці."""
    c = get()
    with _write_lock:
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


MIGRATIONS = [
    ("videos", "mc", "INTEGER"),               # релевантність до активної ніші: 2 точно, 1 схоже, 0 невідомо, -1 ні
    ("videos", "is_mc", "INTEGER DEFAULT 1"),  # підсумок з урахуванням каналу; лише такі відео йдуть у статистику
]


def init() -> None:
    c = get()
    c.executescript(SCHEMA)
    added = False
    for table, col, typ in MIGRATIONS:
        cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            added = True
    c.execute("CREATE INDEX IF NOT EXISTS idx_videos_mc ON videos(is_mc, published_at)")
    # Задачі живуть у памʼяті процесу: «running» з минулого запуску — це перерваний збір
    c.execute("UPDATE runs SET status = 'interrupted', finished_at = COALESCE(finished_at, started_at), "
              "message = COALESCE(message, 'Перервано: програму закрили під час збору') WHERE status = 'running'")
    c.commit()
    if added or c.execute("SELECT 1 FROM videos WHERE mc IS NULL LIMIT 1").fetchone():
        recompute_relevance(full=True)
    ver = c.execute("SELECT value FROM settings WHERE key = 'classifier_version'").fetchone()
    if not ver or str(ver[0]) != str(CLASSIFIER_VERSION):
        apply_niche()  # правила категорій і релевантності могли змінитися
        with conn() as cc:
            cc.execute("INSERT INTO settings(key, value) VALUES('classifier_version', ?) "
                       "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(CLASSIFIER_VERSION),))
    elif niche_outdated():
        apply_niche()


def _niche_signature() -> str:
    """Відбиток активної ніші: змінився — категорії й релевантність треба перерахувати."""
    from . import niches
    p = niches.active()
    raw = jdump([p["key"], p["match"], p.get("exclude"), p.get("vocab"), p.get("categories"), sorted(p.get("extra_categories") or {})])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def niche_outdated() -> bool:
    r = get().execute("SELECT value FROM settings WHERE key = 'classified_niche'").fetchone()
    return not r or r[0] != _niche_signature()


def apply_niche() -> dict:
    """Після зміни ніші: нові категорії і нове «своє/чуже» для всіх відео в базі.

    Відео інших ніш з бази не видаляються — вони просто не потрапляють у статистику,
    тож при поверненні до попередньої ніші дані знову зʼявляться.
    """
    n = reclassify_all()
    rel = recompute_relevance(full=True)
    with conn() as cc:
        cc.execute("INSERT INTO settings(key, value) VALUES('classified_niche', ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (_niche_signature(),))
    return {"reclassified": n, **rel}


def reclassify_all() -> int:
    """Після оновлення правил ніш перераховуємо ніші всіх відео."""
    c = get()
    with _write_lock:
        rs = c.execute("SELECT id, title, tags, description, yt_category FROM videos").fetchall()
        upd = []
        for r in rs:
            cats, primary = classify(r["title"] or "", jload(r["tags"], []) or [], r["description"] or "", r["yt_category"])
            upd.append((jdump(cats), primary, int("music" in cats), r["id"]))
        c.executemany("UPDATE videos SET categories = ?, primary_cat = ?, is_music = ? WHERE id = ?", upd)
        c.commit()
    return len(upd)


def now() -> int:
    return int(time.time())


def jdump(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def jload(s, default=None):
    if s is None or s == "":
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


def rows(sql: str, params=()) -> list[dict]:
    return [dict(r) for r in get().execute(sql, params).fetchall()]


def one(sql: str, params=()) -> dict | None:
    r = get().execute(sql, params).fetchone()
    return dict(r) if r else None


def scalar(sql: str, params=(), default=None):
    r = get().execute(sql, params).fetchone()
    if not r:
        return default
    v = r[0]
    return default if v is None else v


# ---------------------------------------------------------------- videos

VIDEO_FIELDS = (
    "title", "description", "channel_id", "channel_title", "published_at", "published_exact",
    "duration", "view_count", "views_exact", "like_count", "comment_count", "tags",
    "categories", "primary_cat", "yt_category", "language", "is_short", "is_music", "music",
    "chapters", "enriched_at",
)


def upsert_video(c: sqlite3.Connection, v: dict, source: str | None = None) -> bool:
    """Додає або оновлює відео, акуратно поєднуючи точні та приблизні дані.

    Повертає True, якщо відео нове.
    """
    ts = now()
    old = c.execute("SELECT * FROM videos WHERE id = ?", (v["id"],)).fetchone()
    if old is None:
        data = {k: v.get(k) for k in VIDEO_FIELDS}
        for k in ("tags", "categories", "music"):
            if isinstance(data.get(k), (list, dict)):
                data[k] = jdump(data[k])
        data["first_seen"] = ts
        data["last_seen"] = ts
        data["sources"] = jdump([source] if source else [])
        data["mc"] = _mc_of(data)
        data["is_mc"] = 1 if data["mc"] >= 1 else 0
        cols = ["id"] + list(data)
        c.execute(
            f"INSERT INTO videos({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
            [v["id"]] + list(data.values()),
        )
        return True

    old = dict(old)
    upd: dict = {}
    for k in VIDEO_FIELDS:
        if k not in v or v[k] is None:
            continue
        nv = v[k]
        if k in ("tags", "categories", "music") and isinstance(nv, (list, dict)):
            nv = jdump(nv)
        if k == "published_at":
            # точну дату не перезаписуємо приблизною
            if old.get("published_exact") and not v.get("published_exact"):
                continue
        if k == "published_exact" and old.get("published_exact") and not nv:
            continue
        if k == "view_count":
            if not v.get("views_exact") and old.get("view_count") and nv < old["view_count"]:
                continue
        if k == "views_exact" and not nv and old.get("views_exact"):
            # приблизні дані не скидають прапорець, якщо значення не зросло
            if (v.get("view_count") or 0) <= (old.get("view_count") or 0):
                continue
        if k == "description" and old.get("enriched_at") and not v.get("enriched_at"):
            # повний опис з детальних даних не замінюємо коротким фрагментом з пошуку
            continue
        if k in ("categories", "primary_cat", "is_music", "is_short", "language") and old.get("enriched_at") and not v.get("enriched_at"):
            continue
        upd[k] = nv
    srcs = jload(old.get("sources"), []) or []
    if source and source not in srcs:
        srcs = (srcs + [source])[-12:]
        upd["sources"] = jdump(srcs)
    upd["last_seen"] = ts
    if any(k in upd for k in ("title", "tags", "description", "channel_title", "sources")) or old.get("mc") is None:
        mc = _mc_of({**old, **upd})
        if mc != old.get("mc"):
            upd["mc"] = mc
            if mc >= 1:
                upd["is_mc"] = 1
            elif mc < 0:
                upd["is_mc"] = 0
    sets = ", ".join(f"{k} = ?" for k in upd)
    c.execute(f"UPDATE videos SET {sets} WHERE id = ?", list(upd.values()) + [v["id"]])
    return False


def _mc_of(row: dict) -> int:
    return mc_score(row.get("title") or "", jload(row.get("tags"), []) or [], row.get("description") or "",
                    row.get("channel_title") or "", jload(row.get("sources"), []) or [])


def recompute_relevance(full: bool = False) -> dict:
    """Перераховує, які відео справді з активної ніші.

    Відео без явних ознак (mc = 0) зараховуються, якщо їхній канал — канал цієї ніші: щонайменше 2 відео
    з явною згадкою і половина відео схожі на тему, або тема в назві чи описі каналу.
    """
    c = get()
    with _write_lock:
        if full:
            rs = c.execute("SELECT id, title, tags, description, channel_title, sources FROM videos").fetchall()
            c.executemany("UPDATE videos SET mc = ? WHERE id = ?", [(_mc_of(dict(r)), r["id"]) for r in rs])
        per: dict = {}
        for cid, mc in c.execute("SELECT channel_id, mc FROM videos WHERE channel_id IS NOT NULL AND channel_id != ''"):
            n, s_, p_ = per.get(cid, (0, 0, 0))
            per[cid] = (n + 1, s_ + (1 if mc == 2 else 0), p_ + (1 if (mc or 0) >= 1 else 0))
        mc_channels = {cid for cid, (n, s_, p_) in per.items() if s_ >= 2 and p_ / n >= 0.5}
        for r in c.execute("SELECT id, title, description FROM channels"):
            if niche_match(r["title"] or "") or niche_match((r["description"] or "")[:1500]):
                mc_channels.add(r["id"])
        upd = []
        kept = dropped = 0
        for r in c.execute("SELECT id, channel_id, mc, is_mc FROM videos").fetchall():
            mc = r["mc"] or 0
            val = 1 if mc >= 1 or (mc == 0 and r["channel_id"] in mc_channels) else 0
            kept += val
            dropped += 1 - val
            if val != r["is_mc"]:
                upd.append((val, r["id"]))
        c.executemany("UPDATE videos SET is_mc = ? WHERE id = ?", upd)
        c.commit()
    return {"kept": kept, "dropped": dropped, "changed": len(upd), "mc_channels": len(mc_channels)}


def add_video_snapshot(c: sqlite3.Connection, vid: str, views, likes=None, comments=None, min_gap=3 * 3600) -> None:
    if views is None:
        return
    ts = now()
    last = c.execute("SELECT ts, views FROM video_snapshots WHERE video_id = ? ORDER BY ts DESC LIMIT 1", (vid,)).fetchone()
    if last and ts - last["ts"] < min_gap:
        if views > (last["views"] or 0):
            c.execute(
                "UPDATE video_snapshots SET views = ?, likes = COALESCE(?, likes), comments = COALESCE(?, comments) "
                "WHERE video_id = ? AND ts = ?",
                (views, likes, comments, vid, last["ts"]),
            )
        return
    c.execute(
        "INSERT OR REPLACE INTO video_snapshots(video_id, ts, views, likes, comments) VALUES(?,?,?,?,?)",
        (vid, ts, views, likes, comments),
    )


# ---------------------------------------------------------------- channels

def upsert_channel(c: sqlite3.Connection, ch: dict) -> None:
    if not ch.get("id"):
        return
    ts = now()
    old = c.execute("SELECT * FROM channels WHERE id = ?", (ch["id"],)).fetchone()
    fields = ("title", "handle", "subscribers", "avatar", "verified", "country", "video_count", "total_views", "description")
    if old is None:
        data = {k: ch.get(k) for k in fields}
        data.update(first_seen=ts, last_seen=ts, updated_at=ts if ch.get("subscribers") is not None else None)
        cols = ["id"] + list(data)
        c.execute(
            f"INSERT INTO channels({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
            [ch["id"]] + list(data.values()),
        )
    else:
        upd = {k: ch[k] for k in fields if ch.get(k) is not None}
        upd["last_seen"] = ts
        if ch.get("subscribers") is not None:
            upd["updated_at"] = ts
        sets = ", ".join(f"{k} = ?" for k in upd)
        c.execute(f"UPDATE channels SET {sets} WHERE id = ?", list(upd.values()) + [ch["id"]])
    subs = ch.get("subscribers")
    if subs is not None:
        last = c.execute(
            "SELECT ts, subscribers FROM channel_snapshots WHERE channel_id = ? ORDER BY ts DESC LIMIT 1", (ch["id"],)
        ).fetchone()
        if last is None or (ts - last["ts"] >= 6 * 3600) or (last["subscribers"] != subs and ts - last["ts"] >= 3600):
            c.execute(
                "INSERT OR REPLACE INTO channel_snapshots(channel_id, ts, subscribers) VALUES(?,?,?)",
                (ch["id"], ts, subs),
            )
