from __future__ import annotations

from django_ai_sdk.agents.runtime import RuntimeAgent
from django_ai_sdk.artifacts.images import GENERATE_IMAGE_TOOL_NAME, IMAGE_ARTIFACT

from studio.tools.memories import FileLookupMixin

__all__ = ["DefaultRuntimeAgent"]


class DefaultRuntimeAgent(FileLookupMixin, RuntimeAgent):
    """Demo project's default runtime-configurable agent.

    All configuration (model, prompt, tools, MCP servers) comes from DB.
    Register in AI_SDK_RUNTIME_AGENT_BASES to make it available.
    """

    tool_artifacts = {**FileLookupMixin.tool_artifacts, GENERATE_IMAGE_TOOL_NAME: IMAGE_ARTIFACT}
