"""Antrian job in-process untuk pekerjaan panjang (generate AI dan OCR).

Job disimpan di memori proses. Cocok untuk satu instance/server tunggal.
"""
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

MAX_JOBS = 300


class JobQueue:
    def __init__(self, max_workers: int = 2):
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="guru-ai-job")
        self._jobs: dict = {}
        self._lock = threading.Lock()

    def submit(self, kind: str, user_id: int, func: Callable[[], object], message: str = "Menunggu antrian...") -> dict:
        job_id = uuid.uuid4().hex
        now = time.time()
        job = {
            "id": job_id,
            "kind": kind,
            "user_id": user_id,
            "status": "queued",
            "message": message,
            "result": None,
            "error": "",
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._prune_locked()
            self._jobs[job_id] = job
        self._executor.submit(self._run, job_id, func)
        return self.public(job)

    def _run(self, job_id: str, func: Callable[[], object]):
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job["status"] = "running"
            job["message"] = "Sedang diproses..."
            job["updated_at"] = time.time()
        try:
            result = func()
        except Exception as exc:
            with self._lock:
                job = self._jobs.get(job_id)
                if job:
                    job["status"] = "error"
                    job["error"] = str(exc)
                    job["message"] = "Gagal diproses."
                    job["updated_at"] = time.time()
            return
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["status"] = "done"
                job["result"] = result
                job["message"] = "Selesai."
                job["updated_at"] = time.time()

    def get(self, job_id: str, user_id: int) -> Optional[dict]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["user_id"] != user_id:
                return None
            return self.public(job)

    @staticmethod
    def public(job: dict) -> dict:
        return {
            "job_id": job["id"],
            "kind": job["kind"],
            "status": job["status"],
            "message": job["message"],
            "result": job["result"],
            "error": job["error"],
            "created_at": job["created_at"],
            "updated_at": job["updated_at"],
        }

    def _prune_locked(self):
        if len(self._jobs) < MAX_JOBS:
            return
        finished = [j for j in self._jobs.values() if j["status"] in ("done", "error")]
        finished.sort(key=lambda j: j["updated_at"])
        to_remove = max(1, len(self._jobs) - MAX_JOBS + 1)
        for job in finished[:to_remove]:
            self._jobs.pop(job["id"], None)


job_queue = JobQueue(max_workers=2)
