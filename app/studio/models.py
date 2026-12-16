from __future__ import annotations

from typing import Any

from django.db import models
from django_ai_sdk.agents.models import AgentSettings

__all__ = ["AgentLimits"]


class AgentLimits(models.Model):
    agent = models.OneToOneField(
        AgentSettings, on_delete=models.CASCADE, primary_key=True, related_name="limits"
    )
    compaction = models.BooleanField(null=True, blank=True)
    max_total_tokens = models.PositiveIntegerField(null=True, blank=True)
    remind_within_steps = models.PositiveSmallIntegerField(null=True, blank=True)
    backup_answer = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "agent limits"

    def __str__(self) -> str:
        return f"Limits of {self.agent_id}"

    def apply_to(self, agent: Any) -> None:
        agent.compaction = self.compaction
        agent.max_total_tokens = self.max_total_tokens
        agent.remind_within_steps = self.remind_within_steps
        agent.backup_answer = self.backup_answer
