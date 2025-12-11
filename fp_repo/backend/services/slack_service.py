"""
Slack Service - Handle all Slack API interactions.
Supports OAuth, reading/writing messages, reactions, and threads.
"""
from __future__ import annotations

import httpx
from typing import Any
from functools import lru_cache
from datetime import datetime

from backend.config import settings


class SlackService:
    """Service for Slack API interactions."""
    
    BASE_URL = "https://slack.com/api"
    
    def __init__(self):
        self.client_id = settings.SLACK_CLIENT_ID
        self.client_secret = settings.SLACK_CLIENT_SECRET
        self.redirect_uri = settings.SLACK_REDIRECT_URI
        self._bot_token: str | None = settings.SLACK_BOT_TOKEN or None
        self._workspace_info: dict | None = None
    
    @property
    def is_connected(self) -> bool:
        """Check if we have a valid bot token."""
        return bool(self._bot_token)
    
    def set_bot_token(self, token: str):
        """Set the bot token after OAuth."""
        self._bot_token = token
    
    def get_oauth_url(self, state: str) -> str:
        """
        Generate Slack OAuth authorization URL.
        
        Args:
            state: Random state string for CSRF protection
            
        Returns:
            OAuth authorization URL
        """
        scopes = [
            "channels:read",
            "channels:history",
            "chat:write",
            "reactions:read",
            "reactions:write",
            "users:read",
            "groups:read",
            "groups:history",
            "im:read",
            "im:history",
        ]
        scope_str = ",".join(scopes)
        
        return (
            f"https://slack.com/oauth/v2/authorize"
            f"?client_id={self.client_id}"
            f"&scope={scope_str}"
            f"&redirect_uri={self.redirect_uri}"
            f"&state={state}"
        )
    
    async def exchange_code(self, code: str) -> dict:
        """
        Exchange OAuth code for access token.
        
        Args:
            code: OAuth code from callback
            
        Returns:
            Token response with access_token and team info
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.BASE_URL}/oauth.v2.access",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                }
            )
            data = response.json()
            
            if data.get("ok"):
                self._bot_token = data.get("access_token")
                self._workspace_info = data.get("team", {})
            
            return data
    
    async def _api_call(
        self, method: str, endpoint: str, **kwargs
    ) -> dict:
        """Make authenticated API call to Slack."""
        if not self._bot_token:
            return {"ok": False, "error": "not_connected"}
        
        headers = {
            "Authorization": f"Bearer {self._bot_token}",
            "Content-Type": "application/json",
        }
        
        async with httpx.AsyncClient() as client:
            if method == "GET":
                response = await client.get(
                    f"{self.BASE_URL}/{endpoint}",
                    headers=headers,
                    params=kwargs.get("params", {}),
                )
            else:
                response = await client.post(
                    f"{self.BASE_URL}/{endpoint}",
                    headers=headers,
                    json=kwargs.get("json", {}),
                )
            
            return response.json()
    
    # ============ Read Operations ============
    
    async def get_channels(self, types: str = "public_channel,private_channel") -> list[dict]:
        """Get list of channels."""
        result = await self._api_call(
            "GET",
            "conversations.list",
            params={"types": types, "limit": 200}
        )
        return result.get("channels", []) if result.get("ok") else []
    
    async def get_channel_info(self, channel_id: str) -> dict | None:
        """Get info about a specific channel."""
        result = await self._api_call(
            "GET",
            "conversations.info",
            params={"channel": channel_id}
        )
        return result.get("channel") if result.get("ok") else None
    
    async def get_messages(
        self,
        channel_id: str,
        limit: int = 100,
        oldest: str | None = None,
        latest: str | None = None,
    ) -> list[dict]:
        """
        Get messages from a channel.
        
        Args:
            channel_id: Channel ID
            limit: Max messages to retrieve
            oldest: Unix timestamp string for oldest message
            latest: Unix timestamp string for newest message
            
        Returns:
            List of message dicts
        """
        params = {"channel": channel_id, "limit": limit}
        if oldest:
            params["oldest"] = oldest
        if latest:
            params["latest"] = latest
        
        result = await self._api_call("GET", "conversations.history", params=params)
        return result.get("messages", []) if result.get("ok") else []
    
    async def get_thread_replies(
        self, channel_id: str, thread_ts: str
    ) -> list[dict]:
        """Get replies in a thread."""
        result = await self._api_call(
            "GET",
            "conversations.replies",
            params={"channel": channel_id, "ts": thread_ts}
        )
        return result.get("messages", []) if result.get("ok") else []
    
    async def get_reactions(self, channel_id: str, timestamp: str) -> list[dict]:
        """Get reactions on a message."""
        result = await self._api_call(
            "GET",
            "reactions.get",
            params={"channel": channel_id, "timestamp": timestamp}
        )
        if result.get("ok"):
            return result.get("message", {}).get("reactions", [])
        return []
    
    async def get_users(self) -> list[dict]:
        """Get list of workspace users."""
        result = await self._api_call("GET", "users.list")
        return result.get("members", []) if result.get("ok") else []
    
    async def get_user_info(self, user_id: str) -> dict | None:
        """Get info about a specific user."""
        result = await self._api_call(
            "GET",
            "users.info",
            params={"user": user_id}
        )
        return result.get("user") if result.get("ok") else None
    
    # ============ Write Operations ============
    
    async def send_message(
        self,
        channel_id: str,
        text: str,
        thread_ts: str | None = None,
        blocks: list[dict] | None = None,
    ) -> dict:
        """
        Send a message to a channel.
        
        Args:
            channel_id: Channel to send to
            text: Message text
            thread_ts: Optional thread timestamp to reply to
            blocks: Optional Block Kit blocks
            
        Returns:
            Response with message timestamp
        """
        payload = {
            "channel": channel_id,
            "text": text,
        }
        if thread_ts:
            payload["thread_ts"] = thread_ts
        if blocks:
            payload["blocks"] = blocks
        
        return await self._api_call("POST", "chat.postMessage", json=payload)
    
    async def add_reaction(
        self, channel_id: str, timestamp: str, emoji: str
    ) -> dict:
        """Add a reaction to a message."""
        return await self._api_call(
            "POST",
            "reactions.add",
            json={
                "channel": channel_id,
                "timestamp": timestamp,
                "name": emoji,
            }
        )
    
    async def remove_reaction(
        self, channel_id: str, timestamp: str, emoji: str
    ) -> dict:
        """Remove a reaction from a message."""
        return await self._api_call(
            "POST",
            "reactions.remove",
            json={
                "channel": channel_id,
                "timestamp": timestamp,
                "name": emoji,
            }
        )
    
    # ============ Utilities ============
    
    async def health_check(self) -> dict:
        """Check Slack connection status."""
        if not self.is_connected:
            return {
                "status": "not_connected",
                "has_bot_token": False,
                "message": "Set SLACK_BOT_TOKEN in .env",
            }
        
        result = await self._api_call("GET", "auth.test")
        if result.get("ok"):
            return {
                "status": "connected",
                "has_bot_token": True,
                "workspace": result.get("team"),
                "bot_user": result.get("user"),
                "bot_id": result.get("bot_id"),
            }
        return {
            "status": "error",
            "has_bot_token": True,
            "error": result.get("error"),
        }
    
    def format_message_for_display(self, message: dict) -> dict:
        """Format a Slack message for display."""
        return {
            "ts": message.get("ts"),
            "user": message.get("user"),
            "text": message.get("text", ""),
            "thread_ts": message.get("thread_ts"),
            "reply_count": message.get("reply_count", 0),
            "reactions": message.get("reactions", []),
            "timestamp": datetime.fromtimestamp(
                float(message.get("ts", 0))
            ).isoformat() if message.get("ts") else None,
        }


_slack_service: SlackService | None = None


def get_slack_service() -> SlackService:
    """Get or create Slack service instance.
    
    Note: We don't use lru_cache here because settings may change
    at runtime (e.g., after OAuth completes and sets bot token).
    """
    global _slack_service
    if _slack_service is None:
        _slack_service = SlackService()
    return _slack_service


def reset_slack_service():
    """Reset the Slack service (e.g., after config changes)."""
    global _slack_service
    _slack_service = None
