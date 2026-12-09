"""Фонові задачі з прогресом (збір даних, аналіз відео, навчання моделі)."""
from __future__ import annotations

import logging
import threading
import time
import traceback
import uuid
from typing import Callable

log = logging.getLogger("minescope.jobs")


class Cancelled(BaseException):
    """Скасування задачі. Успадковано від BaseException, щоб `except Exception` у коді задач його не ковтав."""


class Job:
    def __init__(self, kind: str, title: str = ""):
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.title = title
        self.status = "queued"   # queued | running | done | error | cancelled
        self.progress = 0.0
        self.stage = "У черзі…"
        self.logs: list[str] = []
        self.partial = ""        # потоковий текст від AI
        self.result = None
        self.error: str | None = None
        self.created = time.time()
        self.finished: float | None = None
        self._cancel = threading.Event()
        self._lock = threading.Lock()

    # --- викликається з робочого потоку
    def update(self, progress: float | None = None, stage: str | None = None, log_line: str | None = None):
        with self._lock:
            if progress is not None:
                self.progress = max(0.0, min(100.0, float(progress)))
            if stage is not None:
                self.stage = stage
            if log_line:
                self.logs.append(f"{time.strftime('%H:%M:%S')}  {log_line}")
                self.logs = self.logs[-200:]
        if self._cancel.is_set():
            raise Cancelled()

    def add_partial(self, text: str):
        with self._lock:
            self.partial += text
        if self._cancel.is_set():
            raise Cancelled()

    def set_partial(self, text: str):
        with self._lock:
            self.partial = text

    def check(self):
        if self._cancel.is_set():
            raise Cancelled()

    def cancel(self):
        self._cancel.set()

    def to_dict(self, with_result: bool = True) -> dict:
        with self._lock:
            d = {
                "id": self.id,
                "kind": self.kind,
                "title": self.title,
                "status": self.status,
                "progress": round(self.progress, 1),
                "stage": self.stage,
                "logs": self.logs[-40:],
                "partial": self.partial,
                "error": self.error,
                "created": self.created,
                "finished": self.finished,
            }
            if with_result:
                d["result"] = self.result
            return d


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def start(kind: str, fn: Callable[[Job], object], title: str = "", exclusive: bool = False) -> Job:
    with _lock:
        if exclusive:
            for j in _jobs.values():
                if j.kind == kind and j.status in ("queued", "running"):
                    return j
        job = Job(kind, title)
        _jobs[job.id] = job
        # прибираємо старі
        if len(_jobs) > 100:
            for jid in sorted(_jobs, key=lambda k: _jobs[k].created)[:20]:
                if _jobs[jid].status not in ("queued", "running"):
                    _jobs.pop(jid, None)

    def run():
        job.status = "running"
        try:
            job.result = fn(job)
            job.status = "done"
            job.progress = 100.0
            if job.stage in ("У черзі…",) or not job.stage:
                job.stage = "Готово"
        except Cancelled:
            job.status = "cancelled"
            job.stage = "Скасовано"
        except Exception as e:  # noqa: BLE001
            log.error("job %s failed: %s\n%s", kind, e, traceback.format_exc())
            job.status = "error"
            job.error = str(e) or e.__class__.__name__
            job.stage = "Помилка"
        finally:
            job.finished = time.time()

    threading.Thread(target=run, name=f"job-{kind}-{job.id}", daemon=True).start()
    return job


def get(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def latest(kind: str) -> Job | None:
    js = [j for j in _jobs.values() if j.kind == kind]
    return max(js, key=lambda j: j.created) if js else None


def running(kind: str | None = None) -> list[Job]:
    return [j for j in _jobs.values() if j.status in ("queued", "running") and (kind is None or j.kind == kind)]
