from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from django.test import override_settings
from django_ai_sdk.workflows.definitions import compile_steps
from django_ai_sdk.workflows.runner import run_steps
from django_ai_sdk.workflows.schemas import WorkflowDefinition
from django_ai_sdk.workflows.steps import Step, StepOutcome, WorkflowContext

from studio.agents.steps import ContinueIfStep, DecideStep

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pytest_django.fixtures import SettingsWrapper

ROUTER_MODULE = "haystack.components.routers.openai_decisions_text_router"

STEPS = {
    "decide": "studio.agents.steps.DecideStep",
    "continue_if": "studio.agents.steps.ContinueIfStep",
    "echo": "tests.test_decisions.EchoStep",
}

CHOICES = [
    {"label": "refund", "description": "Wants money back"},
    {"label": "bug", "description": "Something is broken"},
]


class EchoStep(Step):
    async def run(self, ctx: WorkflowContext) -> StepOutcome:
        return StepOutcome(output=ctx.step(self.requires[0]))


def answer(choice: str = "", confidence: float = 0.9, kind: str = "choice") -> SimpleNamespace:
    return SimpleNamespace(
        answers=[SimpleNamespace(type=kind, choice=choice, confidence=confidence)]
    )


@pytest.fixture
def decisions(settings: SettingsWrapper) -> Iterator[MagicMock]:
    settings.OPENAI_API_KEY = "sk-test"
    with patch(f"{ROUTER_MODULE}.AsyncOpenAI") as async_openai:
        client = MagicMock()
        client.decisions.create = AsyncMock(return_value=answer("refund"))
        async_openai.return_value = client
        yield client


def triage(min_confidence: float | None = None) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "name": "triage",
            "steps": [
                {
                    "type": "decide",
                    "name": "sort",
                    "config": {
                        "question": "Which team handles this ticket?",
                        "choices": CHOICES,
                        "min_confidence": min_confidence,
                    },
                },
                {
                    "type": "continue_if",
                    "name": "if_refund",
                    "requires": ["sort"],
                    "config": {"step": "sort", "choices": ["refund"]},
                },
                {"type": "echo", "name": "refund", "requires": ["if_refund"]},
                {
                    "type": "continue_if",
                    "name": "if_bug",
                    "requires": ["sort"],
                    "config": {"step": "sort", "choices": ["bug"]},
                },
                {"type": "echo", "name": "bug", "requires": ["if_bug"]},
            ],
        }
    )


@override_settings(AI_SDK_WORKFLOWS={"STEPS": STEPS})
async def test_only_the_picked_branch_runs(decisions: MagicMock) -> None:
    outcomes = await run_steps(compile_steps(triage()), inputs={"ticket": "I was charged twice."})

    assert outcomes["sort"].output == {"choice": "refund", "text": "ticket: I was charged twice."}
    assert outcomes["refund"].output == "ticket: I was charged twice."
    assert outcomes["if_bug"].status == "skipped"
    assert outcomes["if_bug"].detail == "sort picked refund"
    assert outcomes["bug"].status == "skipped"
    question = decisions.decisions.create.call_args.kwargs["questions"][0]
    assert question["instructions"] == "Which team handles this ticket?"
    assert [choice["value"] for choice in question["choices"]] == ["refund", "bug"]


@override_settings(AI_SDK_WORKFLOWS={"STEPS": STEPS})
async def test_an_unsure_pick_runs_no_branch(decisions: MagicMock) -> None:
    decisions.decisions.create.return_value = answer("bug", confidence=0.2)

    outcomes = await run_steps(compile_steps(triage(0.5)), inputs={"ticket": "Hmm."})

    assert outcomes["sort"].detail == "not sure"
    assert outcomes["if_refund"].detail == "sort picked not sure"
    assert {outcomes["refund"].status, outcomes["bug"].status} == {"skipped"}


async def test_decide_sorts_what_the_required_steps_produced(decisions: MagicMock) -> None:
    step = DecideStep()
    step.requires = ("draft",)
    step.config = {"question": "Which?", "choices": CHOICES}
    ctx = WorkflowContext(steps={"draft": StepOutcome(output={"summary": "a crash"})})

    outcome = await step.run(ctx)

    assert outcome.output["choice"] == "refund"
    assert '"summary": "a crash"' in decisions.decisions.create.call_args.kwargs["input"]


async def test_decide_fails_when_the_api_fails(decisions: MagicMock) -> None:
    decisions.decisions.create.side_effect = ValueError("unexpected answer")
    step = DecideStep()
    step.config = {"question": "Which?", "choices": CHOICES}

    outcome = await step.run(WorkflowContext(inputs={"ticket": "x"}))

    assert outcome.status == "failed"
    assert outcome.detail.startswith("could not pick a category")


async def test_decide_fails_without_text() -> None:
    step = DecideStep()
    step.config = {"question": "Which?", "choices": CHOICES}

    outcome = await step.run(WorkflowContext())

    assert (outcome.status, outcome.detail) == ("failed", "there is nothing to sort")


@pytest.mark.parametrize(
    "config",
    [
        {"question": "Which?", "choices": CHOICES[:1]},
        {"question": "Which?", "choices": [CHOICES[0], CHOICES[0]]},
        {"question": "Which?", "choices": [CHOICES[0], {"label": "refused"}]},
        {"question": "Which?", "choices": [CHOICES[0], {"label": "  "}]},
        {"question": "", "choices": CHOICES},
    ],
)
def test_decide_refuses_a_bad_config(config: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        DecideStep.validate_config(config)


def test_continue_if_needs_a_step_and_a_choice() -> None:
    with pytest.raises(ValueError):
        ContinueIfStep.validate_config({"step": "sort", "choices": []})
    ContinueIfStep.validate_config({"step": "sort", "choices": ["refund"]})

