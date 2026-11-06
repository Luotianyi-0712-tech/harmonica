"""In-process asynchronous job manager for OMR/audio.

FastAPI's async event loop must never run a 102s subprocess or a torch model.
Heavy work is submitted to a single worker thread; the HTTP layer gets a job id
and polls ``GET /api/jobs/{id}``. One worker keeps the 8G box from running two
1-2GB jobs at once.
"""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

from .errors import ApiError


job_lock = threading.RLock()


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"          # queued|running|succeeded|failed|cancelled
    stage: str = "queued"
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: dict | None = None
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0
    cancel_event: threading.Event = field(default_factory=threading.Event)
    started_at: float | None = None
    finished_at: float | None = None

    def update(self, *, stage: str | None = None, progress: float | None = None,
               message: str | None = None) -> None:
        with job_lock:
            if stage is not None:
                self.stage = stage
            if progress is not None:
                self.progress = max(0.0, min(1.0, float(progress)))
            if message is not None:
                self.message = message

    @property
    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def to_dict(self, *, include_result: bool = True) -> dict:
        with job_lock:
            out = {
                "schema": "harp-job/v1",
                "job_id": self.id,
                "kind": self.kind,
                "status": self.status,
                "stage": self.stage,
                "progress": round(self.progress, 4),
                "message": self.message,
                "partial": bool(isinstance(self.result, dict) and self.result.get("partial")),
                "error": self.error,
                "created_at": self.created_at,
                "expires_at": self.expires_at,
            }
            if include_result:
                out["result"] = self.result
            return out


class JobManager:
    def __init__(self, *, max_workers: int = 1, ttl_seconds: int = 3600,
                 queue_limit: int = 8):
        self.executor = ThreadPoolExecutor(max_workers=max_workers,
                                           thread_name_prefix="harp-job")
        self.ttl_seconds = ttl_seconds
        self.queue_limit = queue_limit
        self._jobs: dict[str, Job] = {}
        self._idem: dict[str, str] = {}

    def _cleanup_locked(self) -> None:
        now = time.time()
        for jid, job in list(self._jobs.items()):
            if job.expires_at and now > job.expires_at:
                self._jobs.pop(jid, None)
                if job.status == "queued":
                    job.cancel_event.set()

    def _active_count_locked(self) -> int:
        return sum(1 for j in self._jobs.values()
                   if j.status in ("queued", "running"))

    def submit(self, kind: str, fn: Callable[[Job], Any], *,
               idempotency_key: str | None = None) -> Job:
        with job_lock:
            self._cleanup_locked()
            if idempotency_key:
                old_id = self._idem.get(idempotency_key)
                old = self._jobs.get(old_id) if old_id else None
                if old is not None:
                    return old
            if self._active_count_locked() >= self.queue_limit:
                raise ApiError("ERR_JOB_BUSY", 429,
                               "识别任务排队已满，请稍后再试", retryable=True,
                               stage="queue")
            job = Job(id=uuid.uuid4().hex[:16], kind=kind,
                      expires_at=time.time() + self.ttl_seconds)
            self._jobs[job.id] = job
            if idempotency_key:
                self._idem[idempotency_key] = job.id

        self.executor.submit(self._run, job, fn)
        return job

    def _run(self, job: Job, fn: Callable[[Job], Any]) -> None:
        with job_lock:
            if job.cancel_event.is_set():
                job.status = "cancelled"
                job.finished_at = time.time()
                return
            job.status = "running"
            job.started_at = time.time()
            job.stage = "running"
        try:
            result = fn(job)
            with job_lock:
                if job.cancel_event.is_set():
                    job.status = "cancelled"
                    job.message = "已取消"
                else:
                    job.status = "succeeded"
                    job.progress = 1.0
                    job.result = result
                    job.message = "完成"
                    job.stage = "done"
                job.finished_at = time.time()
        except ApiError as exc:
            with job_lock:
                job.status = "failed"
                job.error = exc.to_dict()
                job.message = exc.message
                job.stage = exc.stage or "failed"
                job.finished_at = time.time()
        except Exception as exc:  # defensive: never leak traceback to clients
            with job_lock:
                job.status = "failed"
                job.error = {"code": "ERR_INTERNAL", "message": "识别任务失败",
                             "detail": str(exc)[:500], "retryable": True,
                             "stage": job.stage}
                job.message = "识别任务失败"
                job.finished_at = time.time()

    def get(self, job_id: str) -> Job | None:
        with job_lock:
            self._cleanup_locked()
            return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        with job_lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            job.cancel_event.set()
            if job.status == "queued":
                job.status = "cancelled"
                job.message = "已取消"
                job.finished_at = time.time()
            return True

    def stats(self) -> dict:
        with job_lock:
            self._cleanup_locked()
            counts: dict[str, int] = {}
            for j in self._jobs.values():
                counts[j.status] = counts.get(j.status, 0) + 1
            return {"total": len(self._jobs), "by_status": counts,
                    "queue_limit": self.queue_limit}


JOBS = JobManager()
