from __future__ import annotations

from django.core.management.base import BaseCommand
from django.utils.module_loading import import_string
from django_ai_sdk.agents.models import AgentSettings
from django_ai_sdk.utils import resolve_setting

MODEL = resolve_setting("AI_SDK_DEFAULT_MODEL", "gpt-4o")

AGENTS = [
    {
        "name": "General Agent",
        "slug": "general",
        "system_prompt": (
            "You are a helpful, friendly agent. Answer questions clearly and concisely."
        ),
        "tools": ["get_today"],
        "suggestion_enabled": True,
        "title_generation": True,
    },
    {
        "name": "Research Agent",
        "slug": "research",
        "system_prompt": (
            "You are a research agent with access to the company's knowledge base. "
            "Ground your answers in the provided documents and cite your sources."
        ),
        "tools": ["get_today"],
        "memories": ["research-papers", "product-specifications"],
        "suggestion_enabled": True,
        "title_generation": True,
    },
    {
        "name": "Staff Agent",
        "slug": "staff",
        "system_prompt": (
            "You are an internal agent for staff members. "
            "You have access to legal documents and meeting notes."
        ),
        "tools": ["get_today"],
        "memories": ["legal-documents", "meeting-notes"],
        "suggestion_enabled": False,
        "title_generation": True,
    },
    {
        "name": "Disabled Agent",
        "slug": "disabled-example",
        "system_prompt": "This agent is intentionally disabled.",
        "suggestion_enabled": False,
        "title_generation": False,
        "active": False,
    },
]


class Command(BaseCommand):
    help = "Seed demo runtime agents"

    def handle(self, *args: object, **options: object) -> None:
        AgentSettings.objects.all().delete()
        self.stdout.write("Deleted existing runtime agents.")

        base_class = ""
        bases = resolve_setting("AI_SDK_RUNTIME_AGENT_BASES", [])
        if bases:
            try:
                cls = import_string(bases[0])
                base_class = f"{cls.__module__}.{cls.__qualname__}"
            except ImportError:
                base_class = ""

        for data in AGENTS:
            AgentSettings.objects.create(
                name=data["name"],
                slug=data["slug"],
                agent=base_class,
                model=MODEL,
                system_prompt=data.get("system_prompt", ""),
                tools=data.get("tools", []),
                integrations=data.get("integrations", []),
                memories=data.get("memories", []),
                suggestion_enabled=data.get("suggestion_enabled", False),
                title_generation=data.get("title_generation", True),
                file_upload=data.get("file_upload", False),
                active=data.get("active", True),
            )
            self.stdout.write(f"  Created: {data['name']}")

        self.stdout.write(self.style.SUCCESS(f"Created {len(AGENTS)} demo agents."))
