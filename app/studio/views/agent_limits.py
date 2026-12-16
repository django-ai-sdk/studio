from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from django.http import HttpRequest
from django_ai_sdk.agents.config import get_runtime_agent_class
from django_ai_sdk.agents.services import AgentService
from django_ai_sdk.errors import UserError
from django_ai_sdk.permissions import Operation
from django_ai_sdk.utils import resolve_setting
from ninja import Field, Router, Schema

from studio.models import AgentLimits

if TYPE_CHECKING:
    from django_ai_sdk.agents.models import AgentSettings

router = Router(tags=["agents"])


class AgentLimitsIn(Schema):
    compaction: bool | None = None
    max_total_tokens: int | None = Field(None, ge=1)
    remind_within_steps: int | None = Field(None, ge=1)
    backup_answer: bool = False


class AgentLimitsOut(Schema):
    compaction: bool | None
    compaction_default: bool
    max_total_tokens: int | None
    remind_within_steps: int | None
    backup_answer: bool
    max_agent_steps: int


def build_limits_out(agent_settings: AgentSettings, limits: AgentLimits) -> AgentLimitsOut:
    return AgentLimitsOut(
        compaction=limits.compaction,
        compaction_default=bool(resolve_setting("AI_SDK_COMPACTION", False)),
        max_total_tokens=limits.max_total_tokens,
        remind_within_steps=limits.remind_within_steps,
        backup_answer=limits.backup_answer,
        max_agent_steps=get_runtime_agent_class(agent_settings.agent).max_agent_steps,
    )


@router.get(
    "/agents/runtimes/{runtime_id}/limits/",
    response=AgentLimitsOut,
    operation_id="get_agent_limits",
)
async def get_agent_limits(request: HttpRequest, runtime_id: UUID) -> Any:
    user = await request.auser()
    agent_settings = await AgentService.get_runtime_config(
        str(runtime_id), user, Operation.VIEW_AGENT
    )
    limits = await AgentLimits.objects.filter(agent=agent_settings).afirst() or AgentLimits(
        agent=agent_settings
    )
    return build_limits_out(agent_settings, limits)


@router.put(
    "/agents/runtimes/{runtime_id}/limits/",
    response=AgentLimitsOut,
    operation_id="update_agent_limits",
)
async def update_agent_limits(
    request: HttpRequest, runtime_id: UUID, payload: AgentLimitsIn
) -> Any:
    user = await request.auser()
    agent_settings = await AgentService.get_runtime_config(
        str(runtime_id), user, Operation.UPDATE_AGENT
    )
    max_agent_steps = get_runtime_agent_class(agent_settings.agent).max_agent_steps
    if payload.remind_within_steps and payload.remind_within_steps > max_agent_steps:
        raise UserError(f"Warn at most {max_agent_steps} steps before the end.")
    limits, _ = await AgentLimits.objects.aupdate_or_create(
        agent=agent_settings, defaults=payload.model_dump()
    )
    return build_limits_out(agent_settings, limits)
