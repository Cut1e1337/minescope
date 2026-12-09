# Contributing to MineScope

Thanks for your interest! Issues and pull requests are welcome — in Ukrainian or English.

## Getting started

1. Fork the repo and clone your fork.
2. Windows: run `start.bat`. Linux/macOS: run `./start.sh`. Both create `.venv` and install `requirements.txt`.
   Or: `pip install -e ".[dev]"`, then `minescope`.
3. Open http://127.0.0.1:8777.

Optional: [ffmpeg](https://ffmpeg.org/) for video-file analysis, [Ollama](https://ollama.com/) for AI features.

## Project layout

- `minescope/` — Python backend (Starlette + uvicorn, SQLite).
  - `niches.py` — niche profiles (Minecraft, Roblox, cooking…) and the user's custom niche.
  - `collector.py`, `youtube.py` — data collection via yt-dlp (optional YouTube Data API key).
  - `stats.py`, `analyze.py`, `classify.py` — analytics.
  - `llm.py` — local models through Ollama.
  - `transcribe.py`, `media.py` — speech recognition and frame/audio analysis.
- `minescope/web/` — single-page UI (vanilla JS, no build step).

## Adding a niche profile

A niche is a dict in `minescope/niches.py`. Copy an existing profile and register it in `PROFILES`:

| Field | Meaning |
|---|---|
| `key`, `name`, `icon` | id, display name (Ukrainian), emoji |
| `match` | regex: an explicit sign of the topic in title, tags, description or channel name |
| `vocab` | list of regexes: two or more hits mean "probably this topic" |
| `exclude` | regex: clearly another topic (other games, kids' songs…) |
| `queries_core`, `queries_niches` | YouTube searches; core ones also run for the last 24 hours |
| `shorts_hashtags`, `shorts_queries` | where to find Shorts |
| `categories` | base category set: `gaming`, `generic` or `minecraft` (see `classify.CATEGORY_SETS`) |
| `extra_categories` | niche-specific categories, shown first in filters |
| `stopwords` | topic words ignored in keyword stats |
| `expert` | one line for the AI: which formats exist in the niche |

Add the profile to the parametrized test in `tests/test_niches.py`. You can try your idea without code first: **Settings → Niche → Custom niche**.

## Checks

```
python -m pytest -q
python -m ruff check minescope tests
```

Tests use a temporary database (`MINESCOPE_DATA`), never your `data/` folder. CI runs both on Windows and Linux.

## Ground rules

- **No pydantic / FastAPI** or other dependencies built on `pydantic-core`: Windows Smart App Control blocks its binary on many machines.
- Keep it free and local: no paid APIs or required accounts.
- Never commit `data/` (database, logs, models, API key).
- Keep PRs focused; describe what you changed and how you tested it.
- Restart the server after Python changes; hard-reload the page after JS changes.

## Reporting bugs

Open an issue with: what you did, what you expected, what happened, and the relevant lines from `data/minescope.log`.

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
