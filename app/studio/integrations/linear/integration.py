from __future__ import annotations

from django_ai_sdk.integrations.linear import integration as linear


class LinearIntegration(linear.LinearIntegration):
    hint = "Engineering issue tracker for the team's tickets and projects."
    default_tools = ["list_issues"]
