"""Slack service used only by the Slack sync DAG.

This is a lightweight copy of the main SlackService with only the methods
needed by the DAG:

- health_check
- get_channels
- get_messages

It avoids importing `backend.services` so that Airflow DAGs do not pull in
embedding or LLM dependencies.
"""

from __future__ import annotations

from typing import Any

import httpx

from backend.config import settings


class SlackDagService:
    """Minimal Slack client for DAG ingestion."""

    BASE_URL = "https://slack.com/api"

    def __init__(self) -> None:
        self._bot_token: str | None = settings.SLACK_BOT_TOKEN or None

    @property
    def is_connected(self) -> bool:
        return bool(self._bot_token)

    async def _api_call(self, method: str, endpoint: str, **kwargs: Any) -> dict:
        if not self._bot_token:
            return {"ok": False, "error": "not_connected"}

        headers = {
            "Authorization": f"Bearer {self._bot_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient() as client:
            if method == "GET":
                resp = await client.get(
                    f"{self.BASE_URL}/{endpoint}",
                    headers=headers,
                    params=kwargs.get("params", {}),
                )
            else:
                resp = await client.post(
                    f"{self.BASE_URL}/{endpoint}",
                    headers=headers,
                    json=kwargs.get("json", {}),
                )

        return resp.json()

    async def health_check(self) -> dict:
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

    async def get_channels(self, types: str = "public_channel,private_channel") -> list[dict]:
        result = await self._api_call(
            "GET",
            "conversations.list",
            params={"types": types, "limit": 200},
        )
        return result.get("channels", []) if result.get("ok") else []

    async def get_messages(
        self,
        channel_id: str,
        limit: int = 100,
        oldest: str | None = None,
        latest: str | None = None,
    ) -> list[dict]:
        params: dict[str, Any] = {"channel": channel_id, "limit": limit}
        if oldest is not None:
            params["oldest"] = oldest
        if latest is not None:
            params["latest"] = latest

        result = await self._api_call("GET", "conversations.history", params=params)
        return result.get("messages", []) if result.get("ok") else []


_slack_service: SlackDagService | None = None


def get_slack_service() -> SlackDagService:
    global _slack_service
    if _slack_service is None:
        _slack_service = SlackDagService()
    return _slack_service
