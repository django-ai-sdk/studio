from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from django_ai_sdk.agents.models import AgentSettings, AgentUser
from django_ai_sdk.agents.services import AgentService
from django_ai_sdk.agents.tool_agent import default_hooks
from django_ai_sdk.testing import FakeLLM
from haystack.hooks.backup_answer import BackupAnswerHook
from haystack.hooks.budget import StepBudgetReminderHook, TokenBudgetHook
from haystack.hooks.compaction import CompactionHook

from studio.agents.runtime import DefaultRuntimeAgent
from studio.models import AgentLimits

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def config() -> AgentSettings:
    return AgentSettings.objects.create(name="Researcher", slug="researcher", model="gpt-4o")


@pytest.fixture
def manager(django_user_model: Any, config: AgentSettings) -> Any:
    user = django_user_model.objects.create_user(email="manager@example.com", password="pw")
    AgentUser.objects.create(agent=config, user=user, can_manage=True)
    return user


def hook_types(agent: Any) -> set[type]:
    return {type(hook) for hooks in default_hooks(agent).values() for hook in hooks}


async def test_saved_limits_reach_the_runtime_agent(config: AgentSettings) -> None:
    await AgentLimits.objects.acreate(
        agent=config,
        compaction=True,
        max_total_tokens=50_000,
        remind_within_steps=2,
        backup_answer=True,
    )
    agent = await AgentService.get(str(config.id))
    assert isinstance(agent, DefaultRuntimeAgent)
    with patch.object(DefaultRuntimeAgent, "llm", FakeLLM("ok")):
        await agent.get_tools()
        types = hook_types(agent)
    assert (agent.compaction, agent.max_total_tokens) == (True, 50_000)
    assert (agent.remind_within_steps, agent.backup_answer) == (2, True)
    assert {CompactionHook, TokenBudgetHook, StepBudgetReminderHook, BackupAnswerHook} <= types


async def test_agents_without_limits_keep_the_sdk_defaults(config: AgentSettings) -> None:
    agent = await AgentService.get(str(config.id))
    await agent.get_tools()
    assert (agent.compaction, agent.max_total_tokens) == (None, None)
    assert (agent.remind_within_steps, agent.backup_answer) == (None, False)
    assert not {CompactionHook, TokenBudgetHook, StepBudgetReminderHook, BackupAnswerHook} & (
        hook_types(agent)
    )


def test_the_limits_api(client: Any, manager: Any, config: AgentSettings) -> None:
    url = f"/api/agents/runtimes/{config.id}/limits/"
    client.force_login(manager)
    assert client.get(url).json() == {
        "compaction": None,
        "compaction_default": False,
        "max_total_tokens": None,
        "remind_within_steps": None,
        "backup_answer": False,
        "max_agent_steps": DefaultRuntimeAgent.max_agent_steps,
    }
    saved = client.put(
        url,
        {"compaction": True, "max_total_tokens": 80_000, "remind_within_steps": 2},
        content_type="application/json",
    ).json()
    assert (saved["compaction"], saved["max_total_tokens"], saved["backup_answer"]) == (
        True,
        80_000,
        False,
    )
    limits = AgentLimits.objects.get(agent=config)
    assert (limits.max_total_tokens, limits.remind_within_steps) == (80_000, 2)


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        ({"max_total_tokens": 0}, 422),
        ({"remind_within_steps": -1}, 422),
        ({"remind_within_steps": DefaultRuntimeAgent.max_agent_steps + 1}, 400),
    ],
)
def test_limits_must_be_positive_and_within_the_steps(
    client: Any, manager: Any, config: AgentSettings, payload: dict[str, int], status: int
) -> None:
    client.force_login(manager)
    response = client.put(
        f"/api/agents/runtimes/{config.id}/limits/", payload, content_type="application/json"
    )
    assert response.status_code == status
    assert not AgentLimits.objects.exists()


def test_only_managers_change_limits(
    client: Any, django_user_model: Any, config: AgentSettings
) -> None:
    user = django_user_model.objects.create_user(email="user@example.com", password="pw")
    AgentUser.objects.create(agent=config, user=user)
    client.force_login(user)
    assert client.get(f"/api/agents/runtimes/{config.id}/limits/").status_code == 200
    response = client.put(
        f"/api/agents/runtimes/{config.id}/limits/",
        {"backup_answer": True},
        content_type="application/json",
    )
    assert response.status_code == 403
    assert not AgentLimits.objects.exists()
