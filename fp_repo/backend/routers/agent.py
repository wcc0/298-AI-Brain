"""Central agent capability router."""

from fastapi import APIRouter, HTTPException

from backend.agents.langgraph_orchestrator import get_orchestrator
from backend.models.message import ChatRequest, ChatResponse
from backend.services.agent_registry import get_agent_registry

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.get("/capabilities")
async def get_capabilities():
    """Return frontend-facing capability metadata for the central agent."""
    registry = get_agent_registry()
    return registry.get_status()


@router.post("/chat", response_model=ChatResponse)
async def central_agent_chat(request: ChatRequest) -> ChatResponse:
    """Primary central-agent chat endpoint.

    This mirrors /api/chat while making the new architecture explicit for the
    frontend refactor.
    """
    orchestrator = get_orchestrator()

    try:
        result = await orchestrator.chat(
            message=request.message,
            conversation_id=request.conversation_id,
        )
        return ChatResponse(
            response=result["response"],
            tool_calls=result.get("tool_calls", []),
            sources=result.get("sources", []),
            conversation_id=result["conversation_id"],
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc