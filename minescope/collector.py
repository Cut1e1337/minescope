"""Збір даних: пошук топових відео за періодами і нішами, Shorts, дозбір деталей і каналів."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager

from . import db, niches, youtube
from .config import get_settings
from .jobs import Cancelled, Job

log = logging.getLogger("minescope.collector")

@contextmanager
def _pool(workers: int):
    """Пул потоків, який при скасуванні чи помилці не чекає решти запитів у черзі.

    Звичайний `with ThreadPoolExecutor()` на виході чекає всі поставлені задачі — тож «Скасувати»
    спрацьовувало лише після десятків запитів до YouTube.
    """
    ex = ThreadPoolExecutor(max_workers=workers)
    try:
        yield ex
    except BaseException:
        ex.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        ex.shutdown(wait=True)


DEPTHS = {
    "quick": {"periods": ["day", "week", "month"], "niches": False, "limit": 40, "shorts": 30, "enrich": 120, "channels": 30, "shorts_music": 150},
    "normal": {"periods": ["day", "week", "month", "year"], "niches": True, "limit": 80, "shorts": 60, "enrich": 400, "channels": 150, "shorts_music": 600},
    "deep": {"periods": ["day", "week", "month", "year", "all"], "niches": True, "limit": 150, "shorts": 100, "enrich": 900, "channels": 300, "shorts_music": 1200},
}


def _store(items: list[dict], source: str) -> tuple[int, int]:
    new = 0
    with db.conn() as c:
        for v in items:
            if db.upsert_video(c, v, source):
                new += 1
            db.add_video_snapshot(c, v["id"], v.get("view_count"), v.get("like_count"), v.get("comment_count"))
            if v.get("channel_id"):
                db.upsert_channel(c, {
                    "id": v["channel_id"],
                    "title": v.get("channel_title"),
                    "handle": v.get("channel_handle"),
                    "verified": 1 if v.get("channel_verified") else None,
                })
    return len(items), new


def _store_full(n: dict) -> None:
    ch = n.pop("_channel", None) or {}
    n.pop("_raw", None)
    with db.conn() as c:
        db.upsert_video(c, n, None)
        db.add_video_snapshot(c, n["id"], n.get("view_count"), n.get("like_count"), n.get("comment_count"))
        if ch.get("id"):
            db.upsert_channel(c, ch)


def run_collect(job: Job, depth: str | None = None) -> dict:
    s = get_settings()
    depth = depth or s.get("collect_depth") or "normal"
    cfg = DEPTHS.get(depth, DEPTHS["normal"])
    api_key = (s.get("youtube_api_key") or "").strip()
    started = db.now()
    with db.conn() as c:
        cur = c.execute("INSERT INTO runs(started_at, status, depth) VALUES(?, 'running', ?)", (started, depth))
        run_id = cur.lastrowid

    prof = niches.active()
    core = list(prof.get("queries_core") or [])
    queries = list(core)
    if cfg["niches"]:
        queries += prof.get("queries_niches") or []
    queries += [q for q in (s.get("extra_queries") or []) if isinstance(q, str) and q.strip()]
    queries = list(dict.fromkeys(q.strip() for q in queries))

    tasks: list[tuple[str, str]] = []
    for q in queries:
        for p in cfg["periods"]:
            # нішеві запити за «24 години» дають мало користі — лише базові
            if p == "day" and q not in core and q not in (s.get("extra_queries") or []):
                continue
            tasks.append((q, p))
    shorts_q = list(prof.get("shorts_queries") or core)
    shorts_tasks = [("hashtag", t, None) for t in prof.get("shorts_hashtags") or []]
    shorts_tasks += [("search", q, p) for q in (shorts_q if cfg["niches"] else shorts_q[:4]) for p in ("week", "month")]

    total_steps = len(tasks) + len(shorts_tasks)
    done = 0
    seen = 0
    new_total = 0
    errors = 0
    job.update(1, f"Пошук топових відео ({len(tasks)} запитів)…", f"Ніша: {prof['name']}, глибина: {depth}, запитів: {len(queries)}")

    def do_search(q, p):
        return youtube.search(q, p, cfg["limit"])

    try:
        with _pool(4) as ex:
            futs = {ex.submit(do_search, q, p): (q, p) for q, p in tasks}
            for f in as_completed(futs):
                q, p = futs[f]
                done += 1
                try:
                    items = f.result()
                    n, new = _store(items, f"{p}:{q}")
                    seen += n
                    new_total += new
                except youtube.YouTubeError as e:
                    errors += 1
                    job.update(log_line=f"⚠ «{q}» ({p}): {e}")
                    if "обмежив" in str(e):
                        raise
                except Exception as e:  # noqa: BLE001
                    errors += 1
                    job.update(log_line=f"⚠ «{q}» ({p}): {e}")
                job.update(1 + 44 * done / total_steps, f"Пошук: {done}/{total_steps} · знайдено {seen}")

            job.update(stage="Збираю популярні Shorts…")
            sfuts = {}
            for kind, val, per in shorts_tasks:
                if kind == "hashtag":
                    sfuts[ex.submit(youtube.hashtag_shorts, val, cfg["shorts"])] = f"shorts:#{val}"
                else:
                    sfuts[ex.submit(youtube.search_shorts, val, cfg["shorts"], per)] = f"shorts:{per}:{val}"
            for f in as_completed(sfuts):
                done += 1
                try:
                    items = f.result()
                    n, new = _store(items, sfuts[f])
                    seen += n
                    new_total += new
                except Exception as e:  # noqa: BLE001
                    errors += 1
                    job.update(log_line=f"⚠ {sfuts[f]}: {e}")
                job.update(1 + 44 * done / total_steps, f"Пошук: {done}/{total_steps} · знайдено {seen}")
        job.update(45, log_line=f"Пошук завершено: {seen} записів, нових відео: {new_total}")

        # ---- дозбір деталей
        if api_key:
            _enrich_api(job, api_key)
        else:
            _enrich_ytdlp(job, min(cfg["enrich"], int(s.get("enrich_limit") or cfg["enrich"])) if depth != "deep" else cfg["enrich"])
            _enrich_channels(job, cfg["channels"])
        _enrich_shorts_music(job, cfg.get("shorts_music", 600))

        rel = db.recompute_relevance()
        job.update(log_line=f"Відсіяно відео не з ніші «{prof['name']}»: {rel['dropped']} (лишилось {rel['kept']})")
        status, msg = "done", f"Готово: {seen} записів, нових відео {new_total}" + (f", попереджень {errors}" if errors else "")
        job.update(98, "Оновлюю AI-модель…" if s.get("auto_train") else "Завершую…", msg)
        if s.get("auto_train"):
            try:
                from . import llm
                if llm.is_up():
                    llm.train_model(None)
                    job.update(log_line="AI-модель оновлена свіжими даними")
            except Exception as e:  # noqa: BLE001
                job.update(log_line=f"AI-модель не оновлено: {e}")
        job.update(100, "Готово")
        return {"seen": seen, "new": new_total, "errors": errors, "depth": depth}
    except Cancelled:
        status, msg = "cancelled", "Скасовано"
        raise
    except Exception as e:
        status, msg = "error", str(e)
        raise
    finally:
        with db.conn() as c:
            c.execute(
                "UPDATE runs SET finished_at=?, status=?, videos=?, new_videos=?, message=? WHERE id=?",
                (db.now(), status, seen, new_total, msg, run_id),
            )


def _enrich_candidates(limit: int) -> list[str]:
    now = db.now()
    # 0) без дати; 1) популярні відео, про які ще неясно, чи вони про Minecraft, і спільні відео без каналу
    # (повний опис і теги це вирішують); 2) свіжі відео (точна дата важлива для «швидкості»); 3) топ за переглядами.
    # Відео, які точно не про Minecraft, не дозбираємо.
    q = """
        SELECT id FROM videos
        WHERE (enriched_at IS NULL OR enriched_at < ?) AND COALESCE(mc, 0) >= 0
        ORDER BY
          CASE WHEN published_at IS NULL THEN 0
               WHEN (COALESCE(mc, 0) = 0 OR channel_id IS NULL) AND enriched_at IS NULL AND view_count > 50000 THEN 1
               WHEN published_at > ? THEN 2
               ELSE 3 END,
          view_count DESC
        LIMIT ?
    """
    stale = now - 20 * 3600
    ids = [r["id"] for r in db.rows(q, (stale, now - 3 * 86400, limit))]
    return ids


def _enrich_ytdlp(job: Job, limit: int) -> None:
    ids = _enrich_candidates(limit)
    if not ids:
        return
    job.update(46, f"Дозбираю деталі відео (лайки, підписники)… 0/{len(ids)}", f"Деталі для {len(ids)} відео")
    done = fails = 0
    with _pool(6) as ex:
        futs = {ex.submit(youtube.video_details, vid): vid for vid in ids}
        for f in as_completed(futs):
            done += 1
            try:
                _store_full(f.result())
            except youtube.YouTubeError as e:
                fails += 1
                if "обмежив" in str(e):
                    job.update(log_line=f"⚠ {e}")
                    for ff in futs:
                        ff.cancel()
                    break
                # недоступне відео — більше не пробуємо
                with db.conn() as c:
                    c.execute("UPDATE videos SET enriched_at=? WHERE id=?", (db.now(), futs[f]))
            except Exception as e:  # noqa: BLE001
                fails += 1
                log.warning("enrich %s: %s", futs[f], e)
            if done % 5 == 0 or done == len(ids):
                job.update(46 + 40 * done / len(ids), f"Дозбираю деталі відео… {done}/{len(ids)}")
    job.update(86, log_line=f"Деталі отримано: {done - fails}/{len(ids)}")


def _enrich_channels(job: Job, limit: int) -> None:
    """Аватарки, підписники і 30 останніх відео для найактивніших каналів, яких ще не оновлювали."""
    now = db.now()
    rows = db.rows(
        """
        SELECT c.id, SUM(v.view_count) AS views FROM channels c
        JOIN videos v ON v.channel_id = c.id
        WHERE v.published_at > ? AND (c.avatar IS NULL OR c.updated_at IS NULL OR c.updated_at < ?)
        GROUP BY c.id ORDER BY views DESC LIMIT ?
        """,
        (now - 30 * 86400, now - 3 * 86400, limit),
    )
    if not rows:
        return
    job.update(87, f"Оновлюю канали… 0/{len(rows)}")
    done = 0
    with _pool(6) as ex:
        futs = {ex.submit(youtube.channel_info, r["id"], 30): r["id"] for r in rows}
        for f in as_completed(futs):
            done += 1
            try:
                ch = f.result()
                vids = ch.pop("videos", None) or []
                ch["id"] = futs[f]
                with db.conn() as c:
                    db.upsert_channel(c, ch)
                    # останні відео каналу — щоб аналітика по каналах мала повну картину, а не лише те, що знайшов пошук
                    for v in vids:
                        if v.get("view_count") is None:
                            continue
                        v["channel_id"] = v.get("channel_id") or ch["id"]
                        v["channel_title"] = v.get("channel_title") or ch.get("title")
                        db.upsert_video(c, v, "channel")
                        db.add_video_snapshot(c, v["id"], v["view_count"])
            except Exception as e:  # noqa: BLE001
                log.warning("channel %s: %s", futs[f], e)
            if done % 5 == 0 or done == len(rows):
                job.update(87 + 10 * done / len(rows), f"Оновлюю канали… {done}/{len(rows)}")


def _enrich_api(job: Job, key: str) -> None:
    now = db.now()
    ids = [r["id"] for r in db.rows(
        "SELECT id FROM videos WHERE last_seen > ? AND (enriched_at IS NULL OR enriched_at < ?) ORDER BY view_count DESC LIMIT 3000",
        (now - 2 * 86400, now - 6 * 3600),
    )]
    job.update(46, f"YouTube API: деталі для {len(ids)} відео…")
    got = 0
    for i in range(0, len(ids), 50):
        items = youtube.api_videos(ids[i:i + 50], key)
        with db.conn() as c:
            for it in items:
                hint = it.pop("_duration_short_hint", False)
                old = c.execute("SELECT is_short FROM videos WHERE id=?", (it["id"],)).fetchone()
                it["is_short"] = old["is_short"] if old and old["is_short"] else int(bool(hint))
                db.upsert_video(c, it, None)
                db.add_video_snapshot(c, it["id"], it.get("view_count"), it.get("like_count"), it.get("comment_count"))
        got += len(items)
        job.update(46 + 30 * min(1.0, (i + 50) / max(1, len(ids))), f"YouTube API: відео {got}/{len(ids)}")
    ch_ids = [r["id"] for r in db.rows(
        "SELECT DISTINCT channel_id AS id FROM videos WHERE last_seen > ? AND channel_id IS NOT NULL", (now - 2 * 86400,)
    )]
    for i in range(0, len(ch_ids), 50):
        items = youtube.api_channels(ch_ids[i:i + 50], key)
        with db.conn() as c:
            for ch in items:
                db.upsert_channel(c, ch)
        job.update(76 + 20 * min(1.0, (i + 50) / max(1, len(ch_ids))), f"YouTube API: канали {min(i + 50, len(ch_ids))}/{len(ch_ids)}")
    job.update(96, log_line=f"YouTube API: оновлено {got} відео і {len(ch_ids)} каналів")


def last_run() -> dict | None:
    return db.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")


def last_success() -> dict | None:
    return db.one("SELECT * FROM runs WHERE status='done' ORDER BY id DESC LIMIT 1")


def _enrich_shorts_music(job: Job, limit: int) -> None:
    """Звук (трек) свіжих Minecraft-Shorts — для топу треків. Дата публікації теж стає точною."""
    now = db.now()
    ids = [r["id"] for r in db.rows(
        """SELECT id FROM videos WHERE is_short = 1 AND is_mc = 1 AND last_seen > ?
           AND (published_at IS NULL OR published_at > ?)
           AND (music IS NULL OR music NOT LIKE '%yt_tracks%')
           ORDER BY view_count DESC LIMIT ?""",
        (now - 4 * 86400, now - 35 * 86400, limit),
    )]
    if not ids:
        return
    job.update(88, f"Визначаю треки в Shorts… 0/{len(ids)}", f"Треки для {len(ids)} Shorts")
    done = ok = 0
    with _pool(6) as ex:
        futs = {ex.submit(youtube.video_details, vid): vid for vid in ids}
        for f in as_completed(futs):
            done += 1
            try:
                _store_full(f.result())
                ok += 1
            except youtube.YouTubeError as e:
                if "обмежив" in str(e):
                    job.update(log_line=f"⚠ {e}")
                    for ff in futs:
                        ff.cancel()
                    break
                with db.conn() as c:
                    c.execute("UPDATE videos SET music = ? WHERE id = ?", (db.jdump({"tracks": [], "libraries": [], "yt_tracks": []}), futs[f]))
            except Exception as e:  # noqa: BLE001
                log.warning("shorts music %s: %s", futs[f], e)
            if done % 10 == 0 or done == len(ids):
                job.update(88 + 9 * done / len(ids), f"Визначаю треки в Shorts… {done}/{len(ids)}")
    job.update(97, log_line=f"Треки Shorts: перевірено {ok}/{len(ids)}")
