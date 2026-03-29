"""Central registry for agent capabilities exposed to the frontend."""

from __future__ import annotations

from functools import lru_cache

from backend.agents.coding_agent import CodingAgent
from backend.config import settings


class AgentRegistry:
    """Describe available and planned agent capabilities.

    This is the frontend-facing contract for the refactor toward a single
    central agent orchestrating multiple specialist backends.
    """

    def __init__(self) -> None:
        self._coding_agent = CodingAgent()

    def get_capabilities(self) -> list[dict]:
        return [
            {
                "key": "central_orchestrator",
                "name": "Central Agent",
                "description": (
                    "Primary chat orchestration layer that can route between meetings, "
                    "Slack, retrieval, and future specialized model APIs."
                ),
                "status": "ready",
                "channels": ["chat"],
                "dependencies": ["openai_compatible_llm"],
                "model": settings.OPENAI_MODEL,
                "ready_for_frontend": True,
            },
            {
                "key": "meeting_summarizer",
                "name": "Meeting Summarizer",
                "description": "Meeting summarization capability behind the central agent.",
                "status": "model-ready",
                "channels": ["meetings", "chat"],
                "dependencies": ["ollama", settings.OLLAMA_SUMMARIZER_MODEL],
                "model": settings.OLLAMA_SUMMARIZER_MODEL,
                "ready_for_frontend": True,
            },
            {
                "key": "action_item_extractor",
                "name": "Action Item Extractor",
                "description": "Structured action-item extraction behind the central agent.",
                "status": "model-ready",
                "channels": ["meetings", "chat"],
                "dependencies": ["ollama", settings.OLLAMA_ACTION_ITEMS_MODEL],
                "model": settings.OLLAMA_ACTION_ITEMS_MODEL,
                "ready_for_frontend": True,
            },
            {
                "key": "slack_workspace",
                "name": "Slack Workspace Agent",
                "description": "Slack read/write/search capability exposed through the central agent.",
                "status": "ready",
                "channels": ["slack", "chat"],
                "dependencies": ["slack_bot_token", "postgres"],
                "ready_for_frontend": True,
            },
            {
                "key": "retrieval",
                "name": "Retrieval Agent",
                "description": "Semantic retrieval over meetings and cached Slack data.",
                "status": "ready",
                "channels": ["chat", "meetings", "slack"],
                "dependencies": ["postgres", settings.EMBEDDING_MODEL],
                "model": settings.EMBEDDING_MODEL,
                "ready_for_frontend": True,
            },
            self._coding_agent.capability_descriptor(),
        ]

    def get_status(self) -> dict:
        return {
            "architecture": "central-agent",
            "primary_entrypoint": "/api/chat",
            "capabilities": self.get_capabilities(),
        }


@lru_cache()
def get_agent_registry() -> AgentRegistry:
    return AgentRegistry()