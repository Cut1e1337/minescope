# Contributing to MineScope

Thanks for your interest! Issues and pull requests are welcome — in Ukrainian or English.

## Getting started

1. Fork the repo and clone your fork.
2. Windows: run `start.bat` (creates `.venv` and installs `requirements.txt`).
   Other OS: `python -m venv .venv`, activate it, `pip install -r requirements.txt`, then `python -m minescope`.
3. Open http://127.0.0.1:8777.

Optional: [ffmpeg](https://ffmpeg.org/) for video-file analysis, [Ollama](https://ollama.com/) for AI features.

## Project layout

- `minescope/` — Python backend (Starlette + uvicorn, SQLite).
  - `collector.py`, `youtube.py` — data collection via yt-dlp (optional YouTube Data API key).
  - `stats.py`, `analyze.py`, `classify.py` — analytics.
  - `llm.py` — local models through Ollama.
  - `transcribe.py`, `media.py` — speech recognition and frame/audio analysis.
- `minescope/web/` — single-page UI (vanilla JS, no build step).

## Ground rules

- **No pydantic / FastAPI** or other dependencies built on `pydantic-core`: Windows Smart App Control blocks its binary on many machines.
- Keep it free and local: no paid APIs or required accounts.
- Never commit `data/` (database, logs, models, API key).
- Keep PRs focused; describe what you changed and how you tested it.
- Restart the server after Python changes; hard-reload the page after JS changes.

## Reporting bugs

Open an issue with: what you did, what you expected, what happened, and the relevant lines from `data/minescope.log`.

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
