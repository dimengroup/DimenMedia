"""Process-local jobs: short tool calls without resubmitting paid generations."""

from __future__ import annotations

import threading
import time
import uuid

from .config import load_settings
from .errors import ImageGenError
from .images import GenerateRequest, generate, resolve_output_dir

MAX_ACTIVE_GENERATIONS = 2
MAX_RETAINED_JOBS = 100
JOB_TTL_SECONDS = 86400


class GenerationGate:
    """Limit paid generation calls shared by synchronous and background tools."""

    def __init__(self, limit: int = MAX_ACTIVE_GENERATIONS):
        self._slots = threading.BoundedSemaphore(limit)

    def run(self, function, *args, **kwargs):
        with self._slots:
            return function(*args, **kwargs)


class JobStore:
    def __init__(self, generation_gate: GenerationGate | None = None):
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.generation_gate = generation_gate or GenerationGate()

    def _prune_expired(self, now: float) -> None:
        expired = [
            job_id
            for job_id, job in self.jobs.items()
            if job["status"] != "running"
            and now - job.get("finished_at", job["created_at"]) >= JOB_TTL_SECONDS
        ]
        for job_id in expired:
            del self.jobs[job_id]

    def submit(self, request: GenerateRequest) -> dict:
        settings = load_settings()
        settings.require_ready()
        # Reject deterministic local input errors before returning a job ID.
        resolve_output_dir(request, settings)
        with self.lock:
            # Bound memory; never evict running jobs. Completed jobs expire after 24 hours.
            now = time.time()
            self._prune_expired(now)
            if sum(v["status"] == "running" for v in self.jobs.values()) >= MAX_ACTIVE_GENERATIONS:
                raise ImageGenError(
                    "Two generations are already running. Poll their job IDs before submitting another."
                )
            if len(self.jobs) >= MAX_RETAINED_JOBS:
                oldest = min(
                    (k for k, v in self.jobs.items() if v["status"] != "running"),
                    key=lambda k: self.jobs[k]["created_at"],
                )
                del self.jobs[oldest]
            job_id = uuid.uuid4().hex
            self.jobs[job_id] = {
                "job_id": job_id,
                "status": "running",
                "created_at": now,
                "preview": request.preview,
            }

        def run():
            try:
                result = self.generation_gate.run(generate, request, settings)
                update = {"status": "completed", "result": result, "finished_at": time.time()}
            except ImageGenError as exc:
                update = {"status": "failed", "error": str(exc), "finished_at": time.time()}
            except Exception:
                update = {
                    "status": "failed",
                    "error": "Generation failed; check local configuration, file permissions and provider status.",
                    "finished_at": time.time(),
                }
            with self.lock:
                self.jobs[job_id].update(update)

        threading.Thread(target=run, name=f"image-job-{job_id[:8]}", daemon=True).start()
        return {
            "job_id": job_id,
            "status": "running",
            "poll_after_seconds": 5,
            "message": "Use get_image_job with this ID on the same MCP server. Do not resubmit while waiting; each submission may be billed. Jobs are lost if this server process exits.",
        }

    def get(self, job_id: str) -> dict:
        with self.lock:
            self._prune_expired(time.time())
            if job_id not in self.jobs:
                raise ImageGenError(
                    "Unknown job ID on this MCP server. It may have restarted or the job expired. Do not automatically resubmit a potentially billed request."
                )
            return dict(self.jobs[job_id])
