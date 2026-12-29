"""P1b: AutomationJob state machine — idempotency, bounded retry + backoff, dead-letter, human hand-off, pause/cancel, audit."""
from datetime import timedelta

import pytest
from django.test import TestCase
from django.utils import timezone

from apps.automation.models import AutomationEvent, AutomationJob as J
from apps.automation.services import jobs


def make(**kw):
    kw.setdefault("job_type", "portal_fetch")
    kw.setdefault("key", "lic-1")
    return jobs.create_job(**kw)


class CreateTests(TestCase):
    def test_idempotent_by_type_and_key(self):
        a, c1 = make()
        b, c2 = make(payload={"x": 1})
        assert (c1, c2) == (True, False) and a.pk == b.pk and J.objects.count() == 1

    def test_same_key_other_type_is_a_new_job(self):
        make(); _, created = make(job_type="doc_extract")
        assert created

    def test_secrets_in_payload_are_refused(self):
        for bad in ({"password": "x"}, {"nested": {"session_cookie": "x"}}, {"OTP": "123"}):
            with pytest.raises(ValueError):
                make(key=str(bad), payload=bad)

    def test_creation_is_audited(self):
        job, _ = make()
        assert AutomationEvent.objects.filter(job=job, to_status=J.PENDING).count() == 1


class ClaimAndRetryTests(TestCase):
    def test_claim_moves_to_running_and_counts_an_attempt(self):
        job, _ = make()
        got = jobs.claim(job.pk)
        assert got.status == J.RUNNING and got.attempts == 1 and got.started_at

    def test_a_job_cannot_be_claimed_twice(self):
        job, _ = make(); jobs.claim(job.pk)
        assert jobs.claim(job.pk) is None

    def test_not_due_job_is_not_claimed(self):
        job, _ = make(); J.objects.filter(pk=job.pk).update(next_attempt_at=timezone.now() + timedelta(minutes=5))
        assert jobs.claim(job.pk) is None

    def test_retryable_failure_schedules_exponential_backoff(self):
        job, _ = make(max_attempts=4)
        delays = []
        for _ in range(3):
            jobs.claim(job.pk)
            j = jobs.fail(job.pk, "timeout")
            assert j.status == J.PENDING
            delays.append((j.next_attempt_at - timezone.now()).total_seconds())
            J.objects.filter(pk=job.pk).update(next_attempt_at=None)
        assert delays[0] < delays[1] < delays[2]

    def test_backoff_is_capped(self):
        assert jobs.backoff_seconds(50) == jobs.MAX_BACKOFF_SECONDS

    def test_exhausted_retries_go_to_dead_letter(self):
        job, _ = make(max_attempts=2)
        jobs.claim(job.pk); jobs.fail(job.pk, "e1"); J.objects.filter(pk=job.pk).update(next_attempt_at=None)
        jobs.claim(job.pk)
        assert jobs.fail(job.pk, "e2").status == J.DEAD

    def test_non_retryable_failure_is_failed_immediately(self):
        job, _ = make(); jobs.claim(job.pk)
        assert jobs.fail(job.pk, "bad credentials", retryable=False).status == J.FAILED

    def test_error_text_is_truncated_and_redacted(self):
        job, _ = make(); jobs.claim(job.pk)
        j = jobs.fail(job.pk, "login failed password=hunter2 token: abc123 " + "x" * 5000, retryable=False)
        assert "hunter2" not in j.last_error and "abc123" not in j.last_error and len(j.last_error) <= jobs.MAX_ERROR_CHARS

    def test_success_records_result(self):
        job, _ = make(); jobs.claim(job.pk)
        j = jobs.succeed(job.pk, {"documents": 2})
        assert j.status == J.SUCCEEDED and j.result == {"documents": 2} and j.finished_at


class HumanHandOffTests(TestCase):
    def test_captcha_pauses_for_a_human_without_burning_an_attempt(self):
        job, _ = make(); jobs.claim(job.pk)
        j = jobs.need_human(job.pk, reason=J.CAPTCHA, prompt="Solve the captcha")
        assert j.status == J.NEEDS_HUMAN and j.human_reason == J.CAPTCHA and j.human_prompt
        j = jobs.resolve_human(job.pk)
        assert j.status == J.PENDING and j.attempts == 0 and j.human_reason == ""

    def test_needs_human_jobs_are_never_claimed(self):
        job, _ = make(); jobs.claim(job.pk); jobs.need_human(job.pk, reason=J.OTP)
        assert jobs.claim(job.pk) is None


class PauseCancelTests(TestCase):
    def test_pause_resume(self):
        job, _ = make()
        assert jobs.pause(job.pk).status == J.PAUSED and jobs.claim(job.pk) is None
        assert jobs.resume(job.pk).status == J.PENDING and jobs.claim(job.pk) is not None

    def test_cancel_and_terminal_states_are_final(self):
        job, _ = make()
        assert jobs.cancel(job.pk).status == J.CANCELLED
        with pytest.raises(jobs.InvalidTransition):
            jobs.resume(job.pk)

    def test_illegal_transitions_raise(self):
        job, _ = make()
        with pytest.raises(jobs.InvalidTransition):
            jobs.succeed(job.pk, {})  # never claimed
        with pytest.raises(jobs.InvalidTransition):
            jobs.resolve_human(job.pk)

    def test_cancel_requested_is_visible_to_a_running_worker(self):
        job, _ = make(); jobs.claim(job.pk); jobs.cancel(job.pk)
        assert jobs.is_cancelled(job.pk) is True


class DueAndAuditTests(TestCase):
    def test_due_jobs_orders_oldest_first_and_filters(self):
        a, _ = make(key="a"); b, _ = make(key="b"); c, _ = make(key="c")
        jobs.pause(c.pk); J.objects.filter(pk=b.pk).update(next_attempt_at=timezone.now() + timedelta(hours=1))
        assert [j.pk for j in jobs.due_jobs()] == [a.pk]

    def test_every_transition_is_an_event(self):
        job, _ = make(); jobs.claim(job.pk); jobs.fail(job.pk, "boom")
        kinds = list(AutomationEvent.objects.filter(job=job).order_by("pk").values_list("to_status", flat=True))
        assert kinds == [J.PENDING, J.RUNNING, J.PENDING]


class RequeueTests(TestCase):
    def test_dead_job_can_be_replayed_by_an_operator(self):
        job, _ = make(max_attempts=1); jobs.claim(job.pk)
        assert jobs.fail(job.pk, "x").status == J.DEAD
        j = jobs.requeue(job.pk)
        assert j.status == J.PENDING and j.attempts == 0 and j.last_error == "x" and j.finished_at is None

    def test_succeeded_job_cannot_be_requeued(self):
        job, _ = make(); jobs.claim(job.pk); jobs.succeed(job.pk)
        with pytest.raises(jobs.InvalidTransition):
            jobs.requeue(job.pk)
