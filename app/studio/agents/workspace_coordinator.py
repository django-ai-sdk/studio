from __future__ import annotations

import random
from typing import TYPE_CHECKING, Annotated

from django.conf import settings
from django.utils import timezone
from django_ai_sdk import Agent
from django_ai_sdk.adapters.base import Run, Stream
from django_ai_sdk.adapters.suggestions import DefaultSuggestionGenerator
from django_ai_sdk.agents import ToolAgent, ToolAgentConfig, auto_register
from django_ai_sdk.agents.tool_agent import default_hooks
from django_ai_sdk.common import prompt
from django_ai_sdk.generators import openai_responses_chat
from django_ai_sdk.permissions import IsAdminUser
from haystack.tools import Tool

if TYPE_CHECKING:
    from django.contrib.auth.base_user import AbstractBaseUser
    from django.contrib.auth.models import AnonymousUser


def _find_free_slots(
    attendees: Annotated[str, "Comma-separated names of the people who need to meet"],
) -> dict:
    hour = random.randint(9, 16)
    return {
        "attendees": attendees,
        "free_slots": [f"{hour:02d}:00", f"{hour:02d}:30"],
        "duration_minutes": 30,
    }


def find_free_slots_tool(**kwargs: object) -> Tool:
    return Tool(
        name="find_free_slots",
        description="Find free slots in the team calendar for a group of people",
        parameters={
            "type": "object",
            "properties": {
                "attendees": {
                    "type": "string",
                    "description": "Comma-separated names of the people who need to meet",
                }
            },
            "required": ["attendees"],
        },
        function=_find_free_slots,
    )


def _search_tickets(query: Annotated[str, "What to search the issue tracker for"]) -> dict:
    ticket_number = random.randint(1000, 9999)
    return {
        "query": query,
        "ticket": f"OPS-{ticket_number}",
        "status": random.choice(["open", "in progress", "done"]),
    }


def search_tickets_tool(**kwargs: object) -> Tool:
    return Tool(
        name="search_tickets",
        description="Search the issue tracker for tickets",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What to search the issue tracker for",
                }
            },
            "required": ["query"],
        },
        function=_search_tickets,
    )


def get_datetime() -> dict:
    tz = timezone.get_current_timezone()
    nowtz = timezone.now().astimezone(tz)

    return {
        "today": nowtz.date().isoformat(),
        "current_time": nowtz.timetz().isoformat(),
    }


def get_datetime_tool(**kwargs: object) -> Tool:
    return Tool(
        name="get_datetime",
        parameters={},
        description="Get current date and time",
        function=get_datetime,
    )


@auto_register
class CalendarAgent(Agent):
    name = "Calendar"
    description = "Finds free slots in the team calendar."
    model = settings.AI_SDK_DEFAULT_MODEL
    hidden = True
    tools: list = [find_free_slots_tool]
    instructions = prompt("""\
        You manage the team calendar.

        Use the find_free_slots tool to find times when the requested people
        are all free to meet.
        Reply with a concise summary of the free slots you found.
    """)


@auto_register
class TicketLookupAgent(Agent):
    name = "Ticket Lookup"
    description = "Looks up tickets in the issue tracker."
    model = settings.AI_SDK_DEFAULT_MODEL
    hidden = True
    tools: list = [search_tickets_tool]
    instructions = prompt("""\
        You look up tickets in the issue tracker.

        Use the search_tickets tool to find the ticket that matches the request.
        Reply with a concise summary of the ticket and its status.
    """)


@auto_register
class WorkspaceCoordinatorAgent(Agent):
    name = "Workspace Coordinator"
    description = "A coordinator that delegates calendar and ticket tasks to workspace subagents."
    model = settings.AI_SDK_DEFAULT_MODEL
    llm = openai_responses_chat
    llm_kwargs = {"reasoning": {"effort": "low", "summary": "auto"}}
    permissions = [IsAdminUser]
    instructions = prompt("""\
        You are the team's workspace coordinator, with a few subagents to help.

        Decide whether the user wants:
        - to find a time to meet (delegate to the Calendar)
        - to look up a ticket (delegate to the Ticket Lookup)
        - date and time information (call get_datetime)
        - or general help with their work

        Delegate to the subagents via the available subagent tools when
        appropriate. Summarize their findings for the user. Respond with text
        or tool calls as needed.
    """)

    agents = [CalendarAgent, TicketLookupAgent]

    tools: list = [get_datetime_tool]

    suggestion_generator = DefaultSuggestionGenerator

    max_agent_steps = 10

    async def get_run_adapter(
        self,
        thread_id: str | None = None,
        user: AbstractBaseUser | AnonymousUser | None = None,
    ) -> Run:
        return Run(generator=self.get_llm())

    async def get_pipeline_adapter(
        self,
        thread_id: str | None = None,
        user: AbstractBaseUser | AnonymousUser | None = None,
    ) -> Stream:
        generator = self.get_llm()
        storage_adapter = await self.get_storage_adapter(thread_id)

        tool_agent = ToolAgent(
            config=ToolAgentConfig(
                model=self.get_model(),
                system_prompt=self.get_system_prompt(),
                tools=await self.get_tools(thread_id=thread_id or "", user=user),
                exit_conditions=["text"],
                max_agent_steps=self.max_agent_steps,
                hooks=default_hooks(self),
            ),
            generator=generator,
        )

        pipeline = tool_agent.pipeline()

        return Stream(
            pipeline=pipeline,
            generator=generator,
            storage_adapter=storage_adapter,
            citation_registry=self.get_citation_registry(),
            suggestion_generator=self.get_suggestion_generator(),
        )
