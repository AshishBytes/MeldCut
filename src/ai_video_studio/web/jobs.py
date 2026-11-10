"""Persistent local background jobs backed by SQLite."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

JobOperation = Callable[[str, Callable[[int, str], None]], Any]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobManager:
    """Runs bounded work and keeps status/history across app restarts."""

    def __init__(self, database: Path, max_workers: int = 2) -> None:
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="studio-job")
        self._futures: dict[str, Future[Any]] = {}
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=15000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project_slug TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    updated_at TEXT NOT NULL
                )"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS jobs_created_idx ON jobs(created_at DESC)")
            db.execute(
                "UPDATE jobs SET status='interrupted', error='Studio restarted before this job finished', "
                "finished_at=?, updated_at=? WHERE status IN ('queued','running')",
                (_now(), _now()),
            )

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        if result.get("result_json"):
            try:
                result["result"] = json.loads(result.pop("result_json"))
            except json.JSONDecodeError:
                result["result"] = None
        else:
            result.pop("result_json", None)
            result["result"] = None
        return result

    def submit(self, project_slug: str, kind: str, operation: JobOperation) -> dict[str, Any]:
        job_id = str(uuid4())
        now = _now()
        with self._lock, self._connect() as db:
            active = db.execute(
                "SELECT job_id, kind FROM jobs WHERE project_slug=? "
                "AND status IN ('queued','running') LIMIT 1",
                (project_slug,),
            ).fetchone()
            if active:
                raise RuntimeError(f"A {active['kind']} job is already active for this project ({active['job_id']})")
            db.execute(
                "INSERT INTO jobs(job_id,project_slug,kind,status,progress,message,created_at,updated_at) "
                "VALUES(?,?,?,'queued',0,'Waiting for a worker',?,?)",
                (job_id, project_slug, kind, now, now),
            )
            future = self._executor.submit(self._run, job_id, operation)
            self._futures[job_id] = future
        return self.get(job_id) or {"job_id": job_id, "status": "queued"}

    def _update(self, job_id: str, **values: Any) -> None:
        values["updated_at"] = _now()
        columns = ",".join(f"{key}=?" for key in values)
        with self._connect() as db:
            db.execute(
                f"UPDATE jobs SET {columns} WHERE job_id=?",
                (*values.values(), job_id),
            )

    def _run(self, job_id: str, operation: JobOperation) -> None:
        self._update(job_id, status="running", progress=1, message="Started", started_at=_now())

        def progress(value: int, message: str) -> None:
            self._update(job_id, progress=max(0, min(99, int(value))), message=str(message)[:500])

        try:
            result = operation(job_id, progress)
            encoded = json.dumps(result, ensure_ascii=False, default=str)
            self._update(
                job_id,
                status="complete", progress=100, message="Complete", result_json=encoded,
                error=None, finished_at=_now(),
            )
        except Exception as exc:  # background failures must become visible job records
            message = str(exc).strip() or exc.__class__.__name__
            self._update(
                job_id,
                status="failed", message="Failed", error=message[:4000],
                finished_at=_now(),
            )
        finally:
            with self._lock:
                self._futures.pop(job_id, None)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            return self._decode(db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone())

    def list(self, project_slug: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            if project_slug:
                rows = db.execute(
                    "SELECT * FROM jobs WHERE project_slug=? ORDER BY created_at DESC LIMIT ?",
                    (project_slug, min(max(limit, 1), 500)),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (min(max(limit, 1), 500),),
                ).fetchall()
            return [self._decode(row) or {} for row in rows]

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            future = self._futures.get(job_id)
            job = self.get(job_id)
            if not job:
                raise KeyError(job_id)
            if job["status"] != "queued" or future is None or not future.cancel():
                raise RuntimeError("This operation has started and cannot be cancelled safely")
            self._update(status="cancelled", message="Cancelled before start", finished_at=_now())
            self._futures.pop(job_id, None)
        return self.get(job_id) or job

    def rename_project(self, old_slug: str, new_slug: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE jobs SET project_slug=? WHERE project_slug=?", (new_slug, old_slug))

    def close(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=False)

