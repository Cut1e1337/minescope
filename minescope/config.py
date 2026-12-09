"""Шляхи, налаштування за замовчуванням і робота з налаштуваннями."""
from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PKG_DIR = Path(__file__).resolve().parent
WEB_DIR = PKG_DIR / "web"


def _default_data_dir() -> Path:
    """Тека даних: поруч із кодом, якщо запуск з теки проєкту (start.bat), інакше — тека користувача.

    Після `pip install` код лежить у site-packages, і писати базу туди не можна.
    """
    if (BASE_DIR / "requirements.txt").exists() or (BASE_DIR / "data").exists():
        return BASE_DIR / "data"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "MineScope"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "minescope"


# MINESCOPE_DATA — інша тека для бази й моделей (кілька незалежних баз, тести, портативний запуск)
DATA_DIR = Path(os.environ.get("MINESCOPE_DATA") or _default_data_dir()).expanduser().resolve()
DB_PATH = DATA_DIR / "minescope.db"
UPLOAD_DIR = DATA_DIR / "uploads"
MEDIA_DIR = DATA_DIR / "media"
MODELS_DIR = DATA_DIR / "models"

for _d in (DATA_DIR, UPLOAD_DIR, MEDIA_DIR, MODELS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

HOST = os.environ.get("MINESCOPE_HOST", "127.0.0.1")
PORT = int(os.environ.get("MINESCOPE_PORT", "8777"))

# Запити профілю Minecraft — залишені для сумісності; збір бере їх з активного профілю (niches.py)
from .niches import DEFAULT_NICHE, MINECRAFT as _MC  # noqa: E402

QUERIES_CORE = _MC["queries_core"]
QUERIES_NICHES = _MC["queries_niches"]
SHORTS_HASHTAGS = _MC["shorts_hashtags"]
SHORTS_QUERIES = _MC["shorts_queries"]

DEFAULT_SETTINGS: dict = {
    "niche": DEFAULT_NICHE,      # активний профіль ніші (niches.PROFILES або "custom")
    # власна ніша: {"name", "keywords", "queries", "hashtags", "exclude", "description", "categories"}
    "custom_niche": {},
    "youtube_api_key": "",
    "ollama_url": "http://127.0.0.1:11434",
    "base_model": "",            # порожньо = вибрати автоматично
    "custom_model": "minescope",
    "use_custom_model": True,
    "auto_train": True,
    "collect_depth": "normal",   # quick | normal | deep
    "auto_update_hours": 6,      # 0 = вимкнено
    "enrich_limit": 400,
    "extra_queries": [],
    "whisper_model": "small",
    "transcribe_minutes": 20,
    "ai_temperature": 0.6,
    "ai_ctx": 16384,
    "channel_videos": 300,     # скільки відео/Shorts каналу брати в аналіз
    "channel_enrich": 40,      # для скількох свіжих — точні дані (лайки, дата)
}


def _db():
    from . import db  # локальний імпорт, щоб уникнути циклів
    return db


def get_settings() -> dict:
    db = _db()
    out = dict(DEFAULT_SETTINGS)
    with db.conn() as c:
        for row in c.execute("SELECT key, value FROM settings"):
            try:
                out[row["key"]] = json.loads(row["value"])
            except Exception:
                out[row["key"]] = row["value"]
    return out


def get_setting(key: str, default=None):
    return get_settings().get(key, default if default is not None else DEFAULT_SETTINGS.get(key))


def save_settings(values: dict) -> dict:
    db = _db()
    allowed = set(DEFAULT_SETTINGS) | {"last_ytdlp_update", "trained_at", "trained_from", "trained_niche"}
    with db.conn() as c:
        for k, v in values.items():
            if k not in allowed:
                continue
            c.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, json.dumps(v, ensure_ascii=False)),
            )
    if "niche" in values or "custom_niche" in values:
        from . import niches
        niches.invalidate()
    return get_settings()
