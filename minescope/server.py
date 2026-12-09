"""HTTP-сервер (Starlette): API + статичний веб-інтерфейс.

FastAPI не використовується свідомо: Windows Smart App Control блокує скомпільований pydantic_core.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import __version__, analyze, collector, db, jobs, llm, media, niches, stats, transcribe, youtube
from .classify import LANG_LABELS, categories_meta
from .config import DEFAULT_SETTINGS, MEDIA_DIR, UPLOAD_DIR, WEB_DIR, get_settings, save_settings

log = logging.getLogger("minescope.server")

# Реєстр Windows інколи віддає .js як text/plain — тоді браузер не запустить модулі
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


ROUTES: list = []


def api(path: str, methods=("GET",)):
    """Декоратор: синхронна функція fn(req, body) → dict/list/Response, виконується в пулі потоків."""
    def deco(fn):
        async def endpoint(request: Request):
            try:
                body = {}
                if request.method in ("POST", "PUT", "DELETE"):
                    raw = await request.body()
                    if raw:
                        try:
                            body = json.loads(raw)
                        except json.JSONDecodeError:
                            raise ApiError(400, "Некоректний JSON")
                result = await run_in_threadpool(fn, request, body)
                if isinstance(result, Response):
                    return result
                return JSONResponse(result)
            except ApiError as e:
                return JSONResponse({"detail": e.detail}, status_code=e.status)
            except Exception as e:  # noqa: BLE001
                log.exception("API %s failed", path)
                return JSONResponse({"detail": f"Внутрішня помилка: {e}"}, status_code=500)
        ROUTES.append(Route(path, endpoint, methods=list(methods)))
        return fn
    return deco


def q(req: Request, key: str, default: str = "") -> str:
    return (req.query_params.get(key) or default).strip()


def q_int(req: Request, key: str, default: int, lo: int = 0, hi: int = 500) -> int:
    try:
        return max(lo, min(hi, int(req.query_params.get(key, default))))
    except (TypeError, ValueError):
        return default


def check_period(p: str) -> str:
    if p not in youtube.PERIODS:
        raise ApiError(400, "Невідомий період")
    return p


# ---------------------------------------------------------------- службове

def _start_collect(depth: str | None = None) -> jobs.Job:
    def fn(job):
        try:
            return collector.run_collect(job, depth)
        finally:
            stats.clear_cache()
    return jobs.start("collect", fn, "Оновлення даних", exclusive=True)


def _start_niche_switch() -> jobs.Job:
    """Перерахунок бази під нову нішу; якщо в базі майже немає її відео — одразу збір."""
    def fn(job):
        job.update(10, f"Перераховую базу під нішу «{niches.active()['name']}»…")
        res = db.apply_niche()
        stats.clear_cache()
        job.update(100, "Готово", f"У ніші: {res['kept']} відео, поза нішею: {res['dropped']}")
        if res["kept"] < 1500 and not jobs.running("collect"):
            _start_collect("normal")
        return res
    return jobs.start("niche", fn, "Зміна ніші", exclusive=True)


def _scheduler():
    time.sleep(4)
    if not collector.last_run():
        _start_collect("normal")  # перший запуск — одразу збираємо дані
    last_update_check = 0.0
    while True:
        try:
            s = get_settings()
            hours = float(s.get("auto_update_hours") or 0)
            if hours > 0 and not jobs.running("collect"):
                ls = collector.last_success()
                lr = collector.last_run()
                ref = (ls or lr or {}).get("finished_at") or (lr or {}).get("started_at") or 0
                if time.time() - ref > hours * 3600:
                    _start_collect(None)
            # yt-dlp оновлюємо раз на 3 дні (YouTube часто щось змінює)
            if time.time() - last_update_check > 3600:
                last_update_check = time.time()
                if time.time() - float(s.get("last_ytdlp_update") or 0) > 3 * 86400:
                    jobs.start("ytdlp", _update_ytdlp, "Оновлення yt-dlp", exclusive=True)
        except Exception as e:  # noqa: BLE001
            log.warning("scheduler: %s", e)
        time.sleep(60)


def _update_ytdlp(job: jobs.Job | None = None) -> dict:
    if job:
        job.update(10, "Оновлюю yt-dlp…")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "--quiet", "yt-dlp[default]"],
                       capture_output=True, text=True, timeout=600, creationflags=media.NO_WINDOW)
    save_settings({"last_ytdlp_update": int(time.time())})
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "pip error")[-400:])
    out = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=60,
                         creationflags=media.NO_WINDOW)
    ver = (out.stdout or "").strip()
    if job:
        job.update(100, f"yt-dlp {ver}. Перезапусти програму, щоб застосувати.", f"yt-dlp оновлено до {ver}")
    return {"version": ver}


def _ytdlp_version() -> str | None:
    try:
        import yt_dlp.version
        return yt_dlp.version.__version__
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- статус

@api("/api/status")
def api_status(req, body):
    cj = jobs.latest("collect")
    s = get_settings()
    return {
        "version": __version__,
        "db": {
            "videos": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 1", (), 0),
            "channels": db.scalar("SELECT COUNT(DISTINCT channel_id) FROM videos WHERE is_mc = 1", (), 0),
            "filtered_out": db.scalar("SELECT COUNT(*) FROM videos WHERE is_mc = 0", (), 0),
            "last_run": collector.last_run(),
            "last_success": collector.last_success(),
        },
        "collect_job": cj.to_dict(with_result=False) if cj else None,
        "ai": llm.status(),
        "ffmpeg": bool(media.ffmpeg_path()),
        "whisper": transcribe.available(),
        "ytdlp": _ytdlp_version(),
        "api_key": bool((s.get("youtube_api_key") or "").strip()),
        "auto_update_hours": s.get("auto_update_hours"),
        "niche": _niche_brief(),
        "niche_job": (lambda j: j.to_dict(with_result=False) if j else None)(jobs.latest("niche")),
    }


def _niche_brief() -> dict:
    p = niches.active()
    return {"key": niches.active_key(), "name": p["name"], "icon": p.get("icon", ""), "group": p.get("group", "")}


@api("/api/meta")
def api_meta(req, body):
    return {
        "niche": _niche_brief(),
        "niches": niches.profiles_meta(),
        "categories": categories_meta(),
        "periods": [{"key": k, "label": v["label"]} for k, v in youtube.PERIODS.items()],
        "languages": [{"key": k, "label": LANG_LABELS[k]} for k in ("uk", "ru", "en", "es", "pt")] + [{"key": "other", "label": "Інші"}],
    }


# ---------------------------------------------------------------- збір даних і задачі

@api("/api/collect", ("POST",))
def api_collect(req, body):
    depth = body.get("depth")
    if depth not in (None, "quick", "normal", "deep"):
        raise ApiError(400, "Невідома глибина")
    return _start_collect(depth).to_dict(with_result=False)


@api("/api/jobs/{job_id}")
def api_job(req, body):
    j = jobs.get(req.path_params["job_id"])
    if not j:
        raise ApiError(404, "Задачу не знайдено (можливо, програму перезапускали)")
    return j.to_dict()


@api("/api/jobs/{job_id}/cancel", ("POST",))
def api_job_cancel(req, body):
    j = jobs.get(req.path_params["job_id"])
    if not j:
        raise ApiError(404, "Задачу не знайдено")
    j.cancel()
    return {"ok": True}


@api("/api/runs")
def api_runs(req, body):
    return db.rows("SELECT * FROM runs ORDER BY id DESC LIMIT 30")


# ---------------------------------------------------------------- аналітика

@api("/api/overview")
def api_overview(req, body):
    return stats.overview()


@api("/api/top/videos")
def api_top_videos(req, body):
    return stats.top_videos(check_period(q(req, "period", "week")), q(req, "metric", "views"), q(req, "cat", "all"),
                            q(req, "fmt", "all"), q(req, "lang", "all"), q(req, "q"), q_int(req, "limit", 50, 1, 200),
                            q_int(req, "offset", 0, 0, 100000))


@api("/api/top/channels")
def api_top_channels(req, body):
    return stats.top_channels(check_period(q(req, "period", "week")), q(req, "metric", "views"), q(req, "cat", "all"),
                              q(req, "fmt", "all"), q(req, "lang", "all"), q(req, "q"), q_int(req, "limit", 50, 1, 200))


@api("/api/trends")
def api_trends(req, body):
    return stats.trends(check_period(q(req, "period", "week")), q(req, "cat", "all"), q(req, "fmt", "all"), q(req, "lang", "all"))


@api("/api/music/shorts-tracks")
def api_shorts_tracks(req, body):
    return stats.shorts_tracks(check_period(q(req, "period", "week")), q(req, "lang", "all"))


@api("/api/music")
def api_music(req, body):
    return stats.music(check_period(q(req, "period", "month")), q(req, "lang", "all"), q(req, "fmt", "all"))


@api("/api/videos/{video_id}")
def api_video(req, body):
    v = stats.video_detail(req.path_params["video_id"])
    if not v:
        raise ApiError(404, "Відео немає в базі")
    return v


@api("/api/channels/{channel_id}")
def api_channel(req, body):
    c = stats.channel_detail(req.path_params["channel_id"])
    if not c:
        raise ApiError(404, "Каналу немає в базі")
    return c


# ---------------------------------------------------------------- аналіз

@api("/api/analyze/link", ("POST",))
def api_analyze_link(req, body):
    url = (body.get("url") or "").strip()
    parsed = youtube.parse_link(url)
    if not parsed:
        raise ApiError(400, "Не схоже на посилання YouTube. Встав посилання на відео, Shorts або канал.")
    aid = uuid.uuid4().hex[:12]
    title = "Аналіз каналу" if parsed[0] == "channel" else "Аналіз відео"
    j = jobs.start("analyze", lambda job: analyze.analyze_link(job, aid, url), title)
    return {**j.to_dict(with_result=False), "analysis_id": aid}


ALLOWED_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".wmv", ".ts", ".mpg", ".mpeg", ".3gp"}


async def api_analyze_file(request: Request):
    try:
        form = await request.form(max_files=1, max_fields=10, max_part_size=1024 * 1024)
        up = form.get("file")
        if up is None or not hasattr(up, "filename"):
            return JSONResponse({"detail": "Файл не отримано"}, status_code=400)
        name = Path(up.filename or "video.mp4").name
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED_EXT:
            return JSONResponse({"detail": f"Формат {ext or '?'} не підтримується. Підійдуть: mp4, mov, mkv, webm, avi…"}, status_code=400)
        aid = uuid.uuid4().hex[:12]
        dest = UPLOAD_DIR / f"{aid}{ext}"
        with dest.open("wb") as f:
            while True:
                chunk = await up.read(8 * 1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
        await up.close()
        title = str(form.get("title") or "").strip()[:200]
        notes = str(form.get("notes") or "").strip()[:2000]
        j = jobs.start("analyze", lambda job: analyze.analyze_file(job, aid, dest, name, title, notes), "Аналіз файлу")
        return JSONResponse({**j.to_dict(with_result=False), "analysis_id": aid})
    except Exception as e:  # noqa: BLE001
        log.exception("upload failed")
        return JSONResponse({"detail": f"Не вдалося завантажити файл: {e}"}, status_code=500)


ROUTES.append(Route("/api/analyze/file", api_analyze_file, methods=["POST"]))


@api("/api/analyses")
def api_analyses(req, body):
    return db.rows("SELECT id, kind, title, input, thumb, created_at, status FROM analyses ORDER BY created_at DESC LIMIT 100")


@api("/api/analyses/{aid}", ("GET", "DELETE"))
def api_analysis(req, body):
    aid = req.path_params["aid"]
    if not re.match(r"^[0-9a-f]{12}$", aid):
        raise ApiError(400, "Некоректний id")
    if req.method == "DELETE":
        with db.conn() as c:
            c.execute("DELETE FROM analyses WHERE id = ?", (aid,))
        shutil.rmtree(MEDIA_DIR / aid, ignore_errors=True)
        return {"ok": True}
    r = db.one("SELECT * FROM analyses WHERE id = ?", (aid,))
    if not r:
        raise ApiError(404, "Аналіз не знайдено")
    r["result"] = db.jload(r["result"], {})
    return r


# ---------------------------------------------------------------- AI

@api("/api/ai/chat", ("POST",))
def api_ai_chat(req, body):
    msgs = body.get("messages") or []
    if not msgs or msgs[-1].get("role") != "user":
        raise ApiError(400, "Немає питання")
    question = str(msgs[-1].get("content") or "")[:4000]
    history = [m for m in msgs[:-1] if m.get("role") in ("user", "assistant")][-10:]
    ctx = "\n\n".join(c for c in (stats.channel_context(question), stats.search_context(question)) if c)
    user = f"{question}\n\n[Довідка з бази для відповіді]\n{ctx}" if ctx else question
    return StreamingResponse(llm.chat_stream(user, history), media_type="text/plain; charset=utf-8",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@api("/api/ai/trends-report", ("POST",))
def api_ai_trends(req, body):
    return jobs.start("ai", analyze.trends_report, "AI-огляд трендів").to_dict(with_result=False)


@api("/api/ai/ideas", ("POST",))
def api_ai_ideas(req, body):
    topic = (body.get("topic") or "").strip()
    if not topic:
        raise ApiError(400, "Вкажи тему")
    fmt = body.get("fmt") or "long"
    return jobs.start("ai", lambda job: analyze.ideas(job, topic[:300], fmt), "AI-ідеї").to_dict(with_result=False)


@api("/api/ai/train", ("POST",))
def api_ai_train(req, body):
    return jobs.start("train", llm.train_model, "Навчання моделі", exclusive=True).to_dict(with_result=False)


@api("/api/ai/pull", ("POST",))
def api_ai_pull(req, body):
    name = (body.get("model") or "").strip()
    if not re.match(r"^[\w.\-/:]+$", name):
        raise ApiError(400, "Некоректна назва моделі")
    return jobs.start("pull", lambda job: llm.pull_model(job, name), f"Завантаження {name}", exclusive=True).to_dict(with_result=False)


@api("/api/ai/start", ("POST",))
def api_ai_start(req, body):
    return {"up": llm.ensure_running(90)}  # холодний старт Ollama після перезавантаження ПК буває 25+ с


# ---------------------------------------------------------------- налаштування

@api("/api/settings", ("GET", "POST"))
def api_settings(req, body):
    if req.method == "POST":
        clean = {k: v for k, v in body.items() if k in DEFAULT_SETTINGS}
        if "extra_queries" in clean and isinstance(clean["extra_queries"], str):
            clean["extra_queries"] = [x.strip() for x in clean["extra_queries"].splitlines() if x.strip()]
        if "niche" in clean and clean["niche"] not in {p["key"] for p in niches.profiles_meta()}:
            raise ApiError(400, "Невідома ніша")
        if "custom_niche" in clean and not isinstance(clean["custom_niche"], dict):
            raise ApiError(400, "Некоректна власна ніша")
        save_settings(clean)
        stats.clear_cache()
        if ("niche" in clean or "custom_niche" in clean) and db.niche_outdated():
            _start_niche_switch()
    s = get_settings()
    key = (s.get("youtube_api_key") or "").strip()
    s["youtube_api_key_set"] = bool(key)
    # сам ключ назовні не віддаємо: інтерфейсу досить знати, що він є
    s["youtube_api_key"] = ""
    s["youtube_api_key_hint"] = f"{key[:4]}…{key[-4:]}" if len(key) > 12 else ""
    return s


@api("/api/settings/check-key", ("POST",))
def api_check_key(req, body):
    key = (body.get("key") or "").strip() or (get_settings().get("youtube_api_key") or "").strip()
    if not key:
        return {"ok": False, "message": "Ключ не задано: встав його в поле."}
    ok, msg = youtube.api_check(key)
    return {"ok": ok, "message": msg}


@api("/api/system/update-ytdlp", ("POST",))
def api_update_ytdlp(req, body):
    return jobs.start("ytdlp", _update_ytdlp, "Оновлення yt-dlp", exclusive=True).to_dict(with_result=False)


@api("/api/system/reset-data", ("POST",))
def api_reset(req, body):
    if body.get("confirm") != "RESET":
        raise ApiError(400, "Потрібне підтвердження")
    with db.conn() as c:
        for t in ("videos", "channels", "video_snapshots", "channel_snapshots", "runs"):
            c.execute(f"DELETE FROM {t}")
    stats.clear_cache()
    return {"ok": True}


# ---------------------------------------------------------------- файли

async def media_file(request: Request):
    aid, name = request.path_params["aid"], request.path_params["name"]
    if not re.match(r"^[0-9a-f]{12}$", aid) or not re.match(r"^[\w.\-]+\.(jpg|png)$", name):
        return Response(status_code=404)
    p = MEDIA_DIR / aid / name
    if not p.exists():
        return Response(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "max-age=86400"})


ROUTES.append(Route("/media/{aid}/{name}", media_file))


class NoCacheStatic(StaticFiles):
    """Інтерфейс завжди свіжий після оновлення програми."""
    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


@asynccontextmanager
async def lifespan(_app):
    db.init()
    threading.Thread(target=_scheduler, name="scheduler", daemon=True).start()
    yield


app = Starlette(routes=ROUTES + [Mount("/", app=NoCacheStatic(directory=WEB_DIR, html=True), name="web")], lifespan=lifespan)
