"""Slack Agent - Handles Slack API interactions via LLM decisions."""
from backend.services.llm_service import get_llm_service
from backend.services.slack_service import get_slack_service


class SlackAgent:
    """Agent for Slack operations."""
    
    def __init__(self):
        # Use main LLM service (OpenAI gpt-5-nano by default) for message composition
        self.llm = get_llm_service()
        self.slack = get_slack_service()
        self._channel_cache: dict[str, str] = {}
    
    async def send_message(
        self, channel: str, message: str, thread_ts: str | None = None
    ) -> dict:
        """Send a message to Slack."""
        channel_id = await self._resolve_channel(channel)
        if not channel_id:
            return {"ok": False, "error": f"Channel '{channel}' not found"}
        
        return await self.slack.send_message(channel_id, message, thread_ts)
    
    async def get_messages(self, channel: str, limit: int = 20) -> list[dict]:
        """Get messages from a channel."""
        channel_id = await self._resolve_channel(channel)
        if not channel_id:
            return []
        
        messages = await self.slack.get_messages(channel_id, limit)
        return [self.slack.format_message_for_display(m) for m in messages]
    
    async def get_channels(self) -> list[dict]:
        """List all channels."""
        channels = await self.slack.get_channels()
        return [{"id": c["id"], "name": c["name"]} for c in channels]
    
    async def add_reaction(self, channel: str, message_ts: str, emoji: str) -> dict:
        """Add reaction to a message."""
        channel_id = await self._resolve_channel(channel)
        if not channel_id:
            return {"ok": False, "error": f"Channel '{channel}' not found"}
        
        return await self.slack.add_reaction(channel_id, message_ts, emoji)
    
    async def get_thread(self, channel: str, thread_ts: str) -> list[dict]:
        """Get thread replies."""
        channel_id = await self._resolve_channel(channel)
        if not channel_id:
            return []
        
        replies = await self.slack.get_thread_replies(channel_id, thread_ts)
        return [self.slack.format_message_for_display(m) for m in replies]
    
    async def compose_message(self, intent: str, context: str) -> str:
        """Use LLM to compose a professional message."""
        system_prompt = (
            "You are an assistant that writes concise, professional Slack messages. "
            "Follow standard Slack tone: friendly, clear, and actionable."
        )
        prompt = f"Intent: {intent}\n\nContext:\n{context}\n\nWrite a single Slack message the user can send."
        return await self.llm.generate(
            prompt=prompt,
            model_key="main",
            system=system_prompt,
            temperature=0.3,
            max_tokens=256,
        )
    
    async def _resolve_channel(self, channel: str) -> str | None:
        """Resolve channel name to ID."""
        if channel.startswith("C") and len(channel) > 8:
            return channel
        
        if channel in self._channel_cache:
            return self._channel_cache[channel]
        
        channels = await self.slack.get_channels()
        for c in channels:
            self._channel_cache[c["name"]] = c["id"]
            if c["name"] == channel or c["name"] == channel.lstrip("#"):
                return c["id"]
        
        return None
