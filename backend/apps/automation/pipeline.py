"""Event-driven, resumable, idempotent pipelines on top of AutomationJob (master loop P6).

A pipeline is an ordered list of named steps. ``run(job_id)`` claims the job, runs the steps that are not yet recorded in
``job.result``, and persists progress after every step — so a retry, a CAPTCHA/OTP hand-off or a worker restart resumes where
it stopped and never repeats a finished step. There is no long-running loop: each run is one short Celery task.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, NamedTuple

from apps.automation.models import AutomationJob as J
from apps.automation.services import jobs

logger = logging.getLogger(__name__)


class StepFailed(Exception):
    """Raise from a step to fail the job; ``retryable=False`` skips the retry/backoff."""

    def __init__(self, message: str, *, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class StepOutcome:
    kind: str  # done | skip | human
    detail: dict = field(default_factory=dict)
    reason: str = ""
    prompt: str = ""

    @classmethod
    def done(cls, detail: dict | None = None) -> "StepOutcome":
        return cls("done", detail or {})

    @classmethod
    def skip(cls, why: str) -> "StepOutcome":
        return cls("skip", {"why": why})

    @classmethod
    def human(cls, reason: str, prompt: str = "") -> "StepOutcome":
        return cls("human", reason=reason, prompt=prompt)


class Step(NamedTuple):
    name: str
    func: Callable[[J], StepOutcome]


PIPELINES: dict[str, list[Step]] = {}


def register_pipeline(job_type: str, steps: list[Step]) -> None:
    PIPELINES[job_type] = list(steps)


def enqueue(job_type: str, key: str, payload: dict | None = None, *, max_attempts: int = 5, user=None):
    """→ (job, created). Idempotent by (job_type, key)."""
    return jobs.create_job(job_type=job_type, key=key, payload=payload, max_attempts=max_attempts, user=user)


def run(job_id: int) -> J | None:
    """Run one due job to its next stopping point. None when the job could not be claimed."""
    job = jobs.claim(job_id)
    if job is None:
        return None
    steps = PIPELINES.get(job.job_type)
    if steps is None:
        return jobs.fail(job_id, f"No pipeline registered for {job.job_type}", retryable=False)
    result = dict(job.result or {})
    completed, skipped = result.setdefault("completed", {}), result.setdefault("skipped", {})
    for step in steps:
        if step.name in completed or step.name in skipped:
            continue
        if jobs.is_cancelled(job_id):
            return J.objects.get(pk=job_id)
        try:
            outcome = step.func(job)
        except StepFailed as exc:
            jobs.save_progress(job_id, result)
            return jobs.fail(job_id, f"{step.name}: {exc}", retryable=exc.retryable)
        except Exception as exc:  # noqa: BLE001 - any step error is retried with backoff, then dead-lettered
            logger.exception("Pipeline step %s failed for job %s", step.name, job_id)
            jobs.save_progress(job_id, result)
            return jobs.fail(job_id, f"{step.name}: {type(exc).__name__}: {exc}")
        if outcome.kind == "human":
            jobs.save_progress(job_id, result)
            return jobs.need_human(job_id, reason=outcome.reason, prompt=outcome.prompt)
        (skipped.__setitem__(step.name, outcome.detail.get("why", "")) if outcome.kind == "skip"
         else completed.__setitem__(step.name, outcome.detail))
        jobs.save_progress(job_id, result)
    if jobs.is_cancelled(job_id):
        return J.objects.get(pk=job_id)
    return jobs.succeed(job_id, result)
