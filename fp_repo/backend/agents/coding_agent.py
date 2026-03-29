"""Scaffold for a future coding-focused agent.

This agent is intentionally non-operative for now. It exposes metadata and a
placeholder execution path so the frontend and central capability registry can
surface it as a planned integration.
"""

from __future__ import annotations


class CodingAgent:
    """Placeholder agent for repository search, code diagnosis, and fixes."""

    NAME = "coding_agent"
    DISPLAY_NAME = "Coding Agent"
    DESCRIPTION = (
        "Planned agent for repository search, GitHub code lookup, patch planning, "
        "and code-fix workflows similar to an IDE copilot experience."
    )

    def capability_descriptor(self) -> dict:
        return {
            "key": self.NAME,
            "name": self.DISPLAY_NAME,
            "description": self.DESCRIPTION,
            "status": "planned",
            "channels": ["chat"],
            "dependencies": ["github_api_or_repo_access", "patch_execution", "evaluation_loop"],
            "ready_for_frontend": False,
        }

    async def handle(self, prompt: str, context: dict | None = None) -> dict:
        return {
            "status": "not_implemented",
            "agent": self.NAME,
            "message": (
                "Coding agent scaffolding is in place, but code-search and repair "
                "execution has not been implemented yet."
            ),
            "prompt": prompt,
            "context": context or {},
        }