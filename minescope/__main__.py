"""Запуск: python -m minescope  [--no-browser] [--port 8777]"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

from . import __version__  # noqa: E402
from .config import DATA_DIR, HOST, PORT  # noqa: E402


def _setup_logging():
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(DATA_DIR / "minescope.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    ch = logging.StreamHandler()
    ch.setLevel(logging.WARNING)
    ch.setFormatter(fmt)
    root.addHandler(ch)
    for noisy in ("httpx", "httpcore", "uvicorn.access", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _is_minescope(port: int) -> bool:
    import httpx
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/api/status", timeout=1.5)
        return r.status_code == 200 and "version" in r.json() and "db" in r.json()
    except Exception:  # noqa: BLE001
        return False


def _free_port(host: str, start: int) -> int:
    for p in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    return start


def open_ui(url: str):
    """Відкриває інтерфейс як окреме вікно-програму (Edge/Chrome/Chromium у режимі --app), інакше — у браузері."""
    cands = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    if os.name != "nt":
        mac = [f"/Applications/{n}.app/Contents/MacOS/{n}" for n in ("Google Chrome", "Microsoft Edge", "Chromium", "Brave Browser")]
        cands = mac + [shutil.which(n) or "" for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                                                       "microsoft-edge", "brave-browser")]
    for c in cands:
        if c and os.path.exists(c):
            try:
                subprocess.Popen([c, f"--app={url}", "--window-size=1440,920"])
                return
            except OSError:
                continue
    webbrowser.open(url)


def main():
    ap = argparse.ArgumentParser(prog="minescope")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    _setup_logging()

    if _is_minescope(args.port):
        print(f"MineScope вже запущено — відкриваю http://127.0.0.1:{args.port}")
        if not args.no_browser:
            open_ui(f"http://127.0.0.1:{args.port}")
        return

    port = _free_port(HOST, args.port)
    url = f"http://127.0.0.1:{port}"
    print("=" * 60)
    print(f"  MineScope {__version__} — аналітика YouTube-ніш")
    print(f"  Адреса: {url}")
    print("  Не закривай це вікно, поки користуєшся програмою.")
    print("=" * 60)

    if not args.no_browser:
        def _open():
            for _ in range(60):
                if _is_minescope(port):
                    open_ui(url)
                    return
                time.sleep(0.5)
        threading.Thread(target=_open, daemon=True).start()

    import uvicorn
    from .server import app
    uvicorn.run(app, host=HOST, port=port, log_level="warning")


if __name__ == "__main__":
    main()
