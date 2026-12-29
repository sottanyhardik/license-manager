"""P6: event-driven, resumable, idempotent pipeline engine on top of AutomationJob."""
import pytest
from django.test import TestCase

from apps.automation import pipeline as pl
from apps.automation.models import AutomationJob as J
from apps.automation.services import jobs

TYPE = "test_pipe"


def step(name, log, outcome=None, boom=None):
    def run(job):
        log.append(name)
        if boom and boom.get("n", 0) > 0:
            boom["n"] -= 1
            raise RuntimeError(f"{name} failed")
        return outcome or pl.StepOutcome.done({"ran": name})
    return pl.Step(name, run)


class EngineTests(TestCase):
    def setUp(self):
        self.log = []
        pl.PIPELINES.pop(TYPE, None)

    def tearDown(self):
        pl.PIPELINES.pop(TYPE, None)

    def test_all_steps_run_in_order_and_the_job_succeeds(self):
        pl.register_pipeline(TYPE, [step("a", self.log), step("b", self.log), step("c", self.log)])
        job, _ = pl.enqueue(TYPE, "k1")
        out = pl.run(job.pk)
        assert self.log == ["a", "b", "c"] and out.status == J.SUCCEEDED
        assert list(out.result["completed"]) == ["a", "b", "c"] and out.result["completed"]["b"] == {"ran": "b"}

    def test_enqueue_is_idempotent(self):
        pl.register_pipeline(TYPE, [step("a", self.log)])
        a, c1 = pl.enqueue(TYPE, "k1"); b, c2 = pl.enqueue(TYPE, "k1")
        assert (c1, c2) == (True, False) and a.pk == b.pk

    def test_a_failed_step_retries_and_resumes_without_redoing_finished_steps(self):
        boom = {"n": 1}
        pl.register_pipeline(TYPE, [step("a", self.log), step("b", self.log, boom=boom), step("c", self.log)])
        job, _ = pl.enqueue(TYPE, "k1")
        first = pl.run(job.pk)
        assert first.status == J.PENDING and self.log == ["a", "b"] and "a" in first.result["completed"]
        J.objects.filter(pk=job.pk).update(next_attempt_at=None)
        second = pl.run(job.pk)
        assert second.status == J.SUCCEEDED and self.log == ["a", "b", "b", "c"]  # a not repeated

    def test_exhausted_retries_dead_letter(self):
        pl.register_pipeline(TYPE, [step("a", self.log, boom={"n": 99})])
        job, _ = pl.enqueue(TYPE, "k1", max_attempts=1)
        assert pl.run(job.pk).status == J.DEAD

    def test_a_step_can_hand_off_to_a_human_and_resume_afterwards(self):
        asked = {"n": 0}

        def captcha(job):
            asked["n"] += 1
            return pl.StepOutcome.done({"ok": True}) if asked["n"] > 1 else pl.StepOutcome.human(J.CAPTCHA, "Solve it")
        pl.register_pipeline(TYPE, [step("a", self.log), pl.Step("login", captcha), step("c", self.log)])
        job, _ = pl.enqueue(TYPE, "k1")
        waiting = pl.run(job.pk)
        assert waiting.status == J.NEEDS_HUMAN and waiting.human_reason == J.CAPTCHA and self.log == ["a"]
        jobs.resolve_human(job.pk)
        done = pl.run(job.pk)
        assert done.status == J.SUCCEEDED and self.log == ["a", "c"]

    def test_skipped_steps_are_recorded_not_run(self):
        pl.register_pipeline(TYPE, [pl.Step("opt", lambda j: pl.StepOutcome.skip("not requested")), step("b", self.log)])
        job, _ = pl.enqueue(TYPE, "k1")
        out = pl.run(job.pk)
        assert out.status == J.SUCCEEDED and out.result["skipped"] == {"opt": "not requested"}

    def test_cancel_between_steps_stops_the_run(self):
        def cancel_me(job):
            jobs.cancel(job.pk)
            return pl.StepOutcome.done({})
        pl.register_pipeline(TYPE, [pl.Step("a", cancel_me), step("b", self.log)])
        job, _ = pl.enqueue(TYPE, "k1")
        out = pl.run(job.pk)
        assert out.status == J.CANCELLED and self.log == []

    def test_unknown_pipeline_fails_without_retry(self):
        job, _ = jobs.create_job(job_type="nope", key="x")
        assert pl.run(job.pk).status == J.FAILED

    def test_run_of_a_job_that_is_not_due_does_nothing(self):
        pl.register_pipeline(TYPE, [step("a", self.log)])
        job, _ = pl.enqueue(TYPE, "k1"); jobs.pause(job.pk)
        assert pl.run(job.pk) is None and self.log == []


def test_secrets_are_still_refused_in_pipeline_payloads():
    pl.register_pipeline(TYPE, [])
    with pytest.raises(ValueError):
        pl.enqueue(TYPE, "k", payload={"password": "x"})
    pl.PIPELINES.pop(TYPE, None)


class DispatchTests(TestCase):
    def test_dispatch_due_queues_only_due_pending_jobs(self):
        from unittest import mock

        from apps.automation import tasks

        a, _ = jobs.create_job(job_type=TYPE, key="a"); b, _ = jobs.create_job(job_type=TYPE, key="b"); jobs.pause(b.pk)
        with mock.patch.object(tasks.run_job, "delay") as delay:
            assert tasks.dispatch_due(limit=10) == 1
        delay.assert_called_once_with(a.pk)
