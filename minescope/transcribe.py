"""Розпізнавання мови з відео (faster-whisper, локально і безкоштовно)."""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable

from .config import MODELS_DIR

log = logging.getLogger("minescope.transcribe")
_models: dict = {}
_lock = threading.Lock()


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _load(size: str):
    from faster_whisper import WhisperModel

    with _lock:
        if size in _models:
            return _models[size]
        model = None
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                model = WhisperModel(size, device="cuda", compute_type="float16", download_root=str(MODELS_DIR))
                # перевірка, що CUDA-бібліотеки справді є
                import numpy as np
                list(model.transcribe(np.zeros(16000, dtype=np.float32), beam_size=1)[0])
        except Exception as e:  # noqa: BLE001
            log.info("whisper on GPU unavailable (%s), using CPU", str(e)[:120])
            model = None
        if model is None:
            model = WhisperModel(size, device="cpu", compute_type="int8", download_root=str(MODELS_DIR))
        _models[size] = model
        return model


def _read_wav(wav: Path):
    """WAV 16 кГц моно → float32-масив. Свій декодер, бо faster-whisper декодує через PyAV, а нові версії PyAV
    несумісні з ним (`open() got an unexpected keyword argument 'metadata_errors'`)."""
    import wave

    import numpy as np
    try:
        with wave.open(str(wav), "rb") as w:
            sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            raw = w.readframes(w.getnframes())
    except (wave.Error, OSError, EOFError) as e:
        log.warning("cannot read wav %s: %s", wav, e)
        return None
    if sw != 2 or sr != 16000:
        return None
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a


def transcribe(wav: Path, size: str = "small", duration: float = 0, on_progress: Callable[[float, str], None] | None = None,
               language: str | None = None) -> dict:
    if on_progress:
        on_progress(0.0, f"Завантажую модель розпізнавання «{size}» (перший раз — кілька хвилин)…")
    model = _load(size)
    audio = _read_wav(wav)
    segments, info = model.transcribe(audio if audio is not None else str(wav), beam_size=1, vad_filter=True,
                                      language=language, condition_on_previous_text=False)
    out = []
    for seg in segments:
        out.append((round(seg.start, 1), round(seg.end, 1), seg.text.strip()))
        if on_progress and duration:
            on_progress(min(1.0, seg.end / duration), f"Розпізнаю мову… {int(seg.end // 60)}:{int(seg.end % 60):02d}")
    return {"language": info.language, "probability": round(info.language_probability, 2), "segments": out}
