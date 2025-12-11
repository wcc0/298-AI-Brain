"""Slack router - Slack API endpoints using Bot Token.

Includes both live Slack API calls (for immediate actions) and cached
read-only endpoints backed by PostgreSQL (for the Slack tab and RAG).
"""
import json

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from backend.services.slack_service import get_slack_service
from backend.services.db_service import get_db_service

router = APIRouter(prefix="/api/slack", tags=["slack"])


class SendMessageRequest(BaseModel):
    """Request to send a Slack message."""
    channel: str
    message: str
    thread_ts: str | None = None


@router.get("/status")
async def get_status():
    """Get Slack connection status."""
    slack = get_slack_service()
    return await slack.health_check()


@router.get("/channels")
async def get_channels():
    """List Slack channels."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    channels = await slack.get_channels()
    return {"channels": [{"id": c["id"], "name": c["name"]} for c in channels]}


@router.get("/messages/{channel_id}")
async def get_messages(channel_id: str, limit: int = 50):
    """Get messages from a channel."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    messages = await slack.get_messages(channel_id, limit)
    return {
        "channel_id": channel_id,
        "messages": [slack.format_message_for_display(m) for m in messages],
    }


@router.post("/send")
async def send_message(request: SendMessageRequest):
    """Send a message to Slack."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    # Resolve channel name to ID if needed
    channels = await slack.get_channels()
    channel_id = request.channel
    
    for c in channels:
        if c["name"] == request.channel or c["name"] == request.channel.lstrip("#"):
            channel_id = c["id"]
            break
    
    result = await slack.send_message(channel_id, request.message, request.thread_ts)
    
    if result.get("ok"):
        return {"status": "sent", "ts": result.get("ts")}
    else:
        raise HTTPException(status_code=400, detail=result.get("error", "Send failed"))


@router.get("/thread/{channel_id}/{thread_ts}")
async def get_thread(channel_id: str, thread_ts: str):
    """Get replies in a thread."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    replies = await slack.get_thread_replies(channel_id, thread_ts)
    return {"replies": [slack.format_message_for_display(m) for m in replies]}


@router.post("/react/{channel_id}/{message_ts}")
async def add_reaction(channel_id: str, message_ts: str, emoji: str = Query(...)):
    """Add reaction to a message."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    result = await slack.add_reaction(channel_id, message_ts, emoji)
    return result


@router.get("/users")
async def get_users():
    """List all users in the workspace."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    users = await slack.get_users()
    return {
        "users": [
            {"id": u.get("id"), "name": u.get("name"), "real_name": u.get("real_name")}
            for u in users if not u.get("is_bot")
        ]
    }


@router.get("/channel/{channel_id}/info")
async def get_channel_info(channel_id: str):
    """Get detailed info about a channel."""
    slack = get_slack_service()
    
    if not slack.is_connected:
        raise HTTPException(status_code=401, detail="Slack not connected")
    
    info = await slack.get_channel_info(channel_id)
    if info:
        return {
            "id": info.get("id"),
            "name": info.get("name"),
            "topic": info.get("topic", {}).get("value", ""),
            "purpose": info.get("purpose", {}).get("value", ""),
            "member_count": info.get("num_members", 0),
            "is_private": info.get("is_private", False),
        }
    raise HTTPException(status_code=404, detail="Channel not found")


@router.get("/cache/channels")
async def get_cached_channels():
    """List Slack channels from the local cache (PostgreSQL).

    This endpoint does not require a live Slack connection and is used
    by the Slack tab to render the workspace view.
    """
    db = get_db_service()
    channels = await db.get_slack_channels()
    return {"channels": channels}


@router.get("/cache/channels/{channel_id}/messages")
async def get_cached_channel_messages(channel_id: str, limit: int = 200):
    """Get cached messages for a channel from PostgreSQL."""
    db = get_db_service()
    rows = await db.get_slack_messages_for_channel(channel_id, limit)

    def _parse_reactions(val):
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except Exception:
                return []
        if not isinstance(val, list):
            return []
        # Slack API reactions have shape {name, count, users?}
        out = []
        for r in val:
            if not isinstance(r, dict):
                continue
            name = r.get("name") or "reaction"
            count = r.get("count")
            if count is None and isinstance(r.get("users"), list):
                count = len(r["users"])
            if count is None:
                count = 1
            out.append({"name": name, "count": int(count)})
        return out

    def _parse_files(val):
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except Exception:
                return []
        if not isinstance(val, list):
            return []
        out = []
        for f in val:
            if not isinstance(f, dict):
                continue
            out.append(
                {
                    "id": f.get("id"),
                    "name": f.get("name"),
                    "title": f.get("title"),
                }
            )
        return out

    messages = [
        {
            "channel_id": m.get("channel_id"),
            "message_ts": m.get("message_ts"),
            "user_id": m.get("user_id"),
            "text": m.get("text") or "",
            "thread_ts": m.get("thread_ts"),
            "is_deleted": m.get("is_deleted"),
            "edited_at": m.get("edited_at"),
            "reactions": _parse_reactions(m.get("reactions")),
            "files": _parse_files(m.get("files")),
            "created_at": m.get("created_at"),
            "updated_at": m.get("updated_at"),
        }
        for m in rows
    ]

    return {"channel_id": channel_id, "messages": messages}


@router.get("/cache/channels/{channel_id}/threads/{thread_ts}")
async def get_cached_thread(channel_id: str, thread_ts: str):
    """Get cached messages belonging to a specific thread."""
    db = get_db_service()
    messages = await db.get_slack_thread_messages(channel_id, thread_ts)
    return {"channel_id": channel_id, "thread_ts": thread_ts, "messages": messages}


@router.get("/sync-state")
async def get_sync_state():
    """Return the last-known Slack sync state recorded by the DAG.

    This reads the "slack_sync_state" entry from the settings table.
    """
    db = get_db_service()
    state = await db.get_setting("slack_sync_state")
    # Older writes or some drivers may return a JSON string here; normalize to
    # a dict so the frontend always sees an object.
    if isinstance(state, str):
        try:
            state = json.loads(state)
        except Exception:
            state = {}
    return state or {}
