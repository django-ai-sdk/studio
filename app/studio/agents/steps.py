from __future__ import annotations

import json
from functools import cached_property
from typing import TYPE_CHECKING, Any

from django_ai_sdk.decisions import Decision, DecisionAgent
from django_ai_sdk.decisions.agent import LOW_CONFIDENCE, REFUSED
from django_ai_sdk.workflows.steps import AgentStep, Step, StepOutcome
from haystack.core.errors import PipelineRuntimeError
from openai import OpenAIError
from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from collections.abc import Mapping

    from django_ai_sdk.workflows.steps import WorkflowContext

from .document_extraction import DocumentExtractionAgent


class ThreadDigest(BaseModel):
    title: str
    summary: str


class GatherStep(Step):
    async def run(self, ctx: WorkflowContext) -> StepOutcome:
        from django_ai_sdk.conversation.models import Message

        rows = [
            row
            async for row in Message.objects.filter(thread_id=ctx.input("thread"), is_deleted=False)
            .order_by("created_at")
            .values_list("result", flat=True)
        ]
        text = "\n\n".join(f"{row.get('role', '')}: {row.get('content', '')}" for row in rows)
        if not text.strip():
            return StepOutcome(status="failed", detail="the thread has no messages")
        return StepOutcome(output=text, detail=f"{len(rows)} messages")


class DigestStep(AgentStep):
    agent = DocumentExtractionAgent
    schema = ThreadDigest
    instructions = (
        "You summarise conversations. Reply with a title of at most six "
        "words and a two-sentence summary."
    )

    async def user_message(self, ctx: WorkflowContext) -> str:
        return ctx.step("transcript", "")

    async def run(self, ctx: WorkflowContext) -> StepOutcome:
        from django_ai_sdk.conversation.models import Thread

        outcome = await super().run(ctx)
        if outcome.status != "completed":
            return outcome

        title = outcome.output["title"]
        await Thread.objects.filter(id=ctx.input("thread")).aupdate(title=title)
        return StepOutcome(output=outcome.output, detail=title)


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=255)


class DecideConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)
    choices: list[Choice] = Field(min_length=2, max_length=20)
    min_confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def check_labels(self) -> DecideConfig:
        labels = [choice.label.strip() for choice in self.choices]
        if not all(labels):
            raise ValueError("every choice needs a name")
        if len(set(labels)) != len(labels):
            raise ValueError("every choice needs a different name")
        if reserved := {LOW_CONFIDENCE, REFUSED} & set(labels):
            raise ValueError(f"{sorted(reserved)[0]!r} is reserved")
        return self


class ContinueIfConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: str = Field(min_length=1)
    choices: list[str] = Field(min_length=1, max_length=20)


UNSURE_DETAILS = {LOW_CONFIDENCE: "not sure", REFUSED: "declined to choose"}


def to_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, default=str, indent=2)


def get_text_to_sort(ctx: WorkflowContext, requires: tuple[str, ...]) -> str:
    if requires:
        values = [ctx.step(name) for name in requires]
        return "\n\n".join(to_text(value) for value in values if value is not None)
    return "\n\n".join(f"{name}: {to_text(value)}" for name, value in ctx.inputs.items())


class DecideStep(Step):
    @classmethod
    def validate_config(cls, config: Mapping[str, Any]) -> None:
        DecideConfig.model_validate(dict(config))

    @cached_property
    def decide_config(self) -> DecideConfig:
        return DecideConfig.model_validate(dict(self.config))

    async def run(self, ctx: WorkflowContext) -> StepOutcome:
        config = self.decide_config
        text = get_text_to_sort(ctx, self.requires).strip()
        if not text:
            return StepOutcome(status="failed", detail="there is nothing to sort")
        agent = DecisionAgent(
            [Decision(choice.label.strip(), choice.description) for choice in config.choices],
            instructions=config.question,
            min_confidence=config.min_confidence,
        )
        try:
            result = await agent.run_async(text)
        except (OpenAIError, PipelineRuntimeError, ValueError) as exc:
            return StepOutcome(status="failed", detail=f"could not pick a category: {exc}"[:255])
        return StepOutcome(
            output={"choice": result.decision, "text": text},
            detail=UNSURE_DETAILS.get(result.decision, result.decision),
        )


class ContinueIfStep(Step):
    @classmethod
    def validate_config(cls, config: Mapping[str, Any]) -> None:
        ContinueIfConfig.model_validate(dict(config))

    @cached_property
    def continue_if_config(self) -> ContinueIfConfig:
        return ContinueIfConfig.model_validate(dict(self.config))

    def get_decision(self, ctx: WorkflowContext) -> dict[str, Any]:
        decision = ctx.step(self.continue_if_config.step)
        return decision if isinstance(decision, dict) else {}

    async def skip_if(self, ctx: WorkflowContext) -> str:
        config = self.continue_if_config
        choice = str(self.get_decision(ctx).get("choice") or "")
        if choice in config.choices:
            return ""
        return f"{config.step} picked {UNSURE_DETAILS.get(choice, choice) or 'nothing'}"

    async def run(self, ctx: WorkflowContext) -> StepOutcome:
        decision = self.get_decision(ctx)
        return StepOutcome(output=decision.get("text", ""), detail=str(decision.get("choice", "")))
