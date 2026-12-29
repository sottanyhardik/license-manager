"""Automation job state + audit events (P1b). Payloads must never carry secrets (enforced in services.jobs)."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class AutomationJob(models.Model):
    PENDING, RUNNING, NEEDS_HUMAN, PAUSED = "PENDING", "RUNNING", "NEEDS_HUMAN", "PAUSED"
    SUCCEEDED, FAILED, DEAD, CANCELLED = "SUCCEEDED", "FAILED", "DEAD", "CANCELLED"
    STATUS_CHOICES = [(s, s.replace("_", " ").title()) for s in
                      (PENDING, RUNNING, NEEDS_HUMAN, PAUSED, SUCCEEDED, FAILED, DEAD, CANCELLED)]
    TERMINAL = frozenset({SUCCEEDED, FAILED, DEAD, CANCELLED})

    CAPTCHA, OTP, MFA, OTHER = "CAPTCHA", "OTP", "MFA", "OTHER"
    HUMAN_REASONS = [(CAPTCHA, "CAPTCHA"), (OTP, "OTP"), (MFA, "MFA"), (OTHER, "Other")]

    job_type = models.CharField(max_length=48)
    key = models.CharField(max_length=128, help_text="Idempotency key, unique per job type")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    result = models.JSONField(default=dict, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    human_reason = models.CharField(max_length=8, choices=HUMAN_REASONS, blank=True)
    human_prompt = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_on = models.DateTimeField(default=timezone.now)
    updated_on = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["job_type", "key"], name="uniq_automation_job_type_key")]
        indexes = [models.Index(fields=["status", "next_attempt_at"])]

    def __str__(self) -> str:
        return f"{self.job_type}:{self.key} [{self.status}]"


class AutomationEvent(models.Model):
    job = models.ForeignKey(AutomationJob, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=16, blank=True)
    to_status = models.CharField(max_length=16)
    note = models.TextField(blank=True)
    created_on = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
