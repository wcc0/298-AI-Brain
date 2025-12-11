"""Tool definitions for multi-agent system."""
from .meeting_tools import MEETING_TOOLS
from .slack_tools import SLACK_TOOLS
from .search_tools import SEARCH_TOOLS

# All available tools for the orchestrator
ALL_TOOLS = MEETING_TOOLS + SLACK_TOOLS + SEARCH_TOOLS

__all__ = [
    "MEETING_TOOLS",
    "SLACK_TOOLS", 
    "SEARCH_TOOLS",
    "ALL_TOOLS",
]
