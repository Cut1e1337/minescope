"""Аналіз відео за посиланням, аналіз каналу і аналіз завантаженого файлу."""
from __future__ import annotations

import base64
import io
import logging
import re
import shutil
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

from . import db, llm, media, niches, stats, transcribe, youtube
from .classify import LANG_LABELS, classify, detect_language, mc_score, niche_match, title_features, tokenize
from .config import MEDIA_DIR, get_settings
from .jobs import Job

log = logging.getLogger("minescope.analyze")


def _niche_name() -> str:
    """Назва активної ніші для підказок і промптів."""
    return niches.active()["name"]


# ---------------------------------------------------------------- спільне

def _fmt_n(n) -> str:
    return stats._fmt_n(n)


def _fmt_dur(sec) -> str:
    if not sec:
        return "—"
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _b64_image(data_or_path, max_side: int = 768) -> str:
    img = Image.open(io.BytesIO(data_or_path) if isinstance(data_or_path, (bytes, bytearray)) else data_or_path)
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def _save_analysis(aid: str, kind: str, title: str, inp: str, thumb: str | None, result: dict, status: str = "done"):
    with db.conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO analyses(id, kind, title, input, thumb, created_at, status, result) VALUES(?,?,?,?,?,?,?,?)",
            (aid, kind, title[:300], inp[:500], thumb, db.now(), status, db.jdump(result)),
        )


def title_report(title: str, top_len: int | None) -> dict:
    f = title_features(title)
    tips, good = [], []
    target = top_len or 50
    if f["length"] < 25:
        tips.append(f"Назва закоротка ({f['length']} симв.). У топ-відео ніші в середньому ~{target} — додай інтригу або конкретику.")
    elif f["length"] > 85:
        tips.append(f"Назва задовга ({f['length']} симв.) — на телефоні обріжеться. Тримай 40–70 символів.")
    else:
        good.append(f"Довжина в нормі ({f['length']} симв.; у топі ніші ~{target}).")
    if f["caps_words"] == 0:
        tips.append(f"Виділи 1–2 ключові слова КАПСОМ — так роблять більшість топових каналів ніші {_niche_name()}.")
    elif f["caps_ratio"] > 0.7:
        tips.append("Майже вся назва капсом — це втомлює. Залиш капсом 1–3 головні слова.")
    else:
        good.append("Є акцент КАПСОМ на ключових словах.")
    if f["has_number"]:
        good.append("Є число — це підвищує конкретику (100 днів, 24 години…).")
    if not f["mentions_topic"]:
        tips.append(f"У назві немає слова теми ({_niche_name()}) — пошук і рекомендації гірше розуміють, про що відео.")
    if f["power_words"]:
        good.append("Є «сильні» слова: " + ", ".join(f["power_words"][:5]) + ".")
    else:
        tips.append("Додай емоційний гачок: «секретна», «неможливий», «вижив», «проти», «але»…")
    score = 50 + 10 * len(good) - 8 * len(tips)
    return {"features": f, "tips": tips, "good": good, "score": max(5, min(98, score))}


def _peer_percentile(views: int, age_days: float, is_short: bool, cat: str | None) -> dict | None:
    now = db.now()
    lo, hi = max(age_days * 0.5, 0.2), max(age_days * 2.0, 1.0)
    for use_cat in (True, False):
        cond = "is_mc = 1 AND view_count IS NOT NULL AND published_at BETWEEN ? AND ? AND is_short = ?"
        params: list = [now - hi * 86400, now - lo * 86400, 1 if is_short else 0]
        if use_cat and cat and cat != "other":
            cond += " AND primary_cat = ?"
            params.append(cat)
        rows = db.rows(f"SELECT view_count FROM videos WHERE {cond}", params)
        if len(rows) >= 20 or not use_cat:
            if not rows:
                return None
            vs = sorted(r["view_count"] for r in rows)
            below = sum(1 for x in vs if x < views)
            return {"percentile": round(100.0 * below / len(vs), 1), "peers": len(vs),
                    "median": int(statistics.median(vs)), "scope": "niche" if use_cat and cat else "all"}
    return None


def _transcript_parts(segments: list, hook_sec: float = 40, max_chars: int = 3500) -> dict:
    """segments: [(start, text)] або [(start, end, text)]."""
    norm = [(s[0], s[-1]) for s in segments]
    hook = " ".join(t for st, t in norm if st <= hook_sec).strip()
    rest = [(st, t) for st, t in norm if st > hook_sec]
    full_text = " ".join(t for _, t in norm)
    if len(" ".join(t for _, t in rest)) <= max_chars:
        excerpt = " ".join(t for _, t in rest)
    else:
        step = max(1, int(len(rest) / max(1, max_chars / 80)))
        chunks, total = [], 0
        for i in range(0, len(rest), step):
            st, t = rest[i]
            piece = f"[{int(st // 60)}:{int(st % 60):02d}] {t}"
            chunks.append(piece)
            total += len(piece)
            if total > max_chars:
                break
        excerpt = " … ".join(chunks)
    return {"hook": hook[:1200], "excerpt": excerpt[:max_chars + 200], "words": len(full_text.split()), "chars": len(full_text)}


def _niche_block(bm: dict) -> str:
    if not bm or not bm.get("count"):
        return "Даних про нішу в базі ще мало."
    scope = f"ніші «{bm['category']['label']}»" if bm.get("category") else f"всієї ніші {_niche_name()}"
    lines = [
        f"Для порівняння — відео {scope} за 30 днів у базі ({bm['count']} шт.): медіана переглядів {_fmt_n(bm['median_views'])}, "
        f"топ-10% від {_fmt_n(bm['p90_views'])}; медіана тривалості {_fmt_dur(bm.get('median_duration'))}; "
        f"медіана залученості {bm.get('median_engagement') or '—'}%; середня довжина назв у топі {bm.get('top_title_len') or '—'} симв.",
    ]
    if bm.get("top_titles"):
        lines.append("Топ-назви: " + " | ".join(f"«{t['title']}» ({_fmt_n(t['views'])})" for t in bm["top_titles"][:8]))
    if bm.get("top_tags"):
        lines.append("Часті теги: " + ", ".join(bm["top_tags"][:12]))
    return "\n".join(lines)


# ---------------------------------------------------------------- відео за посиланням

def analyze_link(job: Job, aid: str, text: str) -> dict:
    parsed = youtube.parse_link(text)
    if not parsed:
        raise ValueError("Не схоже на посилання YouTube. Встав посилання на відео, Shorts або канал.")
    kind, val = parsed
    if kind == "channel":
        return analyze_channel(job, aid, val)
    return analyze_video(job, aid, val)


def analyze_video(job: Job, aid: str, video_id: str) -> dict:
    s = get_settings()
    job.update(5, "Отримую дані відео з YouTube…")
    n = youtube.video_details(video_id)
    raw = n.pop("_raw", {}) or {}
    ch_basic = n.pop("_channel", {}) or {}
    now = db.now()
    age_days = max((now - (n.get("published_at") or now)) / 86400, 0.04)
    views = n.get("view_count") or 0
    likes, comments = n.get("like_count"), n.get("comment_count")
    subs = ch_basic.get("subscribers")

    is_mc = mc_score(n["title"], n.get("tags") or [], n.get("description") or "", n.get("channel_title") or "") >= 1
    if is_mc:
        with db.conn() as c:
            db.upsert_video(c, {k: v for k, v in n.items() if not k.startswith("_")}, "analysis")
            db.add_video_snapshot(c, n["id"], views, likes, comments)
            if ch_basic.get("id"):
                db.upsert_channel(c, ch_basic)

    # ---- канал
    job.update(20, "Дивлюся інші відео каналу…")
    channel = {"title": n.get("channel_title"), "id": n.get("channel_id"), "subs": subs}
    try:
        ci = youtube.channel_info(n["channel_id"], 30, "shorts" if n["is_short"] else "videos")
        others = [v for v in ci["videos"] if v["id"] != video_id and v.get("view_count")]
        ov = [v["view_count"] for v in others]
        med = int(statistics.median(ov)) if ov else None
        stamps = sorted(v["published_at"] for v in others if v.get("published_at"))
        per_week = None
        if len(stamps) >= 3 and stamps[-1] > stamps[0]:
            per_week = round((len(stamps) - 1) / ((stamps[-1] - stamps[0]) / (7 * 86400)), 1)
        channel.update({
            "avatar": ci.get("avatar"),
            "subs": subs or ci.get("subscribers"),
            "url": ci.get("url"),
            "median_views": med,
            "avg_views": int(sum(ov) / len(ov)) if ov else None,
            "sampled": len(others),
            "uploads_per_week": per_week,
            "recent": [{"id": v["id"], "title": v["title"], "views": v["view_count"], "published_at": v.get("published_at"),
                        "thumb": f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg", "ratio": round(v["view_count"] / med, 2) if med else None}
                       for v in ci["videos"][:12]],
        })
        if ci.get("avatar") and ch_basic.get("id"):
            with db.conn() as c:
                db.upsert_channel(c, {"id": ch_basic["id"], "avatar": ci["avatar"], "subscribers": subs or ci.get("subscribers")})
    except Exception as e:  # noqa: BLE001
        job.update(log_line=f"Канал: {e}")
    subs = channel.get("subs")

    # ---- метрики
    eng = round(100.0 * ((likes or 0) + (comments or 0)) / views, 2) if views and likes is not None else None
    metrics = {
        "age_days": round(age_days, 1),
        "views_per_day": int(views / age_days) if age_days >= 1 else int(views / max(age_days, 0.04)),
        "views_per_hour": round(views / max(age_days * 24, 1), 1),
        "engagement": eng,
        "like_rate": round(100.0 * likes / views, 2) if views and likes is not None else None,
        "comment_rate": round(100.0 * comments / views, 3) if views and comments is not None else None,
        "views_to_subs": round(views / subs, 2) if subs else None,
        "outlier": round(views / channel["median_views"], 2) if channel.get("median_views") else None,
    }
    job.update(32, "Порівнюю з топом ніші…")
    bm = stats.benchmarks(n.get("primary_cat"), bool(n["is_short"]))
    peer = _peer_percentile(views, age_days, bool(n["is_short"]), n.get("primary_cat"))
    metrics["peer"] = peer

    # ---- назва
    tr = title_report(n["title"], bm.get("top_title_len"))

    # ---- превʼю
    job.update(40, "Аналізую превʼю…")
    thumb = {"url": f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"}
    thumb_bytes = youtube.download_thumbnail(video_id)
    if thumb_bytes:
        out_dir = MEDIA_DIR / aid
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "thumb.jpg").write_bytes(thumb_bytes)
        thumb["url"] = f"/media/{aid}/thumb.jpg"
        thumb["metrics"] = media.image_metrics_bytes(thumb_bytes)
        thumb["tips"] = media.thumb_tips(thumb["metrics"])
    ai_ok = llm.ensure_running(8) and bool(llm.active_model())
    if thumb_bytes and ai_ok and llm.has_vision():
        job.update(46, "AI роздивляється превʼю…")
        try:
            thumb["ai"] = llm.chat(
                f"Це превʼю (обкладинка) YouTube-відео з ніші {_niche_name()}. Назва відео: «" + n["title"] + "».\n"
                "1) Опиши в 2–3 реченнях, що на ньому: персонажі, обличчя та емоції, текст, кольори, композиція.\n"
                "2) Оціни привабливість для кліку від 1 до 10.\n3) Дай 2 короткі поради, як зробити краще.\nВідповідай українською, коротко.",
                images=[_b64_image(thumb_bytes)], options={"temperature": 0.4},
            ).strip()
        except Exception as e:  # noqa: BLE001
            job.update(log_line=f"AI-зір: {e}")

    # ---- субтитри
    job.update(55, "Читаю субтитри…")
    transcript = None
    try:
        t = youtube.fetch_transcript(raw)
        if t:
            parts = _transcript_parts(t["segments"])
            dur_min = max((n.get("duration") or 60) / 60, 0.5)
            transcript = {"lang": t["lang"], "kind": t["kind"], **parts, "wpm": round(parts["words"] / dur_min)}
    except Exception as e:  # noqa: BLE001
        job.update(log_line=f"Субтитри: {e}")

    # ---- швидкі висновки (без AI)
    checks = _video_checks(n, metrics, channel, bm, tr, thumb, transcript)

    result = {
        "kind": "video",
        "video": {
            "id": n["id"], "title": n["title"], "url": f"https://www.youtube.com/watch?v={n['id']}",
            "thumb": thumb["url"], "channel_title": n.get("channel_title"), "channel_id": n.get("channel_id"),
            "published_at": n.get("published_at"), "duration": n.get("duration"), "views": views, "likes": likes,
            "comments": comments, "tags": n.get("tags") or [], "description": (n.get("description") or "")[:2500],
            "is_short": bool(n["is_short"]), "language": n.get("language"),
            "language_label": LANG_LABELS.get(n.get("language") or "", n.get("language")),
            "primary_cat": stats.cat_meta(n.get("primary_cat") or "other"),
            "categories": [stats.cat_meta(c) for c in n.get("categories") or []],
            "chapters": n.get("chapters"), "yt_category": n.get("yt_category"), "music": n.get("music"),
            "audio_tracks": n.get("audio_tracks"),
        },
        "metrics": metrics, "channel": channel, "benchmarks": bm, "title_report": tr, "thumbnail": thumb,
        "transcript": transcript, "checks": checks, "ai": None,
    }
    job.result = result

    # ---- AI-звіт
    if ai_ok:
        job.update(65, "AI пише розбір відео…")
        prompt = _video_prompt(result)
        try:
            result["ai"] = llm.chat(prompt, on_token=job.add_partial).strip()
        except Exception as e:  # noqa: BLE001
            result["ai_error"] = str(e)
    else:
        result["ai_error"] = "Ollama не запущена — AI-розбір пропущено. Числові метрики нижче працюють і без AI."
    _save_analysis(aid, "video", n["title"], video_id, f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg", result)
    job.update(100, "Готово")
    return result


def _video_checks(n, m, ch, bm, tr, thumb, transcript) -> list[dict]:
    out = []
    if m.get("outlier"):
        x = m["outlier"]
        if x >= 2:
            out.append({"level": "good", "text": f"Відео набрало в {x}× більше за типове відео каналу — це «вистрілило»."})
        elif x <= 0.5:
            out.append({"level": "bad", "text": f"Відео набрало лише {x}× від типового для каналу — нижче норми."})
        else:
            out.append({"level": "info", "text": f"Результат на рівні каналу (×{x} від медіани {_fmt_n(ch.get('median_views'))})."})
    if m.get("views_to_subs") is not None:
        r = m["views_to_subs"]
        if r >= 1:
            out.append({"level": "good", "text": f"Переглядів більше, ніж підписників (×{r}) — відео пішло в рекомендації до нових глядачів."})
        elif r < 0.05:
            out.append({"level": "bad", "text": f"Переглядів лише {round(r * 100, 1)}% від кількості підписників — алгоритм майже не просуває."})
    p = m.get("peer")
    if p:
        lvl = "good" if p["percentile"] >= 70 else "bad" if p["percentile"] < 30 else "info"
        out.append({"level": lvl, "text": f"Краще за {p['percentile']}% відео {'ніші' if p['scope'] == 'niche' else _niche_name()} схожого віку в базі "
                                          f"(медіана {_fmt_n(p['median'])}, порівняно з {p['peers']} відео)."})
    if m.get("engagement") is not None and bm.get("median_engagement"):
        e, me = m["engagement"], bm["median_engagement"]
        if e >= me * 1.3:
            out.append({"level": "good", "text": f"Залученість {e}% — вище медіани ніші ({me}%). Глядачі активно лайкають і коментують."})
        elif e <= me * 0.7:
            out.append({"level": "warn", "text": f"Залученість {e}% нижча за медіану ніші ({me}%). Проси лайк/коментар у моменті емоції, задавай питання глядачам."})
    if not n["is_short"] and bm.get("median_duration") and n.get("duration"):
        d, md = n["duration"], bm["median_duration"]
        if d < md * 0.5:
            out.append({"level": "info", "text": f"Відео коротше за типове в ніші ({_fmt_dur(d)} проти {_fmt_dur(md)})."})
        elif d > md * 2:
            out.append({"level": "info", "text": f"Відео довше за типове в ніші ({_fmt_dur(d)} проти {_fmt_dur(md)}) — важливе утримання."})
    if not n["is_short"] and (n.get("duration") or 0) > 480 and not n.get("chapters"):
        out.append({"level": "warn", "text": "Немає таймкодів (розділів) — додай їх в опис, це допомагає утриманню і пошуку."})
    at = n.get("audio_tracks")
    if at:
        names = ", ".join(LANG_LABELS.get(x, x).lower() for x in at["langs"][:8]) + ("…" if len(at["langs"]) > 8 else "")
        orig = f" Оригінал — {LANG_LABELS.get(at['original'], at['original']).lower()}." if at.get("original") else ""
        out.append({"level": "good", "text": f"Багатомовний дубляж: {len(at['langs'])} аудіодоріжок ({names}).{orig} YouTube показує "
                                             "відео кожному глядачу його мовою — так великі канали збирають перегляди з різних країн. "
                                             "Спробуй автодубляж у YouTube Studio."})
    if len(n.get("tags") or []) < 3:
        out.append({"level": "warn", "text": "Тегів майже немає — додай 8–15 тегів з назвами ніші, модів, челенджу."})
    if thumb.get("metrics"):
        sc = thumb["metrics"]["score"]
        out.append({"level": "good" if sc >= 70 else "warn" if sc >= 45 else "bad",
                    "text": f"Технічна оцінка превʼю: {sc}/100 (яскравість, контраст, кольори, різкість)."})
    if transcript and transcript.get("wpm") and not n["is_short"]:
        w = transcript["wpm"]
        if w < 60:
            out.append({"level": "info", "text": f"Мало мовлення ({w} слів/хв) — геймплей без коментарів утримує гірше, ніж з реакціями автора."})
    return out


def _video_prompt(r: dict) -> str:
    v, m, ch, tr, th, tp, bm = r["video"], r["metrics"], r["channel"], r["title_report"], r["thumbnail"], r["transcript"], r["benchmarks"]
    lines = [
        f"Проаналізуй YouTube-відео з ніші {_niche_name()} і поясни, чому воно набрало (або не набрало) перегляди.",
        "",
        f"ВІДЕО: «{v['title']}» — канал {v['channel_title']} ({_fmt_n(ch.get('subs'))} підписників)",
        f"- Формат: {'Shorts' if v['is_short'] else 'довге відео'}, тривалість {_fmt_dur(v['duration'])}, мова {v.get('language_label') or '—'}",
        f"- Опубліковано {m['age_days']} дн. тому; перегляди {_fmt_n(v['views'])} (~{_fmt_n(m['views_per_day'])} на день)",
        f"- Лайки {_fmt_n(v['likes'])}, коментарі {_fmt_n(v['comments'])}, залученість {m.get('engagement') or '—'}% (медіана ніші {bm.get('median_engagement') or '—'}%)",
        f"- Ніша: {v['primary_cat']['label']}; теги: {', '.join(v['tags'][:12]) or 'немає'}",
    ]
    if v.get("audio_tracks"):
        lines.append(f"- Дубляж: {len(v['audio_tracks']['langs'])} аудіодоріжок ({', '.join(v['audio_tracks']['langs'])}), "
                     f"оригінал {v['audio_tracks'].get('original') or '—'}")
    if ch.get("median_views"):
        lines.append(f"- Типове відео каналу: {_fmt_n(ch['median_views'])} переглядів → це відео ×{m.get('outlier')}")
    if m.get("views_to_subs") is not None:
        lines.append(f"- Перегляди / підписники: ×{m['views_to_subs']}")
    if m.get("peer"):
        lines.append(f"- Краще за {m['peer']['percentile']}% відео схожого віку в базі")
    lines.append(f"- Назва: {len(v['title'])} символів; " + "; ".join(tr["good"] + tr["tips"]))
    if th.get("ai"):
        lines.append(f"- Превʼю (опис AI): {th['ai'][:600]}")
    if th.get("metrics"):
        lines.append(f"- Технічна оцінка превʼю {th['metrics']['score']}/100")
    if tp:
        lines.append(f"- Перші 40 секунд (субтитри): «{tp['hook'][:700]}»")
        if tp.get("excerpt"):
            lines.append(f"- Фрагменти далі: «{tp['excerpt'][:1500]}»")
    if v.get("description"):
        lines.append(f"- Опис (початок): {v['description'][:400]}")
    lines += ["", _niche_block(bm), "",
              "Напиши звіт у Markdown з розділами:",
              "### Вердикт (1–2 речення)",
              "### Чому спрацювало / не спрацювало (3–5 пунктів з цифрами)",
              "### Назва і превʼю",
              "### Зміст і хук",
              "### Що взяти собі (4–5 ідей для мого відео в цій ніші)",
              "Пиши коротко і конкретно. Відповідь — українською."]
    return "\n".join(lines)


# ---------------------------------------------------------------- канал

CHANNEL_DEPTH = {"normal": 300, "deep": 1000, "quick": 120}


def _q(vals: list, p: float):
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * p
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return int(s[f] + (s[c] - s[f]) * (k - f))


def _summary(vs: list[dict]) -> dict | None:
    if not vs:
        return None
    views = [v["view_count"] for v in vs]
    med = statistics.median(views)
    stamps = sorted(v["published_at"] for v in vs if v.get("published_at"))
    span_days = (stamps[-1] - stamps[0]) / 86400 if len(stamps) >= 2 else 0
    per_week = round((len(stamps) - 1) / (span_days / 7), 1) if len(stamps) >= 3 and span_days > 0 else None
    durs = [v["duration"] for v in vs if v.get("duration")]
    hits = sum(1 for x in views if med and x >= 2 * med)
    dead = sum(1 for x in views if med and x < 0.3 * med)
    return {"count": len(vs), "median_views": int(med), "avg_views": int(sum(views) / len(views)), "total_views": sum(views),
            "p25": _q(views, 0.25), "p75": _q(views, 0.75), "p90": _q(views, 0.9),
            "uploads_per_week": per_week, "median_duration": int(statistics.median(durs)) if durs else None,
            "best": max(views), "worst": min(views),
            "hit_share": round(100 * hits / len(vs), 1), "dead_share": round(100 * dead / len(vs), 1),
            "span_days": round(span_days) if span_days else None}


def _blocks(vs: list[dict], size: int) -> list[dict]:
    """Динаміка за порядком публікації: медіана кожних `size` відео (від нових до старих)."""
    out = []
    for i in range(0, min(len(vs), size * 12), size):
        chunk = vs[i:i + size]
        if len(chunk) < max(3, size // 2):
            break
        views = [v["view_count"] for v in chunk]
        stamps = [v["published_at"] for v in chunk if v.get("published_at")]
        out.append({"from": i + 1, "to": i + len(chunk), "median_views": int(statistics.median(views)),
                    "best": max(views), "date": max(stamps) if stamps else None})
    return out


def _monthly(vs: list[dict]) -> list[dict]:
    by: dict = defaultdict(list)
    for v in vs:
        if v.get("published_at"):
            by[time.strftime("%Y-%m", time.localtime(v["published_at"]))].append(v["view_count"])
    return [{"month": m, "videos": len(x), "median_views": int(statistics.median(x)), "views": sum(x)}
            for m, x in sorted(by.items())][-18:]


def _word_power(vs: list[dict], base_med: float, min_n: int = 3) -> list[dict]:
    """Слова в назвах і медіана переглядів відео з ними відносно норми каналу."""
    if not base_med or len(vs) < 12:
        return []
    by: dict = defaultdict(list)
    for v in vs:
        for w in set(tokenize(v["title"])):
            if len(w) >= 3:
                by[w].append(v["view_count"])
    out = [{"word": w, "videos": len(x), "median_views": int(statistics.median(x)),
            "ratio": round(statistics.median(x) / base_med, 2)}
           for w, x in by.items() if len(x) >= min_n and len(x) <= len(vs) * 0.6]
    out.sort(key=lambda r: (r["ratio"], r["videos"]), reverse=True)
    return out


def _dur_buckets(vs: list[dict], base_med: float) -> list[dict]:
    edges = [(0, 300, "до 5 хв"), (300, 600, "5–10 хв"), (600, 900, "10–15 хв"), (900, 1200, "15–20 хв"),
             (1200, 1800, "20–30 хв"), (1800, 3600, "30–60 хв"), (3600, 10**7, "60+ хв")]
    out = []
    for a, b, label in edges:
        x = [v["view_count"] for v in vs if v.get("duration") and a <= v["duration"] < b]
        if len(x) >= 2:
            m = int(statistics.median(x))
            out.append({"label": label, "videos": len(x), "median_views": m, "ratio": round(m / base_med, 2) if base_med else None})
    return out


def _enrich_recent(job: Job, ids: list[str], p0: float, p1: float) -> dict:
    """Точні дані (дата, лайки, коментарі, теги) для свіжих відео каналу."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from .collector import _store_full
    got: dict = {}
    if not ids:
        return got
    done = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(youtube.video_details, vid): vid for vid in ids}
        for f in as_completed(futs):
            done += 1
            try:
                n = f.result()
                _store_full(n)
                got[n["id"]] = n
            except youtube.YouTubeError as e:
                if "обмежив" in str(e):
                    for ff in futs:
                        ff.cancel()
                    break
            except Exception as e:  # noqa: BLE001
                log.warning("channel enrich %s: %s", futs[f], e)
            if done % 4 == 0 or done == len(ids):
                job.update(p0 + (p1 - p0) * done / len(ids), f"Точні дані свіжих відео… {done}/{len(ids)}")
    return got


# ---------------------------------------------------------------- схожі канали

def _doc(titles: list[str]) -> Counter:
    """Профіль контенту: слова і пари слів із назв."""
    c: Counter = Counter()
    for t in titles:
        toks = [w for w in tokenize(t) if len(w) >= 3]
        seen = set(toks) | {f"{a} {b}" for a, b in zip(toks, toks[1:])}
        c.update(seen)
    return c


def _cosine(a: dict, b: dict) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = sum(v * v for v in a.values()) ** 0.5
    nb = sum(v * v for v in b.values()) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def _tfidf(docs: dict[str, Counter]) -> dict[str, dict]:
    import math
    n = len(docs)
    df: Counter = Counter()
    for d in docs.values():
        df.update(d.keys())
    out = {}
    for k, d in docs.items():
        tot = sum(d.values()) or 1
        out[k] = {w: (c / tot) * math.log(1 + n / (1 + df[w])) for w, c in d.items() if df[w] < n * 0.5 or n < 6}
    return out


def _search_related(query: str, short: bool) -> list[dict]:
    """Пошук за релевантністю (як «схожі відео»): Shorts — відео до 4 хв."""
    from urllib.parse import quote
    sp = youtube.sp_param(sort=0, type_=1, duration=1 if short else None)
    info = youtube._extract("flat", f"https://www.youtube.com/results?search_query={quote(query)}&sp={quote(sp)}", playlistend=60)
    out = []
    for e in info.get("entries") or []:
        n = youtube.norm_flat(e or {}, views_exact=True)
        if n and n.get("channel_id"):
            if short:
                n["is_short"] = 1
            out.append(n)
    return out


def similar_channels(job: Job, my_id: str, my_titles: list[str], my_best: list[str], fmt: str, my_med: int,
                     p0: float, p1: float, want: int = 50) -> list[dict]:
    """50 каналів зі схожим контентом + свіжа статистика кожного, щоб порівняти, хто залітає більше."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    is_short = 1 if fmt == "short" else 0
    my_doc = _doc(my_titles)
    if not my_doc:
        return []

    prof = niches.active()
    anchor = (prof.get("queries_core") or [prof["name"]])[0]  # слово теми, яке додаємо до запитів
    # 1) пошук YouTube: назви моїх найкращих і свіжих відео (YouTube сам підтягує схожий контент) + ключові фрази
    def clean(t):
        t = re.sub(r"#\S+", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t if niche_match(t) else f"{t} {anchor}"
    title_q = list(dict.fromkeys(clean(t) for t in my_best if t))[:16]
    pairs = [w for w, c in my_doc.most_common(80) if " " in w and c >= 2][:6]
    kw_q = [f"{anchor} {w}" for w in pairs]
    job.update(p0, f"Шукаю схожі канали ({len(title_q) + len(kw_q)} запитів)…")
    appear: Counter = Counter()
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_search_related, q, bool(is_short)) for q in title_q + kw_q]
        if is_short:
            futs += [ex.submit(youtube.search_shorts, q, 40, "month") for q in kw_q]
        for f in as_completed(futs):
            try:
                res = f.result()
            except Exception as e:  # noqa: BLE001
                log.warning("similar search: %s", e)
                continue
            with db.conn() as c:
                for v in res:
                    db.upsert_video(c, v, "similar")
            for cid in {v["channel_id"] for v in res if v.get("channel_id") and v["channel_id"] != my_id}:
                appear[cid] += 1
    job.check()

    # 2) кандидати: ті, хто часто трапляється поруч у пошуку, + схожі за назвами з бази
    rows = db.rows(
        "SELECT channel_id, title FROM videos WHERE is_short = ? AND channel_id IS NOT NULL AND channel_id != ? AND is_mc = 1",
        (is_short, my_id),
    )
    by_ch: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_ch[r["channel_id"]].append(r["title"])
    docs = {cid: _doc(ts) for cid, ts in by_ch.items()}
    docs["__me__"] = my_doc
    vec = _tfidf(docs)
    me = vec.pop("__me__")
    by_text = [cid for cid, sc in sorted(((cid, _cosine(me, v)) for cid, v in vec.items()), key=lambda x: x[1], reverse=True) if sc > 0.02]
    # лише канали, чиї знайдені відео — справді з ніші (відсіюємо сторонні з пошуку ще до перевірки)
    mc_pre = {r["channel_id"]: r["mc"] for r in db.rows(
        "SELECT channel_id, AVG(is_mc) AS mc FROM videos WHERE channel_id IS NOT NULL GROUP BY channel_id")}
    by_search = [cid for cid, _ in appear.most_common() if (mc_pre.get(cid) or 0) >= 0.5]
    cands: list[str] = []
    for a, b in zip(by_search + [None] * len(by_text), by_text + [None] * len(by_search)):
        for cid in (a, b):
            if cid and cid not in cands:
                cands.append(cid)
        if len(cands) >= want * 4:
            break
    if not cands:
        return []

    # 3) свіжі відео кожного кандидата — для чесного рейтингу і точнішої схожості
    job.update(p0 + (p1 - p0) * 0.2, f"Перевіряю {len(cands)} каналів… 0/{len(cands)}")
    fresh: dict[str, dict] = {}
    done = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(youtube.channel_info, cid, 30, "shorts" if is_short else "videos"): cid for cid in cands}
        for f in as_completed(futs):
            done += 1
            cid = futs[f]
            try:
                ci = f.result()
                vids = [v for v in ci["videos"] if v.get("view_count") is not None]
                if (ci.get("tab") == "shorts") != bool(is_short):
                    vids = []
                fresh[cid] = {**ci, "videos": vids}
                with db.conn() as c:
                    db.upsert_channel(c, {"id": cid, "title": ci["title"], "handle": ci.get("handle"), "subscribers": ci.get("subscribers"),
                                          "avatar": ci.get("avatar"), "description": ci.get("description")})
                    for v in vids:
                        v["channel_id"] = v.get("channel_id") or cid
                        db.upsert_video(c, v, "channel")
                        db.add_video_snapshot(c, v["id"], v["view_count"])
            except Exception as e:  # noqa: BLE001
                log.debug("similar channel %s: %s", cid, e)
            if done % 5 == 0 or done == len(cands):
                job.update(p0 + (p1 - p0) * (0.2 + 0.8 * done / len(cands)), f"Перевіряю схожі канали… {done}/{len(cands)}")

    # 4) лише канали ніші; схожість = назви (TF-IDF) + як часто канал поруч у пошуку
    mc_share = {r["channel_id"]: r["mc"] for r in db.rows(
        f"SELECT channel_id, AVG(is_mc) AS mc FROM videos WHERE channel_id IN ({','.join('?' * len(fresh)) or 'NULL'}) GROUP BY channel_id",
        list(fresh))}
    docs2 = {cid: _doc([v["title"] for v in fr["videos"]]) for cid, fr in fresh.items()
             if len(fr["videos"]) >= 5 and (mc_share.get(cid) or 0) >= 0.5}
    log.info("similar: appear=%d cands=%d fresh=%d enough=%d in_niche=%d", len(appear), len(cands), len(fresh),
             sum(1 for fr in fresh.values() if len(fr["videos"]) >= 5), len(docs2))
    if not docs2:
        return []
    docs2["__me__"] = my_doc
    vec2 = _tfidf(docs2)
    me2 = vec2.pop("__me__")
    max_app = max(appear.values()) if appear else 1
    raw = {cid: _cosine(me2, v) + 0.12 * min(1.0, appear.get(cid, 0) / max(2, max_app)) for cid, v in vec2.items()}
    top_raw = max(raw.values()) or 1
    out = []
    for cid, v in vec2.items():
        fr = fresh[cid]
        vids = fr["videos"]
        views = [x["view_count"] for x in vids]
        med = int(statistics.median(views))
        best = max(vids, key=lambda x: x["view_count"])
        thr = max(2 * my_med, 10000) if my_med else 100000
        common = [w for w in sorted(me2, key=lambda w: me2[w] * v.get(w, 0), reverse=True)[:4] if v.get(w)]
        out.append({
            "id": cid, "title": fr.get("title"), "handle": fr.get("handle"), "avatar": fr.get("avatar"),
            "url": fr.get("url"), "subs": fr.get("subscribers"),
            "similarity": round(100 * raw[cid] / top_raw), "_raw": raw[cid],
            "median_views": med, "avg_views": int(sum(views) / len(views)), "videos": len(vids),
            "hit_share": round(100 * sum(1 for x in views if x >= thr) / len(views)),
            "vs_me": round(med / my_med, 2) if my_med else None,
            "best": {"id": best["id"], "title": best["title"], "views": best["view_count"],
                     "thumb": f"https://i.ytimg.com/vi/{best['id']}/mqdefault.jpg"},
            "common": common,
        })
    out.sort(key=lambda x: x["_raw"], reverse=True)
    out = [x for x in out if x["_raw"] >= 0.008][:want]
    out.sort(key=lambda x: x["median_views"], reverse=True)
    for i, x in enumerate(out):
        x.pop("_raw", None)
        x["rank"] = i + 1
    return out


def analyze_channel(job: Job, aid: str, ref: str) -> dict:
    s = get_settings()
    depth = int(s.get("channel_videos") or 300)
    job.update(4, f"Отримую до {depth} відео каналу…")
    ci = youtube.channel_info(ref, depth, "videos")
    if ci.get("tab") == "shorts":
        shorts, ci_videos = ci["videos"], []
    else:
        ci_videos = ci["videos"]
        job.update(18, f"Отримую до {depth} Shorts каналу…")
        try:
            cs = youtube.channel_info(ci["id"] or ref, depth, "shorts")
            shorts = cs["videos"] if cs.get("tab") == "shorts" else []
        except Exception:  # noqa: BLE001
            shorts = []
    vids = [v for v in ci_videos if v.get("view_count") is not None]
    shorts = [v for v in shorts if v.get("view_count") is not None]
    if not vids and not shorts:
        raise ValueError("На каналі не знайдено відео.")
    subs = ci.get("subscribers")
    job.check()

    # усе знайдене — в базу: канал зʼявиться в топах, а його відео — у статистиці ніші
    job.update(30, f"Зберігаю {len(vids) + len(shorts)} відео в базу…")
    with db.conn() as c:
        db.upsert_channel(c, {"id": ci["id"], "title": ci["title"], "handle": ci.get("handle"), "subscribers": subs,
                              "avatar": ci.get("avatar"), "description": ci.get("description")})
        for v in vids + shorts:
            v["channel_id"] = v.get("channel_id") or ci["id"]
            v["channel_title"] = v.get("channel_title") or ci["title"]
            db.upsert_video(c, v, "channel")
            db.add_video_snapshot(c, v["id"], v["view_count"])

    # свіжі відео — з точними датами, лайками й коментарями
    n_enrich = int(s.get("channel_enrich") or 40)
    recent_ids = [v["id"] for v in vids[:n_enrich * 2 // 3]] + [v["id"] for v in shorts[:n_enrich // 3 if vids else n_enrich]]
    job.update(34, "Точні дані свіжих відео…")
    full = _enrich_recent(job, recent_ids, 34, 55)
    for v in vids + shorts:
        n = full.get(v["id"])
        if n:
            for k in ("published_at", "duration", "like_count", "comment_count", "tags", "primary_cat", "categories"):
                if n.get(k) is not None:
                    v[k] = n[k]
            if n.get("view_count"):
                v["view_count"] = n["view_count"]
    job.check()
    job.update(56, "Рахую статистику…")

    long_s, short_s = _summary(vids), _summary(shorts)
    lmed = long_s["median_views"] if long_s else None
    smed = short_s["median_views"] if short_s else None
    med = lmed or smed or 0

    def vout(v, base_med):
        return {"id": v["id"], "title": v["title"], "views": v["view_count"], "published_at": v.get("published_at"),
                "duration": v.get("duration"), "likes": v.get("like_count"), "comments": v.get("comment_count"),
                "thumb": f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg",
                "url": f"https://www.youtube.com/{'shorts/' if v.get('is_short') else 'watch?v='}{v['id']}",
                "ratio": round(v["view_count"] / base_med, 2) if base_med else None,
                "is_short": int(bool(v.get("is_short"))),
                "primary_cat": stats.cat_meta(v.get("primary_cat") or "other")}

    long_out = [vout(v, lmed) for v in vids]
    short_out = [vout(v, smed) for v in shorts]
    outliers = sorted([v for v in long_out if v["ratio"]], key=lambda v: v["ratio"], reverse=True)[:10]
    under = sorted([v for v in long_out if v["ratio"]], key=lambda v: v["ratio"])[:8]
    s_outliers = sorted([v for v in short_out if v["ratio"]], key=lambda v: v["ratio"], reverse=True)[:10]
    s_under = sorted([v for v in short_out if v["ratio"]], key=lambda v: v["ratio"])[:8]

    def cats_of(vs, base):
        by = defaultdict(list)
        for v in vs:
            by[v.get("primary_cat") or "other"].append(v["view_count"])
        return sorted([{**stats.cat_meta(k), "videos": len(x), "median_views": int(statistics.median(x)),
                        "ratio": round(statistics.median(x) / base, 2) if base else None} for k, x in by.items()],
                      key=lambda c: c["median_views"], reverse=True)

    def engagement(vs):
        rows = [v for v in vs if v.get("like_count") is not None and v["view_count"]]
        if len(rows) < 3:
            return None
        lk = [100 * v["like_count"] / v["view_count"] for v in rows]
        cm = [100 * (v.get("comment_count") or 0) / v["view_count"] for v in rows]
        return {"videos": len(rows), "like_rate": round(statistics.median(lk), 2), "comment_rate": round(statistics.median(cm), 3)}

    tp = stats._title_patterns([{"title": v["title"], "view_count": v["view_count"]} for v in vids]) if len(vids) >= 8 else None
    stp = stats._title_patterns([{"title": v["title"], "view_count": v["view_count"]} for v in shorts]) if len(shorts) >= 8 else None
    wp_long, wp_short = _word_power(vids, lmed), _word_power(shorts, smed)

    def trend(vs):
        # найсвіжіші відео ще набирають перегляди — пропускаємо ті, що молодші за 5 днів
        fresh = db.now() - 5 * 86400
        skip = 0
        for i, v in enumerate(vs):
            if v.get("published_at") and v["published_at"] > fresh:
                skip = i + 1
        rest = vs[skip:]
        if len(rest) < 20:
            return None
        k = min(10 if len(rest) < 100 else 20, len(rest) // 3)
        new = statistics.median(v["view_count"] for v in rest[:k])
        old = statistics.median(v["view_count"] for v in rest[k:k * 3])
        return {"recent_n": k, "skipped_fresh": skip, "recent_median": int(new), "before_median": int(old),
                "change": round(new / old, 2) if old else None}

    result = {
        "kind": "channel",
        "channel": {"id": ci["id"], "title": ci["title"], "handle": ci.get("handle"), "subs": subs, "avatar": ci.get("avatar"),
                    "url": ci.get("url"), "description": ci.get("description")},
        "long": long_s, "shorts_summary": short_s,
        "videos": long_out[:120], "shorts": short_out[:120],
        "outliers": outliers, "underperformers": under,
        "shorts_outliers": s_outliers, "shorts_underperformers": s_under,
        "categories": cats_of(vids, lmed), "shorts_categories": cats_of(shorts, smed),
        "title_patterns": tp, "shorts_title_patterns": stp,
        "words_good": [w for w in wp_long if w["ratio"] >= 1.2][:15], "words_bad": sorted([w for w in wp_long if w["ratio"] <= 0.8], key=lambda w: w["ratio"])[:10],
        "shorts_words_good": [w for w in wp_short if w["ratio"] >= 1.2][:15], "shorts_words_bad": sorted([w for w in wp_short if w["ratio"] <= 0.8], key=lambda w: w["ratio"])[:10],
        "durations": _dur_buckets(vids, lmed),
        "blocks": _blocks(vids, 10) if len(vids) >= 20 else _blocks(vids, 5),
        "shorts_blocks": _blocks(shorts, 20) if len(shorts) >= 40 else _blocks(shorts, 10),
        "monthly": _monthly(vids),
        "trend": trend(vids), "shorts_trend": trend(shorts),
        "engagement": engagement(vids), "shorts_engagement": engagement(shorts),
        "views_to_subs": round(med / subs, 3) if subs and med else None,
        "fetched": {"long": len(vids), "shorts": len(shorts), "exact": len(full), "depth": depth},
        "ai": None,
    }
    job.result = result

    # 50 схожих каналів з рейтингом (для Shorts-каналу — за Shorts)
    sim_fmt = "short" if len(shorts) >= max(10, len(vids)) else "long"
    try:
        result["similar"] = similar_channels(
            job, ci["id"], [v["title"] for v in (shorts if sim_fmt == "short" else vids)],
            [v["title"] for v in sorted(shorts if sim_fmt == "short" else vids, key=lambda v: v["view_count"], reverse=True)[:10]]
            + [v["title"] for v in (shorts if sim_fmt == "short" else vids)[:6]], sim_fmt,
            (smed if sim_fmt == "short" else lmed) or 0, 58, 86)
        result["similar_fmt"] = sim_fmt
    except Exception as e:  # noqa: BLE001
        if "Скасовано" in str(e) or e.__class__.__name__ == "Cancelled":
            raise
        log.warning("similar channels: %s", e)
        result["similar"], result["similar_error"] = [], str(e)
    job.result = result
    job.check()

    if llm.ensure_running(8) and llm.active_model():
        job.update(88, "AI пише стратегію для каналу…")
        try:
            result["ai"] = llm.chat(_channel_prompt(result), on_token=job.add_partial,
                                    options={"num_ctx": max(16384, int(s.get("ai_ctx") or 16384))}).strip()
        except Exception as e:  # noqa: BLE001
            result["ai_error"] = str(e)
    else:
        result["ai_error"] = "Ollama не запущена — AI-розбір пропущено."
    _save_analysis(aid, "channel", ci["title"] or ref, ref, ci.get("avatar"), result)
    job.update(100, "Готово")
    return result


def _vline(v: dict) -> str:
    extra = []
    if v.get("published_at"):
        extra.append(time.strftime("%d.%m.%y", time.localtime(v["published_at"])))
    if v.get("duration") and not v.get("is_short"):
        extra.append(_fmt_dur(v["duration"]))
    if v.get("ratio") is not None:
        extra.append(f"×{v['ratio']}")
    return f"«{v['title']}» {_fmt_n(v['views'])} ({', '.join(extra)})"


def _channel_prompt(r: dict) -> str:
    ch, ls, ss = r["channel"], r["long"], r["shorts_summary"]
    lines = [f"Проаналізуй YouTube-канал у ніші {_niche_name()}: «{ch['title']}» ({_fmt_n(ch.get('subs'))} підписників). "
             f"Я зібрав {r['fetched']['long']} довгих відео і {r['fetched']['shorts']} Shorts — використовуй цифри нижче."]

    def block(name, sm, tr, eng, outl, under, cats, good, bad, tp, items):
        if not sm:
            return
        lines.append(f"\n## {name} ({sm['count']} шт.)")
        lines.append(f"Медіана {_fmt_n(sm['median_views'])}, середнє {_fmt_n(sm['avg_views'])}, 25-й/75-й/90-й перцентиль "
                     f"{_fmt_n(sm['p25'])}/{_fmt_n(sm['p75'])}/{_fmt_n(sm['p90'])}, найкраще {_fmt_n(sm['best'])}. "
                     f"Хітів (×2 від медіани) {sm['hit_share']}%, провалів (<0.3×) {sm['dead_share']}%. "
                     f"Частота ~{sm['uploads_per_week'] or '—'}/тиждень. Типова тривалість {_fmt_dur(sm['median_duration'])}.")
        if tr:
            lines.append(f"Динаміка (без {tr['skipped_fresh']} наймолодших, що ще набирають): останні {tr['recent_n']} — медіана "
                         f"{_fmt_n(tr['recent_median'])}, попередні {tr['recent_n'] * 2} — {_fmt_n(tr['before_median'])} (×{tr['change']}).")
        if eng:
            lines.append(f"Залученість (по {eng['videos']} свіжих): лайки {eng['like_rate']}% від переглядів, коментарі {eng['comment_rate']}%.")
        if cats:
            lines.append("Теми (медіана, × від норми): " + ", ".join(f"{c['label']} {c['videos']} шт. ×{c['ratio']}" for c in cats[:10]))
        if good:
            lines.append("Слова в назвах, що дають більше переглядів: " + ", ".join(f"{w['word']} ×{w['ratio']} ({w['videos']})" for w in good[:12]))
        if bad:
            lines.append("Слова, з якими гірше: " + ", ".join(f"{w['word']} ×{w['ratio']} ({w['videos']})" for w in bad[:8]))
        if tp and tp.get("features"):
            lines.append(f"Назви топ-20%: сер. довжина {tp['top_avg_len']} симв. (решта {tp['rest_avg_len']}).")
        if outl:
            lines.append("НАЙКРАЩІ відносно норми: " + " | ".join(_vline(v) for v in outl[:10]))
        if under:
            lines.append("НАЙСЛАБШІ: " + " | ".join(_vline(v) for v in under[:8]))
        if items:
            lines.append("Останні (від нових): " + " | ".join(_vline(v) for v in items[:40]))

    block("ДОВГІ ВІДЕО", ls, r.get("trend"), r.get("engagement"), r.get("outliers"), r.get("underperformers"),
          r.get("categories"), r.get("words_good"), r.get("words_bad"), r.get("title_patterns"), r.get("videos"))
    if r.get("durations"):
        lines.append("Тривалість → медіана: " + ", ".join(f"{d['label']} {d['videos']} шт. ×{d['ratio']}" for d in r["durations"]))
    block("SHORTS", ss, r.get("shorts_trend"), r.get("shorts_engagement"), r.get("shorts_outliers"), r.get("shorts_underperformers"),
          r.get("shorts_categories"), r.get("shorts_words_good"), r.get("shorts_words_bad"), r.get("shorts_title_patterns"), r.get("shorts"))
    sim = r.get("similar") or []
    if sim:
        fm = "Shorts" if r.get("similar_fmt") == "short" else "довгих відео"
        lines.append(f"\n## СХОЖІ КАНАЛИ (рейтинг за медіаною {fm}, останні 30)")
        for x in sim[:15]:
            lines.append(f"- {x['title']} ({_fmt_n(x.get('subs'))} підп.): медіана {_fmt_n(x['median_views'])}"
                         + (f", ×{x['vs_me']} від цього каналу" if x.get("vs_me") else "")
                         + f", схожість {x['similarity']}%. Найкраще: «{x['best']['title']}» {_fmt_n(x['best']['views'])}")
    lines += ["", "Напиши звіт у Markdown:",
              "### Загальна оцінка каналу (стан, ріст чи спад — з цифрами)",
              "### Конкуренти: хто зі схожих каналів залітає краще і що вони роблять інакше (назви, теми)",
              "### Формула хітів: які теми, слова і формати дають перегляди",
              "### Що не працює і чому",
              "### Довгі vs Shorts: що робити з кожним",
              "### План на місяць: 8 НОВИХ ідей відео з готовими назвами (у стилі найкращих назв каналу, але не повторюй наявні назви)",
              "### Регулярність і тривалість",
              "Опирайся на конкретні назви й цифри з даних. Коротко і по ділу. Відповідь — українською."]
    return "\n".join(lines)


# ---------------------------------------------------------------- завантажений файл

def analyze_file(job: Job, aid: str, path: Path, orig_name: str, user_title: str = "", user_notes: str = "",
                 delete_after: bool = True) -> dict:
    s = get_settings()
    out_dir = MEDIA_DIR / aid
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        job.update(3, "Читаю параметри відео…")
        info = media.probe(path)
        dur = info["duration"] or 0
        if dur <= 0:
            raise RuntimeError("Не вдалося визначити тривалість відео.")
        is_short = info["vertical"] and dur <= 185

        # ---- кадри
        job.update(6, "Витягую кадри…")
        n_frames = 12 if dur > 60 else 8
        frames = []
        times = [dur * (i + 0.5) / n_frames for i in range(n_frames)]
        for i, t in enumerate(times):
            fp = out_dir / f"frame_{i:02d}.jpg"
            if media.extract_frame(path, t, fp):
                m = media.image_metrics(Image.open(fp))
                frames.append({"t": round(t, 1), "url": f"/media/{aid}/{fp.name}", "metrics": m, "path": str(fp)})
            job.update(6 + 8 * (i + 1) / n_frames)
        hook_frames = []
        for i, t in enumerate([0.5, 3, 8, 15, 25]):
            if t >= dur:
                break
            fp = out_dir / f"hook_{i}.jpg"
            if media.extract_frame(path, t, fp, 480):
                hook_frames.append({"t": t, "url": f"/media/{aid}/{fp.name}", "path": str(fp)})
        cands = sorted(frames, key=lambda f: f["metrics"]["score"], reverse=True)[:3]

        # ---- склейки
        job.update(15, "Рахую склейки і темп монтажу…")
        cuts = media.scene_cuts(path, dur, lambda p: job.update(15 + 25 * p, f"Темп монтажу… {int(p * 100)}%"))
        shots = []
        prev = 0.0
        for c in cuts + [dur]:
            if c - prev > 0.05:
                shots.append((prev, c - prev))
            prev = c
        longest = max(shots, key=lambda x: x[1]) if shots else (0, dur)
        pacing = {
            "cuts": len(cuts),
            "cuts_per_min": round(len(cuts) / max(dur / 60, 0.1), 1),
            "avg_shot": round(dur / (len(cuts) + 1), 1),
            "first30_cuts": sum(1 for c in cuts if c <= 30),
            "longest_shot": {"start": round(longest[0], 1), "length": round(longest[1], 1)},
            "timeline": _cut_timeline(cuts, dur),
        }

        # ---- звук
        audio = None
        if info["has_audio"]:
            job.update(41, "Аналізую звук (гучність, тиша)…")
            audio = media.audio_stats(path, dur, lambda p: job.update(41 + 12 * p, f"Звук… {int(p * 100)}%"))

        # ---- мовлення
        transcript = None
        if info["has_audio"] and transcribe.available():
            max_min = float(s.get("transcribe_minutes") or 20)
            limit = min(dur, max_min * 60)
            job.update(54, "Готую аудіо для розпізнавання…")
            wav = out_dir / "audio.wav"
            if media.extract_wav(path, wav, limit):
                try:
                    tr = transcribe.transcribe(wav, s.get("whisper_model") or "small", limit,
                                               lambda p, st: job.update(55 + 23 * p, st))
                    segs = tr["segments"]
                    parts = _transcript_parts([(a, t) for a, b, t in segs]) if segs else None
                    if parts:
                        transcript = {
                            "language": tr["language"], "language_label": LANG_LABELS.get(tr["language"], tr["language"]),
                            "segments": [{"start": a, "end": b, "text": t} for a, b, t in segs[:400]],
                            "partial": limit < dur, "minutes": round(limit / 60, 1),
                            **parts, "wpm": round(parts["words"] / max(limit / 60, 0.5)),
                        }
                except Exception as e:  # noqa: BLE001
                    job.update(log_line=f"Розпізнавання мови: {e}")
                finally:
                    try:
                        wav.unlink()
                    except OSError:
                        pass
        elif info["has_audio"]:
            job.update(log_line="faster-whisper не встановлено — пропускаю розпізнавання мови")

        # ---- ніша і бенчмарки
        text_for_cls = " ".join([user_title, user_notes, (transcript or {}).get("hook", ""), (transcript or {}).get("excerpt", "")[:800]])
        cats, primary = classify(text_for_cls)
        bm = stats.benchmarks(primary if primary != "other" else None, is_short)

        checks = _file_checks(info, pacing, audio, transcript, is_short, bm, cands)
        result = {
            "kind": "file",
            "file": {"name": orig_name, **info, "is_short": is_short},
            "user_title": user_title, "user_notes": user_notes,
            "pacing": pacing, "audio": {k: v for k, v in (audio or {}).items() if k != "silences"} if audio else None,
            "silences": (audio or {}).get("silences", [])[:60],
            "frames": [{k: v for k, v in f.items() if k != "path"} for f in frames],
            "hook_frames": [{k: v for k, v in f.items() if k != "path"} for f in hook_frames],
            "thumb_candidates": [{"t": f["t"], "url": f["url"], "score": f["metrics"]["score"]} for f in cands],
            "transcript": transcript, "niche": stats.cat_meta(primary), "niches": [stats.cat_meta(c) for c in cats[:4]],
            "benchmarks": bm, "checks": checks, "vision": None, "ai": None, "seo": None,
        }
        if user_title:
            result["title_report"] = title_report(user_title, bm.get("top_title_len"))
        job.result = result

        # ---- AI
        if llm.ensure_running(8) and llm.active_model():
            if llm.has_vision():
                job.update(80, "AI роздивляється кадри…")
                try:
                    pick = [hook_frames[0]["path"]] if hook_frames else []
                    pick += [f["path"] for f in frames[1::max(1, len(frames) // 3)]][:3]
                    result["vision"] = llm.chat(
                        f"Це кадри з мого відео (ніша {_niche_name()}) в хронологічному порядку (перший — самий початок). "
                        "Опиши в 3–4 реченнях: що відбувається, місця, люди чи персонажі, що в кадрі, стиль і якість картинки. "
                        "Відповідай українською.",
                        images=[_b64_image(p, 640) for p in pick], options={"temperature": 0.3},
                    ).strip()
                except Exception as e:  # noqa: BLE001
                    job.update(log_line=f"AI-зір: {e}")
            job.update(86, "AI пише розбір відео…")
            try:
                result["ai"] = llm.chat(_file_prompt(result), on_token=job.add_partial).strip()
            except Exception as e:  # noqa: BLE001
                result["ai_error"] = str(e)
            job.update(95, "AI підбирає назви, опис і теги…")
            try:
                result["seo"] = _seo(result)
            except Exception as e:  # noqa: BLE001
                job.update(log_line=f"SEO: {e}")
        else:
            result["ai_error"] = "Ollama не запущена — AI-розбір пропущено. Технічний аналіз нижче працює і без AI."
        thumb = cands[0]["url"] if cands else None
        _save_analysis(aid, "file", user_title or orig_name, orig_name, thumb, result)
        job.update(100, "Готово")
        return result
    finally:
        if delete_after:
            try:
                path.unlink()
            except OSError:
                pass


def _cut_timeline(cuts: list[float], dur: float, buckets: int = 40) -> list[int]:
    counts = [0] * buckets
    for c in cuts:
        i = min(buckets - 1, int(c / max(dur, 0.1) * buckets))
        counts[i] += 1
    return counts


def _file_checks(info, pacing, audio, transcript, is_short, bm, cands) -> list[dict]:
    out = []
    if info["height"] < 1080 and not info["vertical"] or info["vertical"] and info["width"] < 1080:
        out.append({"level": "warn", "text": f"Роздільність {info['width']}×{info['height']} — для YouTube краще 1080p або 1440p (більший бітрейт після обробки)."})
    else:
        out.append({"level": "good", "text": f"Роздільність {info['width']}×{info['height']} — добре."})
    if info.get("fps") and info["fps"] < 29:
        out.append({"level": "warn", "text": f"{info['fps']} кадрів/с — для геймплею краще 60 fps (мінімум 30)."})
    if is_short:
        out.append({"level": "info", "text": "Вертикальне відео до 3 хв — YouTube покаже його як Shorts."})
    elif info["vertical"]:
        out.append({"level": "warn", "text": "Вертикальне відео довше 3 хвилин не стане Shorts — скороти або зроби горизонтальним."})
    cpm = pacing["cuts_per_min"]
    if not is_short:
        if cpm < 2:
            out.append({"level": "bad", "text": f"Дуже повільний монтаж: {cpm} склейок/хв, середній план {pacing['avg_shot']} с. Топові відео ніші зазвичай ріжуть кожні 3–8 с."})
        elif cpm < 5:
            out.append({"level": "warn", "text": f"Помірний темп ({cpm} склейок/хв). Прибери паузи й повтори, додай зуми/вставки."})
        else:
            out.append({"level": "good", "text": f"Динамічний монтаж: {cpm} склейок/хв."})
        if pacing["longest_shot"]["length"] > 90:
            ls = pacing["longest_shot"]
            out.append({"level": "warn", "text": f"Довгий план без склейок: {round(ls['length'])} с, починається на {int(ls['start'] // 60)}:{int(ls['start'] % 60):02d}. Тут глядачі можуть піти."})
    if audio:
        l = audio.get("lufs")
        if l is not None:
            if l < -20:
                out.append({"level": "warn", "text": f"Тихий звук: {l} LUFS. YouTube нормалізує до −14 LUFS, але тихий мікс звучить слабко — підніми гучність голосу."})
            elif l > -9:
                out.append({"level": "warn", "text": f"Дуже гучно: {l} LUFS — YouTube притишить, можливі спотворення."})
            else:
                out.append({"level": "good", "text": f"Гучність {l} LUFS — в нормі (ціль YouTube ≈ −14)."})
        if audio.get("true_peak") is not None and audio["true_peak"] > -0.5:
            out.append({"level": "warn", "text": f"Піки до {audio['true_peak']} dBTP — ризик кліпінгу. Постав лімітер на −1 dB."})
        if audio.get("silence_first10", 0) >= 2:
            out.append({"level": "bad", "text": f"У перших 10 секундах {audio['silence_first10']} с тиші — починай одразу з дії або фрази-гачка."})
        if audio.get("silence_pct") and audio["silence_pct"] > 15:
            out.append({"level": "warn", "text": f"Тиша займає {audio['silence_pct']}% відео — виріж паузи або додай музику/звуки."})
    if pacing["first30_cuts"] < 2 and not is_short:
        out.append({"level": "warn", "text": "Перші 30 секунд майже без склейок — хук краще робити динамічним (кілька кадрів-«тизерів»)."})
    if transcript is None and info["has_audio"]:
        out.append({"level": "info", "text": "Мовлення не розпізнано (немає голосу або faster-whisper не встановлено)."})
    elif transcript and transcript.get("wpm", 0) < 50 and not is_short:
        out.append({"level": "info", "text": f"Мало коментарів голосом ({transcript['wpm']} слів/хв). Реакції автора помітно підвищують утримання."})
    if bm.get("median_duration") and not is_short:
        md = bm["median_duration"]
        d = info["duration"]
        label = bm["category"]["label"] if bm.get("category") else _niche_name()
        if d < md * 0.5 or d > md * 2:
            out.append({"level": "info", "text": f"Тривалість {_fmt_dur(d)}; типова для топу «{label}» — {_fmt_dur(md)}."})
    if cands:
        out.append({"level": "info", "text": f"Найкращий кадр для превʼю — на {int(cands[0]['t'] // 60)}:{int(cands[0]['t'] % 60):02d} (оцінка {cands[0]['metrics']['score']}/100)."})
    return out


def _file_prompt(r: dict) -> str:
    f, p, a, t, bm = r["file"], r["pacing"], r["audio"], r["transcript"], r["benchmarks"]
    lines = [f"Проаналізуй МОЄ відео перед публікацією на YouTube (ніша {_niche_name()}) і дай чесний розбір.", "", "ДАНІ ВІДЕО:"]
    lines.append(f"- Назва (чернетка): {r['user_title'] or 'ще немає'}")
    if r.get("user_notes"):
        lines.append(f"- Про відео від автора: {r['user_notes'][:500]}")
    lines.append(f"- Тривалість {_fmt_dur(f['duration'])}, {'Shorts (вертикальне)' if f['is_short'] else 'довге відео'}, {f['width']}×{f['height']}, {f.get('fps')} fps")
    lines.append(f"- Ймовірна ніша: {r['niche']['label']}")
    lines.append(f"- Монтаж: {p['cuts']} склейок, {p['cuts_per_min']} склейок/хв, середній план {p['avg_shot']} с; у перші 30 с — {p['first30_cuts']} склейок; "
                 f"найдовший план {round(p['longest_shot']['length'])} с")
    if a:
        lines.append(f"- Звук: {a.get('lufs', '—')} LUFS (ціль YouTube −14), тиша {a.get('silence_pct', '—')}% часу, у перші 10 с тиші {a.get('silence_first10', 0)} с")
    if r.get("vision"):
        lines.append(f"- Що на кадрах (AI-зір): {r['vision'][:700]}")
    if t:
        lines.append(f"- Мова мовлення: {t['language_label']}, {t['wpm']} слів/хв")
        lines.append(f"\nПЕРШІ 40 СЕКУНД (дослівно): «{t['hook'][:900]}»")
        if t.get("excerpt"):
            lines.append(f"\nФРАГМЕНТИ ДАЛІ: «{t['excerpt'][:2200]}»")
    else:
        lines.append("- Мовлення не розпізнано (можливо, відео без голосу).")
    lines += ["", _niche_block(bm), "",
              "Напиши звіт у Markdown з розділами:",
              "### Про що відео (2–3 речення)",
              "### Хук: оцінка X/10 і як посилити перші 30 секунд",
              "### Темп і монтаж",
              "### Звук і голос",
              "### 5 конкретних покращень перед публікацією",
              "### Ідеї для превʼю (2–3 варіанти)",
              "Коротко і по суті. Відповідь — українською."]
    return "\n".join(lines)


SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "titles": {"type": "array", "items": {"type": "string"}},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["titles", "description", "tags"],
}


def _seo(r: dict) -> dict | None:
    t = r.get("transcript") or {}
    # Мова назв — як у чернетці назви автора (він пише для своєї аудиторії); інакше — мова мовлення у відео
    ut = (r.get("user_title") or "").strip()
    lang = detect_language(ut) if len(ut) >= 8 else (t.get("language") or "uk")
    lang_label = LANG_LABELS.get(lang, "українська")
    if lang not in ("uk", "ru", "en", "es", "pt", "de", "fr", "pl", "tr"):
        lang, lang_label = "uk", "Українська"
    bm = r.get("benchmarks") or {}
    tops = " | ".join(x["title"] for x in (bm.get("top_titles") or [])[:8])
    prompt = (
        f"Підготуй SEO для мого відео (ніша {_niche_name()}).\n"
        f"Чернетка назви: {r.get('user_title') or 'немає'}\nПро відео: {r.get('user_notes') or ''}\n"
        f"Ніша: {r['niche']['label']}\nЩо на кадрах: {(r.get('vision') or '')[:500]}\n"
        f"Початок відео: {(t.get('hook') or '')[:600]}\nФрагменти: {(t.get('excerpt') or '')[:900]}\n"
        f"Топові назви в ніші для натхнення: {tops}\n\n"
        f"Поверни JSON: titles — 6 клікабельних назв мовою «{lang_label}». Кожна назва — повне речення на 40–70 символів "
        f"з конкретною обіцянкою або інтригою за перевіреними шаблонами («Я … 100 ДНІВ …», «{_niche_name()}, але …», "
        f"«Я … щоб …», «Що буде, якщо …»), про зміст САМЕ цього відео; 1–2 слова КАПСОМ, назва теми ({_niche_name()}), якщо доречна; "
        "не пиши набір ключових слів і не копіюй топові назви дослівно; "
        f"description — опис для YouTube мовою «{lang_label}» (3–5 речень, заклик підписатися, 3 хештеги в кінці); "
        "tags — 15 тегів (мова відео + англійські)."
    )
    data = llm.chat_json(prompt, SEO_SCHEMA)
    if not data:
        return None
    titles = [str(x).strip() for x in (data.get("titles") or []) if str(x).strip()]
    same_lang = [x for x in titles if detect_language(x) == lang]
    if len(same_lang) >= 3:  # мала модель іноді підмішує англійські назви з топу
        titles = same_lang
    return {
        "titles": titles[:8],
        "description": str(data.get("description") or "").strip(),
        "tags": [str(x).strip().lstrip("#") for x in (data.get("tags") or []) if str(x).strip()][:20],
    }


# ---------------------------------------------------------------- AI-звіти для трендів та ідей

def trends_report(job: Job) -> dict:
    if not llm.ensure_running(8) or not llm.active_model():
        raise llm.AIError("Ollama не запущена.")
    job.update(10, "AI аналізує тренди…")
    prompt = (
        f"На основі актуальних даних з бази (вони в системному контексті) склади тижневий звіт трендів YouTube у ніші {_niche_name()}.\n"
        "### Головне за тиждень (3–4 пункти з цифрами)\n### Гарячі ніші і чому\n### Слова і формати, що ростуть\n"
        "### Найкращий час і тривалість\n### 5 ідей відео на цей тиждень (з готовими назвами для україномовного каналу)\n"
        "Коротко, конкретно, українською. Бери цифри, назви відео й слова ЛИШЕ з наданих даних — нічого не вигадуй; "
        "якщо потрібної цифри в даних немає, пиши без неї. Дата звіту — з рядка «Дата:» у даних."
    )
    text = llm.chat(prompt, on_token=job.add_partial, options={"temperature": 0.3}).strip()
    job.update(100, "Готово")
    return {"markdown": text}


def ideas(job: Job, topic: str, fmt: str = "long") -> dict:
    if not llm.ensure_running(8) or not llm.active_model():
        raise llm.AIError("Ollama не запущена.")
    job.update(10, "AI придумує ідеї…")
    cats, primary = classify(topic)
    bm = stats.benchmarks(primary if primary != "other" else None, fmt == "short")
    ctx = stats.search_context(topic, 12)
    prompt = (
        f"Мені потрібні ідеї для {'Shorts' if fmt == 'short' else 'довгого'} відео в ніші {_niche_name()} на тему: «{topic}».\n\n"
        f"{_niche_block(bm)}\n{ctx}\n\n"
        "Дай 7 ідей. Для кожної: **назва** (клікабельна, до 70 символів), 1 речення — суть, що має бути на превʼю, і чим зачепити в перші 15 секунд.\n"
        f"Кожна ідея має прямо втілювати тему «{topic}» з усіма її умовами (не підміняй її загальною темою). "
        "Орієнтуйся на те, що реально набирає перегляди в базі. Українською."
    )
    text = llm.chat(prompt, on_token=job.add_partial).strip()
    job.update(100, "Готово")
    return {"markdown": text, "topic": topic}
