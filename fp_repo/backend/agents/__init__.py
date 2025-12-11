"""Multi-agent system for AI Workforce Assistant."""

# Use lazy imports to avoid circular dependencies and heavy imports at startup


def get_orchestrator():
    """Get the LangGraph orchestrator instance."""
    from .langgraph_orchestrator import get_orchestrator as _get_orchestrator
    return _get_orchestrator()


__all__ = [
    "get_orchestrator",
]
