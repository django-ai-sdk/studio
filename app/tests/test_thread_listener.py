from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from django_ai_sdk.conversation.models import Thread

from studio.agents import listeners
from studio.agents.listeners import ThreadMessageListener
from studio.agents.workspace_assistant import WorkspaceAssistantAgent

pytestmark = pytest.mark.django_db(transaction=True)


async def no_title(**kwargs: Any) -> None:
    return None


async def test_a_posted_result_names_the_workflow_as_its_source(
    django_user_model: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(listeners, "generate_thread_title", no_title)
    user = await django_user_model.objects.acreate(email="u@example.com")
    listener = ThreadMessageListener(
        {"agent_id": WorkspaceAssistantAgent._agent_id, "step": "summary"}
    )
    ctx = SimpleNamespace(
        user=user, workflow="weekly-digest", run_id="run-1", step={"summary": "12 tickets."}.get
    )
    await listener.on_run_end(ctx, None)
    thread = await Thread.objects.aget(user=user)
    assert thread.title == "weekly-digest"
    assert thread.metadata["source"] == "workflow"
