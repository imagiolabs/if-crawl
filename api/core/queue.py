"""Bounded in-process job queue for batch and crawl operations."""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from fastapi import HTTPException


@dataclass
class Job:
    id: str
    kind: str
    total: int
    status: str = "queued"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed: int = 0
    failed: int = 0
    results: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def view(self, offset: int = 0, limit: int = 100) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "total": self.total,
            "completed": self.completed,
            "failed": self.failed,
            "created_at": self.created_at,
            "results": self.results[offset:offset + limit],
            "next": offset + limit if len(self.results) > offset + limit else None,
            "error": self.error,
            "elapsed_ms": getattr(self, "elapsed_ms", 0),
        }


Work = Callable[[Job, asyncio.Semaphore], Awaitable[None]]


class JobQueue:
    def __init__(self, max_jobs: int, concurrency: int) -> None:
        self.max_jobs = max_jobs
        self.semaphore = asyncio.Semaphore(concurrency)
        self.jobs: dict[str, Job] = {}
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def submit(self, kind: str, total: int, work: Work, meta: dict[str, Any] | None = None) -> Job:
        if len(self.jobs) >= self.max_jobs:
            stale = [job for job in self.jobs.values() if job.status in ("completed", "failed")]
            for job in stale[: len(stale) // 2 or 1]:
                self.jobs.pop(job.id, None)
            if len(self.jobs) >= self.max_jobs:
                raise HTTPException(status_code=429, detail="job queue is full")
        job = Job(id=uuid.uuid4().hex, kind=kind, total=total, meta=meta or {})
        self.jobs[job.id] = job
        self._tasks[job.id] = asyncio.create_task(self._run(job, work))
        return job

    async def _run(self, job: Job, work: Work) -> None:
        job.status = "running"
        started = time.monotonic()
        try:
            await work(job, self.semaphore)
        except asyncio.CancelledError:
            job.status = "failed"
            job.error = "cancelled"
            raise
        except Exception as exc:
            job.status = "failed"
            job.error = f"{type(exc).__name__}: {str(exc)[:200]}"
        else:
            job.status = "completed"
        finally:
            job.total = max(job.total, job.completed + job.failed)
            job.elapsed_ms = round((time.monotonic() - started) * 1000, 1)  # type: ignore[attr-defined]

    def get(self, job_id: str, offset: int = 0) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return job

    async def shutdown(self) -> None:
        for task in self._tasks.values():
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
