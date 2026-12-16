from __future__ import annotations

import os
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django_ai_sdk.agents.models import AgentSettings
from django_ai_sdk.conversation.models import Message, Thread
from django_ai_sdk.workflows.models import StepRun, Workflow, WorkflowRun

BASE = "studio.agents.runtime.DefaultRuntimeAgent"
MODEL = "openai/gpt-oss-120b"

AGENTS = [
    {
        "name": "Support Agent",
        "slug": "support",
        "system_prompt": (
            "You answer customer questions for Fernhill, a project planning app. "
            "Ground every answer in the help center and cite it."
        ),
        "tools": ["get_today", "get_memory_files", "get_memory_file"],
        "integrations": ["linear"],
        "file_upload": True,
        "vision": True,
    },
    {
        "name": "Ops Agent",
        "slug": "ops",
        "system_prompt": "You triage bug reports and file them in Linear for the right team.",
        "tools": ["get_today"],
        "integrations": ["linear", "weather"],
    },
    {
        "name": "Release Writer",
        "slug": "release-writer",
        "system_prompt": "You turn merged changes into short, friendly release notes.",
        "tools": ["get_today"],
    },
    {
        "name": "Research Agent",
        "slug": "research",
        "system_prompt": "You read support tickets and find the patterns behind them.",
        "tools": ["get_today", "get_memory_files"],
        "file_upload": True,
    },
]

POLICY = (
    "Customers who are charged twice for the same period get the duplicate charge "
    "refunded in full within 5 business days."
)
LIMIT = "Support agents can approve refunds up to €500 without a manager."

REFUND_ANSWER = f"""I checked the help center. This is covered by the billing policy:

{POLICY} {LIMIT}

| Item | Value |
| --- | --- |
| Plan | Team, monthly |
| Duplicate charge | €42.00 on 3 March |
| Refund route | Original card |
| Approval needed | No, under €500 |

**Draft reply**

Hi Maya, thanks for flagging this. You were charged twice for March, and that's on us. \
I've refunded the duplicate €42.00 to your card. You'll see it within 5 business days. \
Sorry for the trouble!"""

BUG_ANSWER = """Filed as **FERN-482** for the Mobile team with priority *High*.

- **What happens:** tasks edited offline on iOS revert after the app syncs.
- **Seen by:** 3 customers this week, all on iOS 19.
- **Next step:** Mobile picks it up in Thursday's triage.

I linked the three tickets to the issue so the team has the full history."""

CHURN_ANSWER = """Across the 214 cancellations in October, four reasons cover most of them:

1. **Price** (38%): mostly small teams moving from Team to Free.
2. **Missing Gantt export** (21%): asked for in 45 exit surveys.
3. **Switched tools** (17%): usually after a company merger.
4. **Onboarding** (11%): teams that never invited a second member.

The Gantt export is the biggest reason you can fix with the product."""


def build_source(key: str, number: int, title: str, content: str) -> dict[str, Any]:
    return {
        "key": key,
        "number": number,
        "title": title,
        "kind": "document",
        "content": content,
        "url": None,
        "cited": True,
    }


def build_citation(content: str, quote: str, key: str) -> dict[str, Any]:
    start = content.index(quote)
    return {
        "start": start,
        "end": start + len(quote),
        "quote": quote,
        "evidence": [{"key": key, "text": quote}],
    }


def build_tool_call(name: str, arguments: dict[str, Any], result: Any) -> dict[str, Any]:
    call_id = f"fc_{uuid.uuid4().hex}"
    return {
        "id": call_id,
        "name": name,
        "arguments": arguments,
        "result": {
            "result": result,
            "origin": {"tool_name": name, "arguments": arguments, "id": call_id, "extra": {}},
            "error": False,
        },
    }


def build_user_message(text: str) -> dict[str, Any]:
    return {"role": "user", "content": text}


def build_assistant_message(
    text: str,
    reasoning: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    sources: list[dict[str, Any]] | None = None,
    ms: int = 2400,
) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": text,
        "reasoning": reasoning,
        "tool_calls": tools or [],
        "sources": sources or [],
        "model": MODEL,
        "finish_reason": "stop",
        "processing_time_ms": ms,
    }


def build_refund_thread() -> list[dict[str, Any]]:
    citations = {
        "sources": [
            build_source("billing", 1, "Billing and refunds", POLICY),
            build_source("limits", 2, "Refund approval limits", LIMIT),
        ],
        "citations": [
            build_citation(REFUND_ANSWER, POLICY, "billing"),
            build_citation(REFUND_ANSWER, LIMIT, "limits"),
        ],
    }
    search = build_tool_call(
        "search_help_center",
        {"query": "refund duplicate charge"},
        "Billing and refunds\nRefund approval limits",
    )
    return [
        build_user_message(
            "Maya from Brightside Studio says her team was charged twice for March. "
            "Can you check our refund policy and draft a reply?"
        ),
        build_assistant_message(
            REFUND_ANSWER,
            reasoning=(
                "Look up the refund policy for duplicate charges first, then check "
                "whether this amount needs a manager before drafting the reply."
            ),
            tools=[search, build_tool_call("artifact_citations_artifact", {}, citations)],
            ms=3100,
        ),
        build_user_message("Great. Can you make the reply a little shorter?"),
        build_assistant_message(
            "Hi Maya, you were charged twice for March, sorry about that. I've refunded "
            "the extra €42.00 to your card; it arrives within 5 business days.",
            ms=900,
        ),
    ]


def build_bug_thread() -> list[dict[str, Any]]:
    issue = {
        "identifier": "FERN-482",
        "title": "Offline edits on iOS revert after sync",
        "team": "Mobile",
        "priority": "High",
        "url": "https://linear.app/fernhill/issue/FERN-482",
    }
    return [
        build_user_message(
            "Three customers say tasks they edit offline on iPhone go back to the old "
            "version after syncing. Can you file this?"
        ),
        build_assistant_message(
            BUG_ANSWER,
            reasoning="Same symptom in three tickets, all iOS. File one issue for Mobile.",
            tools=[
                build_tool_call(
                    "linear_create_issue",
                    {"title": issue["title"], "team": "Mobile", "priority": 2},
                    issue,
                )
            ],
            ms=2700,
        ),
    ]


THREADS: list[tuple[str, str, Any, int]] = [
    ("🧾 Refund for a double charge", "support", build_refund_thread, 0),
    ("🐞 Offline edits revert on iOS", "ops", build_bug_thread, 1),
    (
        "📊 Churn reasons in October",
        "research",
        lambda: [
            build_user_message("Why did customers cancel in October?"),
            build_assistant_message(CHURN_ANSWER),
        ],
        2,
    ),
    (
        "📝 Release notes for 4.2",
        "release-writer",
        lambda: [
            build_user_message(
                "Write release notes for 4.2: recurring tasks, faster search, dark mode."
            ),
            build_assistant_message(
                "**Fernhill 4.2**\n\n- **Recurring tasks.** Set a task to repeat every day, "
                "week or month.\n- **Faster search.** Results now appear as you type.\n"
                "- **Dark mode.** Follows your system setting."
            ),
        ],
        3,
    ),
    (
        "📅 On-call rota for next week",
        "ops",
        lambda: [
            build_user_message("Who is on call next week?"),
            build_assistant_message(
                "Priya covers Monday to Wednesday and Tom covers Thursday to Sunday."
            ),
        ],
        5,
    ),
    (
        "✉️ Welcome email for new teams",
        "support",
        lambda: [
            build_user_message("Draft a welcome email for teams that just signed up."),
            build_assistant_message(
                "**Subject:** Welcome to Fernhill\n\nHi there, your workspace is ready. "
                "Start by inviting one teammate: teams that plan together in week one "
                "stick around."
            ),
        ],
        6,
    ),
]

REFUND_FLOW = {
    "version": 1,
    "name": "refund-customer",
    "input_fields": {
        "ticket": {"type": "str", "description": "Ticket number", "required": True},
    },
    "steps": [
        {"type": "agent", "name": "triage-agent", "requires": [], "history": ["ticket"]},
        {
            "type": "approval",
            "name": "send-refund",
            "requires": ["triage-agent"],
            "on_error": "stop",
            "config": {
                "prompt": "Refund €42.00 to order #1048, please verify",
                "timeout_seconds": 172800,
            },
        },
        {"type": "agent", "name": "notify-customer", "requires": ["send-refund"]},
    ],
    "listeners": [],
    "triggers": [{"name": "new-ticket", "kind": "event", "enabled": True}],
}

DIGEST_FLOW = {
    "version": 1,
    "name": "weekly-support-digest",
    "input_fields": {},
    "steps": [
        {"type": "agent", "name": "collect-tickets", "requires": []},
        {"type": "agent", "name": "write-digest", "requires": ["collect-tickets"]},
    ],
    "listeners": [],
    "triggers": [{"name": "monday", "kind": "cron", "cron": "0 8 * * 1", "enabled": True}],
}


class Command(BaseCommand):
    help = "Load the fictional Fernhill help desk used for README screenshots"

    def handle(self, *args: object, **options: object) -> None:
        if Path(settings.DATABASES["default"]["NAME"]).name == "db.sqlite3":
            raise CommandError("Set SQLITE_PATH to a separate database, such as showcase.sqlite3.")
        password = os.environ.get("SHOWCASE_PASSWORD")
        if not password:
            raise CommandError("Set SHOWCASE_PASSWORD to the password for the demo login.")
        with transaction.atomic():
            self.load_showcase(password)

    def load_showcase(self, password: str) -> None:
        User = get_user_model()
        user, _ = User.objects.update_or_create(
            email="alex@fernhill.example",
            defaults={
                "first_name": "Alex",
                "last_name": "Rivera",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        user.set_password(password)
        user.save()
        robot, _ = User.objects.get_or_create(
            email="automation@fernhill.example", defaults={"first_name": "Automation"}
        )

        agents = {}
        for data in AGENTS:
            agent, _ = AgentSettings.objects.update_or_create(
                slug=data["slug"],
                defaults={
                    "model": MODEL,
                    "agent": BASE,
                    "is_public": True,
                    "active": True,
                    "suggestion_enabled": True,
                    "title_generation": True,
                    **data,
                },
            )
            agents[data["slug"]] = agent

        now = timezone.now()
        Thread.objects.filter(user=user).delete()
        for title, slug, build, days_ago in THREADS:
            agent = agents[slug]
            at = now - timedelta(days=days_ago, hours=1)
            thread = Thread.objects.create(
                user=user,
                title=title,
                created_at=at,
                metadata={
                    "agent_id": str(agent.id),
                    "model": MODEL,
                    "agent_name": agent.name,
                    "agent_class": "DefaultRuntimeAgent",
                    "created_via": "create_thread",
                },
            )
            for i, result in enumerate(build()):
                sent = at + timedelta(minutes=2 * i)
                result = {
                    "id": str(uuid.uuid4()),
                    "reasoning": None,
                    "attachments": [],
                    "tool_calls": [],
                    "sources": [],
                    "model": "",
                    "finish_reason": "",
                    "errors": [],
                    "metadata": {},
                    "processing_time_ms": 0,
                    "started_at": sent.timestamp(),
                    "completed_at": sent.timestamp() + 3,
                    **result,
                }
                Message.objects.create(thread=thread, result=result, created_at=sent)
            Thread.objects.filter(pk=thread.pk).update(updated_at=at + timedelta(minutes=10))

        WorkflowRun.objects.filter(
            workflow_key__in=["refund-customer", "weekly-support-digest"]
        ).delete()
        refund, _ = Workflow.objects.update_or_create(
            slug="refund-customer",
            defaults={"name": "refund-customer", "definition": REFUND_FLOW, "created_by": robot},
        )
        Workflow.objects.update_or_create(
            slug="weekly-support-digest",
            defaults={
                "name": "weekly-support-digest",
                "definition": DIGEST_FLOW,
                "created_by": robot,
            },
        )
        run = WorkflowRun.objects.create(
            workflow=refund,
            status="running",
            workflow_definition=REFUND_FLOW,
            workflow_key="refund-customer",
            trigger="event:new-ticket",
            inputs={"ticket": "#1048"},
            outputs={"triage-agent": "Duplicate charge of €42.00 confirmed for order #1048."},
            user=robot,
            attempt=1,
            started_at=now - timedelta(minutes=4),
            heartbeat_at=now - timedelta(minutes=3),
        )
        steps = [
            (
                "triage-agent",
                "completed",
                "Duplicate charge of €42.00 confirmed for order #1048.",
                4,
                3,
            ),
            ("send-refund", "waiting", None, 3, None),
            ("notify-customer", "pending", None, None, None),
        ]
        for sequence, (name, status, output, started, done) in enumerate(steps):
            StepRun.objects.create(
                run=run,
                sequence=sequence,
                step_name=name,
                status=status,
                output=output,
                detail=REFUND_FLOW["steps"][1]["config"]["prompt"] if status == "waiting" else "",
                started_at=now - timedelta(minutes=started) if started else None,
                completed_at=now - timedelta(minutes=done) if done else None,
            )

        self.stdout.write(
            self.style.SUCCESS(f"Loaded the Fernhill showcase. Log in as {user.email}.")
        )
