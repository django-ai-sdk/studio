from __future__ import annotations

from django.conf import settings
from django.utils.module_loading import import_string
from django_ai_sdk.artifacts.images import (
    GENERATE_IMAGE_TOOL_NAME,
    IMAGE_ARTIFACT,
    generate_image_tool,
)

from studio.agents.runtime import DefaultRuntimeAgent


def test_runtime_agents_get_the_sdk_image_tool() -> None:
    tool_path = settings.AI_SDK_RUNTIME_AGENT_TOOLS[GENERATE_IMAGE_TOOL_NAME]

    assert import_string(tool_path) is generate_image_tool
    assert DefaultRuntimeAgent.tool_artifacts[GENERATE_IMAGE_TOOL_NAME] is IMAGE_ARTIFACT
