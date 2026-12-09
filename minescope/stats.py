"""Аналітика: топи відео і каналів, тренди, музика, бенчмарки, дайджест для AI."""
from __future__ import annotations

import math
import re
import statistics
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime

from . import db, niches
from .classify import LANG_LABELS, category_def, title_features, tokenize, track_key
from .youtube import PERIODS

_cache: dict = {}
_cache_lock = threading.Lock()
CACHE_TTL = 20


def cached(fn):
    def wrapper(*args, **kwargs):
        key = (fn.__name__, args, tuple(sorted(kwargs.items())))
        now = time.time()
        with _cache_lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < CACHE_TTL:
                return hit[1]
        val = fn(*args, **kwargs)
        with _cache_lock:
            _cache[key] = (now, val)
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:100]:
                    _cache.pop(k, None)
        return val
    wrapper.__name__ = fn.__name__
    return wrapper


def clear_cache():
    with _cache_lock:
        _cache.clear()


def cat_meta(key: str) -> dict:
    m = category_def(key)
    return {"key": key or "other", "label": m["label"], "icon": m["icon"], "color": m["color"]}


def _median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


def _filters(period=None, cat=None, fmt=None, lang=None, q=None, a="v", since=None, until=None):
    cond, params = [f"{a}.is_mc = 1", f"{a}.view_count IS NOT NULL", f"{a}.published_at IS NOT NULL"], []
    now = db.now()
    secs = PERIODS.get(period or "", {}).get("seconds") if period else None
    if since is not None:
        cond.append(f"{a}.published_at >= ?")
        params.append(since)
    elif secs:
        cond.append(f"{a}.published_at >= ?")
        params.append(now - secs)
    if until is not None:
        cond.append(f"{a}.published_at < ?")
        params.append(until)
    if cat and cat != "all":
        if cat == "other":
            cond.append(f"{a}.primary_cat = 'other'")
        else:
            cond.append(f"{a}.categories LIKE ?")
            params.append(f'%"{cat}"%')
    if fmt == "long":
        cond.append(f"{a}.is_short = 0")
    elif fmt == "short":
        cond.append(f"{a}.is_short = 1")
    if lang and lang != "all":
        if lang == "other":
            cond.append(f"COALESCE({a}.language, 'other') NOT IN ('uk','ru','en','es','pt')")
        else:
            cond.append(f"{a}.language = ?")
            params.append(lang)
    if q:
        cond.append(f"(ulower({a}.title) LIKE ? OR ulower({a}.channel_title) LIKE ?)")
        params += [f"%{q.lower()}%"] * 2
    return " AND ".join(cond), params


def _video_out(r: dict, now: int) -> dict:
    age_h = max((now - (r.get("published_at") or now)) / 3600.0, 1.0)
    views = r.get("view_count") or 0
    likes, comments = r.get("like_count"), r.get("comment_count")
    eng = None
    if views >= 100 and likes is not None:
        eng = round(100.0 * ((likes or 0) + (comments or 0)) / views, 2)
    subs = r.get("ch_subs")
    cats = db.jload(r.get("categories"), []) or [r.get("primary_cat") or "other"]
    return {
        "id": r["id"],
        "title": r.get("title"),
        "url": f"https://www.youtube.com/{'shorts/' if r.get('is_short') else 'watch?v='}{r['id']}",
        "thumb": f"https://i.ytimg.com/vi/{r['id']}/mqdefault.jpg",
        "channel_id": r.get("channel_id"),
        "channel_title": r.get("channel_title"),
        "channel_subs": subs,
        "channel_avatar": r.get("ch_avatar"),
        "published_at": r.get("published_at"),
        "published_exact": bool(r.get("published_exact")),
        "age_hours": round(age_h, 1),
        "duration": r.get("duration"),
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagement": eng,
        "velocity": round(views / age_h, 1),
        "viral": round(views / subs, 2) if subs and subs >= 1000 else None,
        "is_short": bool(r.get("is_short")),
        "language": r.get("language"),
        "primary_cat": cat_meta(r.get("primary_cat") or "other"),
        "categories": [c for c in cats if c],
    }


METRIC_SQL = {
    "views": "v.view_count",
    "likes": "v.like_count",
    "comments": "v.comment_count",
    "engagement": "CASE WHEN v.view_count >= 1000 AND v.like_count IS NOT NULL THEN (COALESCE(v.like_count,0) + COALESCE(v.comment_count,0)) * 1.0 / v.view_count END",
    "velocity": "v.view_count * 1.0 / MAX((:now - v.published_at) / 3600.0, 1.0)",
    "subscribers": "ch.subscribers",
    "viral": "CASE WHEN ch.subscribers >= 1000 THEN v.view_count * 1.0 / ch.subscribers END",
}


@cached
def top_videos(period="week", metric="views", cat="all", fmt="all", lang="all", q="", limit=50, offset=0) -> dict:
    now = db.now()
    where, params = _filters(period, cat, fmt, lang, q)
    order = METRIC_SQL.get(metric, METRIC_SQL["views"]).replace(":now", str(now))
    sql = f"""
        SELECT v.*, ch.subscribers AS ch_subs, ch.avatar AS ch_avatar
        FROM videos v LEFT JOIN channels ch ON ch.id = v.channel_id
        WHERE {where} AND ({order}) IS NOT NULL
        ORDER BY {order} DESC, v.view_count DESC
        LIMIT ? OFFSET ?
    """
    rs = db.rows(sql, params + [int(limit), int(offset)])
    total = db.scalar(
        f"SELECT COUNT(*) FROM videos v LEFT JOIN channels ch ON ch.id = v.channel_id WHERE {where} AND ({order}) IS NOT NULL",
        params, 0,
    )
    items = [_video_out(r, now) for r in rs]
    _attach_current_velocity(items)
    for i, it in enumerate(items):
        it["rank"] = offset + i + 1
    return {"items": items, "total": total, "period": period, "metric": metric}


def _attach_current_velocity(items: list[dict]) -> None:
    ids = [it["id"] for it in items]
    if not ids:
        return
    marks = ",".join("?" * len(ids))
    snaps = db.rows(
        f"SELECT video_id, ts, views FROM video_snapshots WHERE video_id IN ({marks}) AND ts > ? ORDER BY ts",
        ids + [db.now() - 3 * 86400],
    )
    by = defaultdict(list)
    for s in snaps:
        by[s["video_id"]].append(s)
    for it in items:
        ss = by.get(it["id"]) or []
        it["current_velocity"] = None
        if len(ss) >= 2:
            a, b = ss[0], ss[-1]
            hours = (b["ts"] - a["ts"]) / 3600
            if hours >= 1 and b["views"] is not None and a["views"] is not None and b["views"] >= a["views"]:
                it["current_velocity"] = round((b["views"] - a["views"]) / hours, 1)


def _sub_growth(ids: list[str], since: int) -> dict:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    snaps = db.rows(
        f"SELECT channel_id, ts, subscribers FROM channel_snapshots WHERE channel_id IN ({marks}) AND ts >= ? ORDER BY ts",
        ids + [since],
    )
    by = defaultdict(list)
    for s in snaps:
        by[s["channel_id"]].append(s)
    out = {}
    for cid, ss in by.items():
        if len(ss) < 2:
            continue
        a, b = ss[0], ss[-1]
        span = (b["ts"] - a["ts"]) / 86400
        if span < 0.9:
            continue
        delta = (b["subscribers"] or 0) - (a["subscribers"] or 0)
        out[cid] = {
            "delta": delta,
            "pct": round(100.0 * delta / a["subscribers"], 2) if a["subscribers"] else None,
            "days": round(span, 1),
        }
    return out


@cached
def top_channels(period="week", metric="views", cat="all", fmt="all", lang="all", q="", limit=50) -> dict:
    now = db.now()
    where, params = _filters(period, cat, fmt, lang, q)
    rs = db.rows(
        f"""
        SELECT v.channel_id AS id, MAX(v.channel_title) AS title, COUNT(*) AS videos, SUM(v.view_count) AS views,
               AVG(v.view_count) AS avg_views, MAX(v.view_count) AS best_views, SUM(v.is_short) AS shorts,
               MAX(v.published_at) AS last_pub,
               ch.subscribers AS subscribers, ch.avatar AS avatar, ch.handle AS handle, ch.verified AS verified
        FROM videos v LEFT JOIN channels ch ON ch.id = v.channel_id
        WHERE {where} AND v.channel_id IS NOT NULL
        GROUP BY v.channel_id
        ORDER BY views DESC
        LIMIT 600
        """,
        params,
    )
    secs = PERIODS.get(period, {}).get("seconds") or 365 * 86400
    growth = _sub_growth([r["id"] for r in rs], now - secs)
    for r in rs:
        r["growth"] = growth.get(r["id"])
        r["avg_views"] = int(r["avg_views"] or 0)
    key = {
        "views": lambda r: r["views"] or 0,
        "subscribers": lambda r: r["subscribers"] if r["subscribers"] is not None else -1,
        "avg_views": lambda r: r["avg_views"] or 0,
        "videos": lambda r: (r["videos"], r["views"] or 0),
        "growth": lambda r: r["growth"]["delta"] if r["growth"] else -10**12,
    }.get(metric, lambda r: r["views"] or 0)
    rs.sort(key=key, reverse=True)
    if metric == "growth":
        with_growth = [r for r in rs if r["growth"]]
        rs = with_growth or rs
    rs = rs[: int(limit)]
    ids = [r["id"] for r in rs]
    if ids:
        marks = ",".join("?" * len(ids))
        best = db.rows(
            f"""
            SELECT channel_id, id, title, view_count, is_short FROM (
              SELECT v.channel_id, v.id, v.title, v.view_count, v.is_short,
                     ROW_NUMBER() OVER (PARTITION BY v.channel_id ORDER BY v.view_count DESC) AS rn
              FROM videos v WHERE {where} AND v.channel_id IN ({marks})
            ) WHERE rn = 1
            """,
            params + ids,
        )
        bmap = {b["channel_id"]: b for b in best}
        cats = db.rows(
            f"SELECT v.channel_id, v.primary_cat, COUNT(*) AS n FROM videos v WHERE {where} AND v.channel_id IN ({marks}) "
            f"GROUP BY v.channel_id, v.primary_cat",
            params + ids,
        )
        cmap: dict = defaultdict(Counter)
        for c in cats:
            cmap[c["channel_id"]][c["primary_cat"] or "other"] += c["n"]
        for r in rs:
            b = bmap.get(r["id"])
            r["best_video"] = {"id": b["id"], "title": b["title"], "views": b["view_count"], "thumb": f"https://i.ytimg.com/vi/{b['id']}/mqdefault.jpg"} if b else None
            top_cat = cmap[r["id"]].most_common(1)
            r["primary_cat"] = cat_meta(top_cat[0][0] if top_cat else "other")
            r["url"] = f"https://www.youtube.com/channel/{r['id']}"
    for i, r in enumerate(rs):
        r["rank"] = i + 1
    return {"items": rs, "period": period, "metric": metric}


# ---------------------------------------------------------------- тренди

PREV_WINDOW = {
    "day": (8 * 86400, 86400),
    "week": (35 * 86400, 7 * 86400),
    "month": (120 * 86400, 30 * 86400),
    "year": (730 * 86400, 365 * 86400),
}

DURATION_BUCKETS = [
    (0, 61, "до 1 хв"),
    (61, 240, "1–4 хв"),
    (240, 480, "4–8 хв"),
    (480, 900, "8–15 хв"),
    (900, 1500, "15–25 хв"),
    (1500, 2400, "25–40 хв"),
    (2400, 10**9, "40+ хв"),
]
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]


def _fetch(period, cat="all", fmt="all", lang="all", since=None, until=None) -> list[dict]:
    where, params = _filters(period, cat, fmt, lang, None, since=since, until=until)
    return db.rows(
        f"""SELECT v.id, v.title, v.view_count, v.like_count, v.comment_count, v.published_at, v.published_exact,
                   v.duration, v.primary_cat, v.categories, v.is_short, v.tags, v.language, v.channel_id, v.channel_title,
                   v.music, v.enriched_at
            FROM videos v WHERE {where}""",
        params,
    )


def _keyword_stats(videos: list[dict]) -> tuple[dict, dict]:
    # [кількість відео, перегляди, канали] — канали потрібні, щоб серія одного автора не видавалась за тренд
    words: dict = defaultdict(lambda: [0, 0, set()])
    phrases: dict = defaultdict(lambda: [0, 0, set()])
    for v in videos:
        toks = tokenize(v["title"])
        views = v["view_count"] or 0
        ch = v.get("channel_id") or v.get("channel_title") or v["id"]
        for w in set(toks):
            e = words[w]
            e[0] += 1
            e[1] += views
            e[2].add(ch)
        for bg in {f"{a} {b}" for a, b in zip(toks, toks[1:]) if a != b}:
            e = phrases[bg]
            e[0] += 1
            e[1] += views
            e[2].add(ch)
    return words, phrases


def _rank_keywords(cur: dict, prev: dict, n_cur: int, n_prev: int, min_count: int, top: int) -> list[dict]:
    out = []
    min_channels = 2 if n_cur < 300 else 3
    for w, (cnt, views, chans) in cur.items():
        if cnt < min_count or len(chans) < min_channels:
            continue
        share = cnt / max(n_cur, 1)
        pcnt = prev.get(w, [0, 0])[0]
        pshare = (pcnt + 0.5) / max(n_prev, 1) if n_prev else None
        growth = round(share / pshare, 2) if pshare else None
        score = views * (0.6 + 0.4 * min(cnt, 20) / 20)
        out.append({"word": w, "videos": cnt, "channels": len(chans), "views": views, "avg_views": int(views / cnt), "growth": growth,
                    "is_new": bool(n_prev and pcnt == 0 and cnt >= max(min_count, 3)), "score": score})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out[:top]


@cached
def trends(period="week", cat="all", fmt="all", lang="all") -> dict:
    now = db.now()
    vids = _fetch(period, cat, fmt, lang)
    n = len(vids)
    prev = []
    if period in PREV_WINDOW:
        a, b = PREV_WINDOW[period]
        prev = _fetch(None, cat, fmt, lang, since=now - a, until=now - b)
    total_views = sum(v["view_count"] or 0 for v in vids)

    # ключові слова і фрази
    cw, cp = _keyword_stats(vids)
    pw, pp = _keyword_stats(prev)
    min_c = 2 if n < 300 else 3
    keywords = _rank_keywords(cw, pw, n, len(prev), min_c, 40)
    phrases = _rank_keywords(cp, pp, n, len(prev), max(3, min_c), 25)
    rising = sorted(
        [k for k in _rank_keywords(cw, pw, n, len(prev), max(3, min_c), 300) if k["growth"] and k["growth"] >= 1.5],
        key=lambda k: (k["growth"] or 0) * math.log10(k["views"] + 10), reverse=True,
    )[:20]

    # ніші (за основною категорією)
    by_cat: dict = defaultdict(list)
    for v in vids:
        by_cat[v["primary_cat"] or "other"].append(v["view_count"] or 0)
    prev_cat: dict = defaultdict(list)
    for v in prev:
        prev_cat[v["primary_cat"] or "other"].append(v["view_count"] or 0)
    niches = []
    for k, views in by_cat.items():
        pv = prev_cat.get(k) or []
        avg = sum(views) / len(views)
        pavg = (sum(pv) / len(pv)) if pv else None
        niches.append({
            **cat_meta(k), "videos": len(views), "views": sum(views), "avg_views": int(avg),
            "median_views": int(_median(views) or 0), "share": round(100.0 * sum(views) / max(total_views, 1), 1),
            "prev_avg": int(pavg) if pavg else None,
            "growth": round(avg / pavg, 2) if pavg else None,
        })
    niches.sort(key=lambda x: x["views"], reverse=True)

    # тривалість
    durations = []
    for lo, hi, label in DURATION_BUCKETS:
        b = [v["view_count"] for v in vids if v["duration"] is not None and lo <= v["duration"] < hi]
        durations.append({"label": label, "videos": len(b), "median_views": int(_median(b) or 0),
                          "avg_views": int(sum(b) / len(b)) if b else 0, "views": sum(b)})

    # час публікації (лише точні дати, локальний час)
    exact = [v for v in vids if v["published_exact"]]
    heat = [[{"n": 0, "views": []} for _ in range(24)] for _ in range(7)]
    for v in exact:
        d = datetime.fromtimestamp(v["published_at"])
        cell = heat[d.weekday()][d.hour]
        cell["n"] += 1
        cell["views"].append(v["view_count"] or 0)
    heatmap = [[{"n": c["n"], "median": int(_median(c["views"]) or 0)} for c in row] for row in heat]
    by_day = []
    for i in range(7):
        vs = [x for c in heat[i] for x in c["views"]]
        by_day.append({"label": WEEKDAYS[i], "videos": len(vs), "median_views": int(_median(vs) or 0)})
    by_hour = []
    for h in range(24):
        vs = [x for i in range(7) for x in heat[i][h]["views"]]
        by_hour.append({"label": f"{h:02d}", "videos": len(vs), "median_views": int(_median(vs) or 0)})
    slots = []
    for i in range(7):
        for h0 in range(0, 24, 3):
            vs = [x for h in range(h0, h0 + 3) for x in heat[i][h]["views"]]
            if len(vs) >= 3:
                slots.append({"day": WEEKDAYS[i], "hours": f"{h0:02d}:00–{h0 + 3:02d}:00", "videos": len(vs),
                              "median_views": int(_median(vs) or 0)})
    slots.sort(key=lambda s: s["median_views"], reverse=True)

    # патерни назв
    title_stats = _title_patterns(vids)

    # мови
    lang_c: dict = defaultdict(lambda: [0, 0])
    for v in vids:
        lg = v["language"] or "other"
        if lg not in ("uk", "ru", "en", "es", "pt"):
            lg = "other"
        lang_c[lg][0] += 1
        lang_c[lg][1] += v["view_count"] or 0
    languages = sorted(
        [{"code": k, "label": LANG_LABELS.get(k, k), "videos": c, "views": vv,
          "share": round(100.0 * vv / max(total_views, 1), 1)} for k, (c, vv) in lang_c.items()],
        key=lambda x: x["views"], reverse=True,
    )

    # формати
    shorts = [v["view_count"] or 0 for v in vids if v["is_short"]]
    longs = [v["view_count"] or 0 for v in vids if not v["is_short"]]
    formats = {
        "shorts": {"videos": len(shorts), "views": sum(shorts), "median_views": int(_median(shorts) or 0)},
        "long": {"videos": len(longs), "views": sum(longs), "median_views": int(_median(longs) or 0)},
    }

    # теги
    tag_c: dict = defaultdict(lambda: [0, 0])
    for v in vids:
        for t in set((db.jload(v["tags"], []) or [])[:25]):
            t = t.strip().lower()
            if 2 <= len(t) <= 40:
                tag_c[t][0] += 1
                tag_c[t][1] += v["view_count"] or 0
    tags = sorted(
        [{"tag": t, "videos": c, "views": vv} for t, (c, vv) in tag_c.items() if c >= 2],
        key=lambda x: (x["videos"], x["views"]), reverse=True,
    )[:40]

    return {
        "period": period,
        "videos": n,
        "prev_videos": len(prev),
        "total_views": total_views,
        "median_views": int(_median([v["view_count"] for v in vids]) or 0),
        "exact_dates": len(exact),
        "keywords": keywords,
        "phrases": phrases,
        "rising": rising,
        "niches": niches,
        "durations": durations,
        "heatmap": heatmap,
        "by_day": by_day,
        "by_hour": by_hour,
        "best_slots": slots[:6],
        "titles": title_stats,
        "languages": languages,
        "formats": formats,
        "tags": tags,
    }


def _title_patterns(vids: list[dict]) -> dict:
    if len(vids) < 8:
        return {"features": [], "top_avg_len": None, "rest_avg_len": None}
    vs = sorted(vids, key=lambda v: v["view_count"] or 0, reverse=True)
    cut = max(1, len(vs) // 5)
    top, rest = vs[:cut], vs[cut:]
    feats_top = [title_features(v["title"]) for v in top]
    feats_rest = [title_features(v["title"]) for v in rest]
    feats_all = [(title_features(v["title"]), v["view_count"] or 0) for v in vs]

    def has(f, key):
        val = f[key]
        return bool(val > 0) if isinstance(val, (int, float)) else bool(val)

    def share(fs, key):
        return round(100.0 * sum(1 for f in fs if has(f, key)) / max(len(fs), 1), 1)

    defs = [
        ("has_number", "Є число (100 днів, 24 год…)"),
        ("caps_words", "СЛОВА КАПСОМ"),
        ("emoji", "Емодзі"),
        ("question", "Питання «?»"),
        ("exclaim", "Знак «!»"),
        ("brackets", "Дужки [ ] ( )"),
        ("ellipsis", "Три крапки «…»"),
    ]
    features = []
    for key, label in defs:
        with_f = [vv for f, vv in feats_all if has(f, key)]
        without = [vv for f, vv in feats_all if not has(f, key)]
        mw, mo = _median(with_f), _median(without)
        features.append({
            "key": key, "label": label,
            "top_share": share(feats_top, key), "rest_share": share(feats_rest, key),
            "median_with": int(mw or 0), "median_without": int(mo or 0),
            "lift": round(mw / mo, 2) if mw and mo else None,
        })
    return {
        "features": features,
        "top_avg_len": round(sum(f["length"] for f in feats_top) / len(feats_top)),
        "rest_avg_len": round(sum(f["length"] for f in feats_rest) / max(len(feats_rest), 1)),
        "top_avg_words": round(sum(f["words"] for f in feats_top) / len(feats_top), 1),
        "examples": [v["title"] for v in top[:12]],
    }


# ---------------------------------------------------------------- музика

@cached
def music(period="month", lang="all", fmt="all", limit=50) -> dict:
    now = db.now()
    where, params = _filters(period, "music", fmt, lang)
    songs = db.rows(
        f"""SELECT v.*, ch.subscribers AS ch_subs, ch.avatar AS ch_avatar FROM videos v
            LEFT JOIN channels ch ON ch.id = v.channel_id
            WHERE {where} ORDER BY v.view_count DESC LIMIT ?""",
        params + [int(limit)],
    )
    songs_out = [_video_out(r, now) for r in songs]
    for i, s in enumerate(songs_out):
        s["rank"] = i + 1

    # треки з описів (у всіх відео ніші за період)
    where2, params2 = _filters(period, None, fmt, lang)
    rows_ = db.rows(
        f"SELECT v.id, v.title, v.view_count, v.music, v.is_short, v.channel_title FROM videos v "
        f"WHERE {where2} AND v.music IS NOT NULL AND v.music != ''",
        params2,
    )
    tracks: dict = {}
    libs: dict = defaultdict(lambda: {"videos": 0, "views": 0})
    analysed = 0
    for r in rows_:
        m = db.jload(r["music"], {}) or {}
        analysed += 1
        for t in m.get("tracks") or []:
            k = track_key(t)
            if not k or len(k) < 3:
                continue
            e = tracks.setdefault(k, {"name": t, "videos": 0, "views": 0, "examples": [], "names": Counter()})
            e["videos"] += 1
            e["views"] += r["view_count"] or 0
            e["names"][t] += 1
            if len(e["examples"]) < 3:
                e["examples"].append({"id": r["id"], "title": r["title"], "views": r["view_count"], "channel": r["channel_title"],
                                      "thumb": f"https://i.ytimg.com/vi/{r['id']}/mqdefault.jpg"})
        for lib in m.get("libraries") or []:
            libs[lib]["videos"] += 1
            libs[lib]["views"] += r["view_count"] or 0
    track_list = []
    for k, e in tracks.items():
        e["name"] = e.pop("names").most_common(1)[0][0]
        e["examples"].sort(key=lambda x: x["views"] or 0, reverse=True)
        track_list.append(e)
    track_list.sort(key=lambda e: (e["videos"], e["views"]), reverse=True)
    lib_list = sorted([{"name": k, **v} for k, v in libs.items()], key=lambda x: (x["videos"], x["views"]), reverse=True)

    # хто робить пісні
    creators: dict = defaultdict(lambda: {"videos": 0, "views": 0, "title": None, "id": None})
    for s in songs_out:
        c = creators[s["channel_id"]]
        c["videos"] += 1
        c["views"] += s["views"]
        c["title"] = s["channel_title"]
        c["id"] = s["channel_id"]
        c["avatar"] = s.get("channel_avatar")
        c["subs"] = s.get("channel_subs")
    creator_list = sorted(creators.values(), key=lambda c: c["views"], reverse=True)[:12]
    return {
        "songs": songs_out,
        "tracks": track_list[:40],
        "libraries": lib_list[:15],
        "creators": creator_list,
        "analysed": analysed,
    }


# ---------------------------------------------------------------- огляд

@cached
def overview() -> dict:
    now = db.now()
    counts = {
        "videos": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 1", (), 0),
        "channels": db.scalar("SELECT COUNT(DISTINCT channel_id) FROM videos WHERE is_mc = 1", (), 0),
        "enriched": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 1 AND enriched_at IS NOT NULL", (), 0),
        "week_videos": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 1 AND published_at >= ?", (now - 7 * 86400,), 0),
        "week_views": db.scalar("SELECT SUM(view_count) FROM videos WHERE is_mc = 1 AND published_at >= ?", (now - 7 * 86400,), 0),
        "day_videos": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 1 AND published_at >= ?", (now - 86400,), 0),
        "filtered_out": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 0", (), 0),
        "runs": db.scalar("SELECT COUNT(*) FROM runs WHERE status='done'", (), 0),
    }
    top_week = top_videos("week", "views", "all", "long", "all", "", 8, 0)["items"]
    top_shorts = top_videos("week", "views", "all", "short", "all", "", 8, 0)["items"]
    if len(top_shorts) < 4:
        top_shorts = top_videos("month", "views", "all", "short", "all", "", 8, 0)["items"]
    fastest_rows = db.rows(
        """SELECT v.*, ch.subscribers AS ch_subs, ch.avatar AS ch_avatar FROM videos v
           LEFT JOIN channels ch ON ch.id = v.channel_id
           WHERE v.is_mc = 1 AND v.published_at >= ? AND v.published_at <= ? AND v.view_count IS NOT NULL
           ORDER BY v.view_count * 1.0 / MAX((? - v.published_at) / 3600.0, 1.0) DESC LIMIT 8""",
        (now - 3 * 86400, now - 2 * 3600, now),
    )
    fastest = [_video_out(r, now) for r in fastest_rows]
    _attach_current_velocity(fastest)
    channels = top_channels("week", "views", "all", "all", "all", "", 6)["items"]
    tr = trends("week")
    ua = top_videos("month", "views", "all", "all", "uk", "", 6, 0)["items"]
    return {
        "counts": counts,
        "top_week": top_week,
        "top_shorts": top_shorts,
        "fastest": fastest,
        "channels": channels,
        "niches": tr["niches"][:10],
        "rising": tr["rising"][:12],
        "keywords": tr["keywords"][:20],
        "formats": tr["formats"],
        "ukrainian": ua,
    }


# ---------------------------------------------------------------- деталі

def video_detail(video_id: str) -> dict | None:
    now = db.now()
    r = db.one(
        "SELECT v.*, ch.subscribers AS ch_subs, ch.avatar AS ch_avatar FROM videos v "
        "LEFT JOIN channels ch ON ch.id = v.channel_id WHERE v.id = ?",
        (video_id,),
    )
    if not r:
        return None
    out = _video_out(r, now)
    out["description"] = (r.get("description") or "")[:3000]
    out["tags"] = db.jload(r.get("tags"), []) or []
    out["music"] = db.jload(r.get("music"), {}) or {}
    out["enriched"] = bool(r.get("enriched_at"))
    out["snapshots"] = db.rows("SELECT ts, views, likes, comments FROM video_snapshots WHERE video_id = ? ORDER BY ts", (video_id,))
    # місце серед відео тієї ж ніші за місяць
    pc = r.get("primary_cat") or "other"
    peers = db.rows(
        "SELECT view_count FROM videos WHERE is_mc = 1 AND primary_cat = ? AND published_at >= ? AND view_count IS NOT NULL AND is_short = ?",
        (pc, now - 30 * 86400, 1 if r.get("is_short") else 0),
    )
    pv = sorted(p["view_count"] for p in peers)
    if pv:
        below = sum(1 for x in pv if x < (r.get("view_count") or 0))
        out["niche_percentile"] = round(100.0 * below / len(pv), 1)
        out["niche_median"] = int(_median(pv) or 0)
        out["niche_count"] = len(pv)
    return out


def channel_detail(channel_id: str) -> dict | None:
    now = db.now()
    ch = db.one("SELECT * FROM channels WHERE id = ?", (channel_id,))
    if not ch:
        return None
    vids = db.rows(
        "SELECT v.*, ? AS ch_subs FROM videos v WHERE v.channel_id = ? AND v.is_mc = 1 AND v.view_count IS NOT NULL ORDER BY COALESCE(v.published_at, 0) DESC, v.view_count DESC LIMIT 300",
        (ch.get("subscribers"), channel_id),
    )
    ch["videos"] = [_video_out(v, now) for v in vids]
    ch["snapshots"] = db.rows("SELECT ts, subscribers FROM channel_snapshots WHERE channel_id = ? ORDER BY ts", (channel_id,))
    ch["url"] = f"https://www.youtube.com/channel/{channel_id}"
    views = [v["views"] for v in ch["videos"]]
    ch["median_views"] = int(_median(views) or 0)
    return ch


# ---------------------------------------------------------------- бенчмарки для аналізу

def benchmarks(cat: str | None, is_short: bool) -> dict:
    now = db.now()
    def fetch(c):
        cond = "is_mc = 1 AND published_at >= ? AND view_count IS NOT NULL AND is_short = ?"
        params: list = [now - 30 * 86400, 1 if is_short else 0]
        if c:
            cond += " AND primary_cat = ?"
            params.append(c)
        return db.rows(
            f"SELECT id, title, view_count, like_count, comment_count, duration, published_at, tags, channel_title FROM videos WHERE {cond}",
            params,
        )
    vids = fetch(cat) if cat else []
    scope = "niche"
    if len(vids) < 15:
        vids = fetch(None)
        scope = "all"
    if not vids:
        return {"scope": "none", "count": 0}
    views = [v["view_count"] for v in vids]
    vel = [v["view_count"] / max((now - (v["published_at"] or now)) / 3600, 1) for v in vids]
    durs = [v["duration"] for v in vids if v["duration"]]
    engs = [100.0 * ((v["like_count"] or 0) + (v["comment_count"] or 0)) / v["view_count"]
            for v in vids if v["like_count"] is not None and (v["view_count"] or 0) >= 1000]
    tl = [len(v["title"] or "") for v in sorted(vids, key=lambda v: v["view_count"], reverse=True)[: max(5, len(vids) // 5)]]
    tag_c = Counter()
    for v in vids:
        for t in set((db.jload(v["tags"], []) or [])[:25]):
            tag_c[t.lower()] += 1
    top = sorted(vids, key=lambda v: v["view_count"], reverse=True)[:12]
    return {
        "scope": scope,
        "category": cat_meta(cat) if cat and scope == "niche" else None,
        "count": len(vids),
        "median_views": int(_median(views) or 0),
        "p75_views": int(_pct(views, 0.75) or 0),
        "p90_views": int(_pct(views, 0.9) or 0),
        "median_velocity": round(_median(vel) or 0, 1),
        "median_duration": int(_median(durs) or 0) if durs else None,
        "median_engagement": round(_median(engs), 2) if engs else None,
        "top_title_len": round(sum(tl) / len(tl)) if tl else None,
        "top_tags": [t for t, _ in tag_c.most_common(15)],
        "top_titles": [{"title": v["title"], "views": v["view_count"], "channel": v["channel_title"]} for v in top],
    }


# ---------------------------------------------------------------- дайджест для AI

def _fmt_n(n) -> str:
    if n is None:
        return "—"
    n = float(n)
    if n >= 1e9:
        return f"{n / 1e9:.1f} млрд"
    if n >= 1e6:
        return f"{n / 1e6:.1f} млн"
    if n >= 1e3:
        return f"{n / 1e3:.0f} тис"
    return f"{int(n)}"


def digest(max_chars: int = 16000) -> str:
    now = db.now()
    total = db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 1", (), 0)
    if not total:
        return "Бази даних ще немає — користувач має натиснути «Оновити дані»."
    lines = [f"Дата: {datetime.now().strftime('%d.%m.%Y')}. У базі {total} відео ніші {niches.active()['name']} і "
             f"{db.scalar('SELECT COUNT(DISTINCT channel_id) FROM videos WHERE is_mc = 1', (), 0)} каналів."]
    tw = top_videos("week", "views", "all", "long", "all", "", 25, 0)["items"]
    if tw:
        lines.append("ТОП довгих відео за тиждень:")
        for v in tw:
            lines.append(f"- «{v['title']}» — {v['channel_title']} — {_fmt_n(v['views'])} перегл., "
                         f"{round(v['age_hours'] / 24, 1)} дн., {v['primary_cat']['label']}, {round((v['duration'] or 0) / 60)} хв")
    ts = top_videos("week", "views", "all", "short", "all", "", 15, 0)["items"] or top_videos("month", "views", "all", "short", "all", "", 15, 0)["items"]
    if ts:
        lines.append("ТОП Shorts:")
        for v in ts:
            lines.append(f"- «{v['title']}» — {v['channel_title']} — {_fmt_n(v['views'])}")
    tm = top_videos("month", "views", "all", "long", "all", "", 15, 0)["items"]
    if tm:
        lines.append("ТОП довгих відео за місяць:")
        for v in tm:
            lines.append(f"- «{v['title']}» — {v['channel_title']} — {_fmt_n(v['views'])} перегл., {v['primary_cat']['label']}")
    tr = trends("week")
    if tr["niches"]:
        lines.append("Ніші тижня (відео / сер. перегляди / частка переглядів):")
        for nn in tr["niches"][:20]:
            g = f", ріст ×{nn['growth']}" if nn.get("growth") else ""
            lines.append(f"- {nn['label']}: {nn['videos']} / {_fmt_n(nn['avg_views'])} / {nn['share']}%{g}")
    if tr["rising"]:
        lines.append("Слова в назвах, що ростуть: " + ", ".join(f"{k['word']} (×{k['growth']})" for k in tr["rising"][:12]))
    if tr["keywords"]:
        lines.append("Найпопулярніші слова в назвах: " + ", ".join(k["word"] for k in tr["keywords"][:20]))
    if tr["phrases"]:
        lines.append("Популярні фрази: " + ", ".join(k["word"] for k in tr["phrases"][:10]))
    good_d = sorted([d for d in tr["durations"] if d["videos"] >= 3], key=lambda d: d["median_views"], reverse=True)
    if good_d:
        lines.append("Тривалість з найвищою медіаною переглядів: " + ", ".join(f"{d['label']} ({_fmt_n(d['median_views'])})" for d in good_d[:3]))
    if tr["best_slots"]:
        lines.append("Найкращий час публікації (місцевий час): " + ", ".join(f"{s['day']} {s['hours']}" for s in tr["best_slots"][:3]))
    t = tr["titles"]
    if t.get("features"):
        f = {x["key"]: x for x in t["features"]}
        lines.append(
            f"Назви топ-20% відео: сер. довжина {t['top_avg_len']} симв. (у решти {t['rest_avg_len']}); "
            f"з числом {f['has_number']['top_share']}%, з КАПСОМ {f['caps_words']['top_share']}%, з емодзі {f['emoji']['top_share']}%."
        )
    fm = tr["formats"]
    lines.append(f"Shorts: {fm['shorts']['videos']} відео, медіана {_fmt_n(fm['shorts']['median_views'])}; "
                 f"довгі: {fm['long']['videos']} відео, медіана {_fmt_n(fm['long']['median_views'])}.")
    chs = top_channels("week", "views", "all", "all", "all", "", 20)["items"]
    if chs:
        lines.append("Топ-канали тижня: " + ", ".join(f"{c['title']} ({_fmt_n(c['views'])})" for c in chs))
    ua = top_videos("month", "views", "all", "all", "uk", "", 10, 0)["items"]
    if ua:
        lines.append("Топ українськомовних відео за місяць:")
        for v in ua:
            lines.append(f"- «{v['title']}» — {v['channel_title']} — {_fmt_n(v['views'])}")
    text = "\n".join(lines)
    return text[:max_chars]


def search_context(question: str, limit: int = 40) -> str:
    """Простий RAG: шукаємо в базі відео, що збігаються зі словами питання."""
    words = [w for w in tokenize(question) if len(w) >= 4][:6]
    if not words:
        return ""
    cond = " OR ".join("(ulower(title) LIKE ? OR ulower(channel_title) LIKE ?)" for _ in words)
    rs = db.rows(
        f"SELECT title, channel_title, view_count, published_at, primary_cat, duration FROM videos WHERE ({cond}) "
        f"AND is_mc = 1 AND view_count IS NOT NULL ORDER BY view_count DESC LIMIT ?",
        [x for w in words for x in (f"%{w}%", f"%{w}%")] + [limit],
    )
    if not rs:
        return ""
    now = db.now()
    out = ["Відео з бази, що стосуються питання:"]
    for r in rs:
        when = f"{round((now - r['published_at']) / 86400)} дн. тому, " if r["published_at"] else ""
        out.append(f"- «{r['title']}» — {r['channel_title']} — {_fmt_n(r['view_count'])} перегл., {when}"
                   f"{cat_meta(r['primary_cat'] or 'other')['label']}")
    return "\n".join(out)


def _full_n(n) -> str:
    """Повне число з пробілами (3 100 000) — малі моделі плутають «3.1 млн» і «310 тис»."""
    if n is None:
        return "—"
    return f"{int(n):,}".replace(",", " ")


def channel_context(question: str, max_channels: int = 2) -> str:
    """Якщо в питанні згадано канал з бази — повна статистика цього каналу для AI."""
    q = (question or "").lower()
    if len(q) < 3:
        return ""
    chans = db.rows(
        "SELECT c.id, c.title, c.handle, c.subscribers, COUNT(v.id) AS n FROM channels c JOIN videos v ON v.channel_id = c.id "
        "WHERE v.view_count IS NOT NULL GROUP BY c.id HAVING n >= 3"
    )
    hits = []
    for c in chans:
        names = {(c["title"] or "").lower().strip(), (c["handle"] or "").lower().lstrip("@").strip()}
        if any(len(n) >= 4 and n in q for n in names):
            hits.append(c)
    hits.sort(key=lambda c: c["n"], reverse=True)
    out = []
    now = db.now()
    for c in hits[:max_channels]:
        vids = db.rows("SELECT title, view_count, published_at, is_short, primary_cat FROM videos "
                       "WHERE channel_id = ? AND view_count IS NOT NULL ORDER BY COALESCE(published_at, 0) DESC", (c["id"],))
        lines = [f"Канал «{c['title']}» ({_full_n(c['subscribers'])} підписників), у базі {len(vids)} відео:"]
        for label, part in (("Довгі", [v for v in vids if not v["is_short"]]), ("Shorts", [v for v in vids if v["is_short"]])):
            if not part:
                continue
            views = [v["view_count"] for v in part]
            cats: dict = defaultdict(list)
            for v in part:
                cats[v["primary_cat"] or "other"].append(v["view_count"])
            lines.append(f"{label}: {len(part)} шт., медіана {_full_n(_median(views))}, найкраще {_full_n(max(views))}. Теми: "
                         + ", ".join(f"{cat_meta(k)['label']} {len(x)} шт. (медіана {_full_n(_median(x))})"
                                     for k, x in sorted(cats.items(), key=lambda kv: -len(kv[1]))[:6]))
            best = sorted(part, key=lambda v: v["view_count"], reverse=True)[:12]
            lines.append("  Найкращі: " + " | ".join(f"«{v['title']}» {_full_n(v['view_count'])}" for v in best))
            lines.append("  Останні: " + " | ".join(
                f"«{v['title']}» {_full_n(v['view_count'])}"
                + (f" ({round((now - v['published_at']) / 86400)} дн.)" if v["published_at"] else "")
                for v in part[:15]))
        out.append("\n".join(lines))
    return "\n\n".join(out)


_ORIGINAL_SOUND = re.compile(r"^(original sound|оригінальний звук|оригинальный звук|son original|sonido original|som original)", re.I)


_VERSION = re.compile(r"[\(\[][^\)\]]*[\)\]]|\b(?:feat\.?|ft\.?)\s.*$|\s[-–]\s*(?:sped up|slowed|super slowed|ultra slowed|"
                      r"reverb|nightcore|remix|extended mix|phonk version|funk version)\b.*$", re.I)


def _song_key(t: str) -> str:
    """Один ключ для всіх версій пісні: «X - Song (Slowed)», «X - Song (Extended Mix)», «X, Y - Song - Sped Up»."""
    artist, sep, song = t.partition(" - ")
    if not sep:
        artist, song = "", t
    song = _VERSION.sub("", song)
    first_artist = re.split(r",|&|\bx\b|\band\b", artist.lower())[0].strip()
    k = re.sub(r"[^\w]+", " ", f"{first_artist} {song.lower()}").strip()
    return k or track_key(t)


def shorts_tracks(period: str = "week", lang: str = "all", limit: int = 100) -> dict:
    """Які треки (звук) найчастіше стоять у Shorts ніші за період і скільки ці Shorts набирають."""
    now = db.now()
    where, params = _filters(period, None, "short", lang)
    rows_ = db.rows(
        f"SELECT v.id, v.title, v.view_count, v.published_at, v.music, v.channel_id, v.channel_title FROM videos v "
        f"WHERE {where} AND v.music LIKE '%yt_tracks%'",
        params,
    )
    secs = PERIODS.get(period, {}).get("seconds") or 30 * 86400
    half = now - secs / 2
    tracks: dict = {}
    checked = with_track = 0
    for r in rows_:
        m = db.jload(r["music"], {}) or {}
        yt = m.get("yt_tracks")
        if yt is None:
            continue
        checked += 1
        names = [t for t in yt if not _ORIGINAL_SOUND.match(t)]
        if not names:
            continue
        with_track += 1
        ids = m.get("yt_track_ids") or []
        for i, t in enumerate(names[:3]):
            k = _song_key(t)
            if not k or len(k) < 2:
                continue
            e = tracks.get(k)
            if e is not None:
                e["variants"][t] += 1
            if e is None:
                artist, _, song = t.partition(" - ")
                e = tracks[k] = {"name": t, "song": song or artist, "artist": artist if song else None,
                                 "yt_id": ids[i] if i < len(ids) else None, "uses": 0, "views": 0, "vlist": [],
                                 "channels": set(), "recent": 0, "earlier": 0, "examples": [], "variants": Counter({t: 1})}
            e["uses"] += 1
            e["views"] += r["view_count"] or 0
            e["vlist"].append(r["view_count"] or 0)
            e["channels"].add(r["channel_id"])
            if (r["published_at"] or 0) >= half:
                e["recent"] += 1
            else:
                e["earlier"] += 1
            e["examples"].append({"id": r["id"], "title": r["title"], "views": r["view_count"], "channel": r["channel_title"],
                                  "thumb": f"https://i.ytimg.com/vi/{r['id']}/mqdefault.jpg"})
    out = []
    for e in tracks.values():
        e["median_views"] = int(_median(e.pop("vlist")) or 0)
        var = e.pop("variants")
        e["versions"] = len(var)
        if len(var) > 1:
            base = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", e["name"]).strip()
            e["name"] = base
            a_, _, s_ = base.partition(" - ")
            e["song"], e["artist"] = (s_, a_) if s_ else (a_, None)
        e["channels"] = len(e["channels"])
        e["examples"] = sorted(e["examples"], key=lambda x: x["views"] or 0, reverse=True)[:4]
        e["growth"] = round(e["recent"] / e["earlier"], 2) if e["earlier"] else None
        e["url"] = f"https://www.youtube.com/watch?v={e['yt_id']}" if e.get("yt_id") else \
            f"https://www.youtube.com/results?search_query={e['name'].replace(' ', '+')}"
        out.append(e)
    # рейтинг: скільки різних каналів і Shorts використали трек, далі — перегляди
    out.sort(key=lambda e: (e["channels"], e["uses"], e["views"]), reverse=True)
    for i, e in enumerate(out):
        e["rank"] = i + 1
    pending = db.scalar(
        "SELECT COUNT(*) FROM videos WHERE is_short = 1 AND is_mc = 1 AND published_at > ? AND (music IS NULL OR music NOT LIKE '%yt_tracks%')",
        (now - secs,), 0)
    return {"tracks": out[:limit], "checked": checked, "with_track": with_track, "unique": len(out), "pending": pending}
