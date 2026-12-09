"""Робота з медіа: ffprobe/ffmpeg (кадри, склейки, гучність, тиша) і метрики зображень (превʼю)."""
from __future__ import annotations

import io
import json
import logging
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable

from PIL import Image, ImageStat

try:
    import numpy as np
except Exception:  # noqa: BLE001
    np = None

log = logging.getLogger("minescope.media")
NO_WINDOW = 0x08000000 if hasattr(subprocess, "STARTUPINFO") else 0


_exe_cache: dict[str, str | None] = {}


def _find_exe(name: str) -> str | None:
    """PATH, а якщо його ще не оновлено після встановлення (winget/scoop/choco) — типові теки встановлення."""
    if name in _exe_cache and _exe_cache[name]:
        return _exe_cache[name]
    found = shutil.which(name)
    if not found:
        import glob
        import os
        local = os.environ.get("LOCALAPPDATA", "")
        cands = [
            os.path.join(local, "Microsoft", "WinGet", "Links", f"{name}.exe"),
            *sorted(glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "bin", f"{name}.exe"),
                              recursive=True), reverse=True),
            os.path.join(os.path.expanduser("~"), "scoop", "shims", f"{name}.exe"),
            os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "chocolatey", "bin", f"{name}.exe"),
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "ffmpeg", "bin", f"{name}.exe"),
            rf"C:\ffmpeg\bin\{name}.exe",
        ]
        found = next((c for c in cands if c and os.path.isfile(c)), None)
    _exe_cache[name] = found
    return found


def ffmpeg_path() -> str | None:
    return _find_exe("ffmpeg")


def ffprobe_path() -> str | None:
    return _find_exe("ffprobe")


def probe(path: Path) -> dict:
    exe = ffprobe_path()
    if not exe:
        raise RuntimeError("Не знайдено ffprobe/ffmpeg. Встанови ffmpeg (https://www.gyan.dev/ffmpeg/builds/) і додай у PATH.")
    out = subprocess.run(
        [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW, timeout=60,
    )
    if out.returncode != 0:
        raise RuntimeError("Файл не схожий на відео або пошкоджений: " + (out.stderr or "")[:200])
    data = json.loads(out.stdout or "{}")
    fmt = data.get("format") or {}
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        raise RuntimeError("У файлі немає відеодоріжки.")

    def rate(x):
        try:
            n, d = (x or "0/1").split("/")
            return round(float(n) / float(d), 2) if float(d) else None
        except (ValueError, ZeroDivisionError):
            return None

    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = abs(int(sd["rotation"]))
    if rot in (90, 270):
        w, h = h, w
    duration = float(fmt.get("duration") or v.get("duration") or 0)
    return {
        "duration": round(duration, 2),
        "width": w,
        "height": h,
        "vertical": h > w,
        "fps": rate(v.get("avg_frame_rate")) or rate(v.get("r_frame_rate")),
        "vcodec": v.get("codec_name"),
        "bitrate_kbps": round(int(fmt.get("bit_rate") or 0) / 1000) if fmt.get("bit_rate") else None,
        "size_mb": round(int(fmt.get("size") or 0) / 1e6, 1),
        "acodec": a.get("codec_name") if a else None,
        "audio_channels": a.get("channels") if a else None,
        "sample_rate": int(a.get("sample_rate")) if a and a.get("sample_rate") else None,
        "has_audio": a is not None,
        "container": fmt.get("format_long_name") or fmt.get("format_name"),
    }


def extract_frame(path: Path, t: float, out: Path, width: int = 640) -> bool:
    exe = ffmpeg_path()
    r = subprocess.run(
        [exe, "-hide_banner", "-loglevel", "error", "-ss", f"{max(t, 0):.2f}", "-i", str(path), "-frames:v", "1",
         "-vf", f"scale={width}:-2", "-q:v", "3", "-y", str(out)],
        capture_output=True, creationflags=NO_WINDOW, timeout=60,
    )
    return r.returncode == 0 and out.exists() and out.stat().st_size > 0


def _run_with_progress(cmd: list[str], duration: float, on_progress: Callable[[float], None] | None) -> str:
    """Запускає ffmpeg з -progress pipe:1, повертає stderr."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    err_chunks: list[bytes] = []

    def read_err():
        for line in iter(proc.stderr.readline, b""):
            err_chunks.append(line)

    th = threading.Thread(target=read_err, daemon=True)
    th.start()
    try:
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    us = int(line.split("=", 1)[1])
                    if on_progress and duration > 0:
                        on_progress(min(1.0, us / 1e6 / duration))
                except ValueError:
                    pass
        proc.wait()
    except BaseException:
        proc.kill()
        raise
    th.join(timeout=5)
    return b"".join(err_chunks).decode("utf-8", "replace")


def scene_cuts(path: Path, duration: float, on_progress=None, threshold: float = 0.35) -> list[float]:
    exe = ffmpeg_path()
    cmd = [exe, "-hide_banner", "-nostats", "-skip_frame", "noref", "-i", str(path), "-an", "-sn", "-dn",
           "-vf", f"fps=8,scale=256:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-",
           "-progress", "pipe:1"]
    err = _run_with_progress(cmd, duration, on_progress)
    cuts = []
    for m in re.finditer(r"pts_time:([0-9.]+)", err):
        try:
            cuts.append(round(float(m.group(1)), 2))
        except ValueError:
            pass
    # склейки ближче ніж 0.4 с — це один перехід
    out: list[float] = []
    for t in sorted(cuts):
        if not out or t - out[-1] > 0.4:
            out.append(t)
    return out


def audio_stats(path: Path, duration: float, on_progress=None) -> dict:
    exe = ffmpeg_path()
    cmd = [exe, "-hide_banner", "-nostats", "-i", str(path), "-vn", "-sn", "-dn",
           "-af", "silencedetect=noise=-38dB:d=1.2,ebur128=peak=true:framelog=quiet", "-f", "null", "-",
           "-progress", "pipe:1"]
    err = _run_with_progress(cmd, duration, on_progress)
    res: dict = {}
    m = re.search(r"Integrated loudness:\s*I:\s*(-?[0-9.]+)\s*LUFS", err)
    if m:
        res["lufs"] = float(m.group(1))
    m = re.search(r"Loudness range:\s*LRA:\s*([0-9.]+)\s*LU", err)
    if m:
        res["lra"] = float(m.group(1))
    m = re.search(r"True peak:\s*Peak:\s*(-?[0-9.]+|-inf)\s*dBFS", err)
    if m and m.group(1) != "-inf":
        res["true_peak"] = float(m.group(1))
    silences = []
    start = None
    for line in err.splitlines():
        ms = re.search(r"silence_start:\s*(-?[0-9.]+)", line)
        if ms:
            start = max(0.0, float(ms.group(1)))
        me = re.search(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line)
        if me:
            end = float(me.group(1))
            silences.append((round(start if start is not None else end - float(me.group(2)), 2), round(end, 2)))
            start = None
    if start is not None and duration:
        silences.append((round(start, 2), round(duration, 2)))
    total = sum(b - a for a, b in silences)
    res["silences"] = silences[:200]
    res["silence_total"] = round(total, 1)
    res["silence_pct"] = round(100.0 * total / duration, 1) if duration else None
    res["silence_first10"] = round(sum(max(0.0, min(b, 10) - a) for a, b in silences if a < 10), 1)
    return res


def extract_wav(path: Path, out: Path, max_seconds: float | None = None) -> bool:
    exe = ffmpeg_path()
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000"]
    if max_seconds:
        cmd += ["-t", f"{max_seconds:.0f}"]
    cmd += ["-y", str(out)]
    r = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, timeout=1800)
    return r.returncode == 0 and out.exists()


# ---------------------------------------------------------------- метрики зображень

def image_metrics(img: Image.Image) -> dict:
    img = img.convert("RGB")
    if img.width > 480:
        img = img.resize((480, max(1, round(img.height * 480 / img.width))), Image.LANCZOS)
    gray = img.convert("L")
    st = ImageStat.Stat(gray)
    brightness = st.mean[0]
    contrast = st.stddev[0]
    hsv = img.convert("HSV")
    sat = ImageStat.Stat(hsv).mean[1]
    colorful = None
    sharp = None
    if np is not None:
        a = np.asarray(img, dtype=np.float32)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        rg = r - g
        yb = 0.5 * (r + g) - b
        colorful = float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))
        gr = np.asarray(gray, dtype=np.float32)
        lap = (gr[1:-1, :-2] + gr[1:-1, 2:] + gr[:-2, 1:-1] + gr[2:, 1:-1] - 4 * gr[1:-1, 1:-1])
        sharp = float(lap.var())
    # домінантні кольори
    small = img.resize((64, 36))
    q = small.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:15]
    counts = sorted(q.getcolors() or [], reverse=True)
    colors = []
    for cnt, idx in counts[:5]:
        rr, gg, bb = pal[idx * 3: idx * 3 + 3]
        colors.append({"hex": f"#{rr:02x}{gg:02x}{bb:02x}", "share": round(100.0 * cnt / (64 * 36), 1)})

    def band(x, lo, hi, soft):
        if x is None:
            return 0.5
        if lo <= x <= hi:
            return 1.0
        d = (lo - x) if x < lo else (x - hi)
        return max(0.0, 1.0 - d / soft)

    s_col = 0.5 if colorful is None else max(0.0, min(1.0, (colorful - 20) / 60))
    s_bri = band(brightness, 105, 175, 70)
    s_con = band(contrast, 45, 85, 35)
    s_sha = 0.5 if sharp is None else max(0.0, min(1.0, (sharp - 80) / 900))
    s_sat = band(sat, 95, 190, 80)
    score = round(100 * (0.35 * s_col + 0.2 * s_bri + 0.2 * s_con + 0.15 * s_sha + 0.1 * s_sat))
    return {
        "brightness": round(brightness, 1),
        "contrast": round(contrast, 1),
        "saturation": round(sat, 1),
        "colorfulness": round(colorful, 1) if colorful is not None else None,
        "sharpness": round(sharp, 1) if sharp is not None else None,
        "colors": colors,
        "score": score,
    }


def image_metrics_bytes(data: bytes) -> dict:
    return image_metrics(Image.open(io.BytesIO(data)))


def thumb_tips(m: dict) -> list[str]:
    tips = []
    if m.get("colorfulness") is not None and m["colorfulness"] < 40:
        tips.append("Кольори бліді — топові Minecraft-превʼю дуже яскраві й насичені. Підніми насиченість/контраст.")
    if m["brightness"] < 95:
        tips.append("Превʼю темне — на телефоні його важко розгледіти. Висвітли головний обʼєкт.")
    if m["brightness"] > 190:
        tips.append("Превʼю пересвічене — деталі губляться.")
    if m["contrast"] < 40:
        tips.append("Низький контраст — додай обведення/тінь до персонажа і тексту, затемни фон.")
    if m.get("sharpness") is not None and m["sharpness"] < 120:
        tips.append("Зображення розмите — використовуй кадр у високій якості або рендер.")
    if not tips:
        tips.append("Технічно превʼю в нормі: яскравість, контраст і кольори близькі до топових.")
    return tips
