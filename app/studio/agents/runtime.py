from __future__ import annotations

from typing import Any

from django_ai_sdk.agents.runtime import RuntimeAgent

from studio.models import AgentLimits
from studio.tools.memories import FileLookupMixin

__all__ = ["AgentLimitsMixin", "DefaultRuntimeAgent"]


class AgentLimitsMixin:
    agent_id: str
    has_loaded_limits = False

    async def load_limits(self) -> None:
        if self.has_loaded_limits:
            return
        if limits := await AgentLimits.objects.filter(agent_id=self.agent_id).afirst():
            limits.apply_to(self)
        self.has_loaded_limits = True

    async def get_tools(self, thread_id: str = "", user: Any = None) -> list[Any]:
        await self.load_limits()
        return await super().get_tools(thread_id=thread_id, user=user)

    async def get_run_adapter(self, thread_id: str | None = None, user: Any = None) -> Any:
        await self.load_limits()
        return await super().get_run_adapter(thread_id=thread_id, user=user)


class DefaultRuntimeAgent(AgentLimitsMixin, FileLookupMixin, RuntimeAgent):
    """Demo project's default runtime-configurable agent.

    All configuration (model, prompt, tools, MCP servers) comes from DB.
    Register in AI_SDK_RUNTIME_AGENT_BASES to make it available.
    """
