from __future__ import annotations

from django_ai_sdk.integrations.linear.integration import LinearIntegration as _LinearIntegration


class LinearIntegration(_LinearIntegration):
    hint = "Engineering issue tracker for the team's tickets and projects."
    default_tools = ["list_issues"]
