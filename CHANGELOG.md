# Changelog

## 1.1.0 — 2026-12-09

MineScope is no longer Minecraft-only.

### Added
- Niche profiles: Minecraft, Roblox, Fortnite, GTA, all games, cooking, tech and fitness.
- Custom niche: any topic from keywords, search queries, Shorts hashtags and exclusion words.
- Niche picker in Settings; switching recomputes categories and relevance, keeps other niches' data.
- Niche-specific categories (e.g. Roblox obby, GTA RP) and general review / vlog categories.
- `start.sh` for Linux and macOS; app-window mode with Chrome, Edge or Chromium there.
- `pyproject.toml`: `pip install` gives a `minescope` command; data goes to the user's app-data folder.
- `MINESCOPE_DATA` environment variable for a custom data directory.
- pytest suite, ruff config and GitHub Actions CI on Windows and Linux.
- Issue templates (bug, niche request) and a pull request template.

### Changed
- Collection, relevance filter, AI persona, analysis prompts, tips and interface texts use the active niche.
- The AI model is retrained when the niche changes.

### Fixed
- Cancelling a collection now stops queued YouTube requests immediately instead of waiting for all of them.

## 1.0.0 — 2026-12-09

First public release: local Minecraft YouTube analytics (top videos, channels, trends, Shorts tracks,
video/channel/file analysis, local AI via Ollama, Whisper transcription).
