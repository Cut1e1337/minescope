"""Шляхи, налаштування за замовчуванням і робота з налаштуваннями."""
from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PKG_DIR = Path(__file__).resolve().parent
WEB_DIR = PKG_DIR / "web"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "minescope.db"
UPLOAD_DIR = DATA_DIR / "uploads"
MEDIA_DIR = DATA_DIR / "media"
MODELS_DIR = DATA_DIR / "models"

for _d in (DATA_DIR, UPLOAD_DIR, MEDIA_DIR, MODELS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

HOST = os.environ.get("MINESCOPE_HOST", "127.0.0.1")
PORT = int(os.environ.get("MINESCOPE_PORT", "8777"))

# Пошукові запити: (запит, мітка). Пошук завжди сортується за переглядами.
QUERIES_CORE = [
    "minecraft",
    "майнкрафт",
    "minecraft animation",
    "minecraft song",
]
QUERIES_NICHES = [
    "minecraft survival",
    "minecraft 100 days",
    "minecraft hardcore",
    "minecraft mods",
    "minecraft pvp",
    "minecraft bedwars",
    "minecraft build",
    "minecraft redstone",
    "minecraft horror",
    "minecraft challenge",
    "minecraft manhunt",
    "minecraft speedrun",
    "minecraft smp",
    "minecraft update",
    "minecraft tutorial",
    "minecraft parody",
    "minecraft troll",
    "майнкрафт выживание",
    "майнкрафт виживання",
    "майнкрафт моды",
    "майнкрафт українською",
    "майнкрафт хоррор",
    "майнкрафт анимация",
    "майнкрафт песня",
]
SHORTS_HASHTAGS = ["minecraft", "майнкрафт", "minecraftshorts", "minecraftmemes", "minecraftanimation", "mcpe", "minecraftfunny"]
# пошук Shorts: свіжі (тиждень і місяць), за переглядами — основа для топу треків у Shorts
SHORTS_QUERIES = [
    "minecraft", "майнкрафт", "minecraft shorts", "minecraft meme", "minecraft funny", "minecraft vs", "minecraft experiment",
    "minecraft animation", "minecraft logic", "minecraft build hack", "minecraft edit", "minecraft trend", "minecraft parkour",
    "майнкрафт мем", "майнкрафт приколы", "майнкрафт шортс", "minecraft maizen", "minecraft monster school",
]

DEFAULT_SETTINGS: dict = {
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
    allowed = set(DEFAULT_SETTINGS) | {"last_ytdlp_update", "trained_at", "trained_from"}
    with db.conn() as c:
        for k, v in values.items():
            if k not in allowed:
                continue
            c.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, json.dumps(v, ensure_ascii=False)),
            )
    return get_settings()
