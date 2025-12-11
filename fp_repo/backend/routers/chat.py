"""Chat router - Master chatbot endpoint."""
import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.models.message import ChatRequest, ChatResponse
from backend.agents.langgraph_orchestrator import get_orchestrator
from backend.services.db_service import get_db_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


class RenameConversationRequest(BaseModel):
    title: str


@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """
    Send a message to the master chatbot.
    The orchestrator will route to appropriate agents.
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
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/conversations")
async def list_conversations(limit: int = 50):
    db = get_db_service()
    items = await db.get_chat_conversations(limit)
    return [
        {
            "id": c["conversation_id"],
            "title": c.get("title") or "New chat",
            "createdAt": c.get("created_at").isoformat() if c.get("created_at") else None,
            "updatedAt": c.get("updated_at").isoformat() if c.get("updated_at") else None,
            "lastMessageSnippet": c.get("last_message_snippet") or "",
        }
        for c in items
    ]


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, limit: int = 200):
    db = get_db_service()
    rows = await db.get_chat_messages(conversation_id, limit)
    return [
        {
            "role": r.get("role"),
            "content": r.get("content"),
            # tool_calls and sources are stored as JSONB in Postgres. Some
            # deployments store pre-encoded JSON strings, so we normalize them
            # back into Python lists before returning to the frontend.
            "toolCalls": (
                json.loads(r["tool_calls"]) if isinstance(r.get("tool_calls"), str) else r.get("tool_calls") or []
            ),
            "sources": (
                json.loads(r["sources"]) if isinstance(r.get("sources"), str) else r.get("sources") or []
            ),
            "createdAt": r.get("created_at").isoformat() if r.get("created_at") else None,
        }
        for r in rows
    ]


@router.post("/conversations/{conversation_id}/rename")
async def rename_conversation(conversation_id: str, body: RenameConversationRequest):
    db = get_db_service()
    await db.rename_chat_conversation(conversation_id, body.title.strip())
    return {"status": "renamed", "conversation_id": conversation_id}


@router.delete("/{conversation_id}")
async def clear_conversation(conversation_id: str):
    """Clear a conversation's history."""
    orchestrator = get_orchestrator()
    orchestrator.clear_conversation(conversation_id)
    db = get_db_service()
    await db.delete_chat_conversation(conversation_id)
    return {"status": "cleared", "conversation_id": conversation_id}
