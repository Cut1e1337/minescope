#!/usr/bin/env sh
# MineScope — запуск на Linux і macOS. Перший запуск створює .venv і ставить залежності.
set -e
cd "$(dirname "$0")"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8

if [ ! -x .venv/bin/python ]; then
  echo ""
  echo " Перший запуск: створюю середовище Python і встановлюю залежності (2-5 хв, потрібен інтернет)."
  PY=""
  for c in python3.12 python3.13 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      PY="$c"; break
    fi
  done
  if [ -z "$PY" ]; then
    echo " [!] Потрібен Python 3.10 або новіший (рекомендовано 3.12)."
    echo "     macOS: brew install python@3.12    Ubuntu/Debian: sudo apt install python3 python3-venv"
    exit 1
  fi
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt
fi

command -v ffmpeg >/dev/null 2>&1 || echo " [i] ffmpeg не знайдено - аналіз відеофайлів буде неповним (brew/apt install ffmpeg)."
command -v ollama >/dev/null 2>&1 || echo " [i] Ollama не знайдено - AI-функції вимкнені, решта працює: https://ollama.com/download"

exec .venv/bin/python -m minescope "$@"
