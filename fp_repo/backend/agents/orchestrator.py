"""
Orchestrator - Master LLM with tool calling for multi-agent coordination.
Uses LangGraph-style state management and tool routing.
"""
import json
from typing import Any, Callable
from dataclasses import dataclass, field
from functools import lru_cache

from backend.services.llm_service import get_llm_service
from backend.services.db_service import get_db_service
from backend.tools import ALL_TOOLS
from backend.agents.summarizer_agent import SummarizerAgent
from backend.agents.action_item_agent import ActionItemAgent
from backend.agents.slack_agent import SlackAgent
from backend.agents.rag_agent import RAGAgent


@dataclass
class ConversationState:
    """State for a conversation with the orchestrator."""
    conversation_id: str
    messages: list[dict] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    tool_calls_made: list[dict] = field(default_factory=list)


class Orchestrator:
    """
    Master orchestrator that routes user queries to specialized agents.
    Uses tool calling to decide which agents to invoke.
    """
    
    SYSTEM_PROMPT = """You are an AI Workforce Assistant - a master coordinator that helps users with:
- Meeting management (summaries, action items)
- Slack communication (reading/sending messages)
- Information retrieval (searching meetings and messages)

You have access to specialized tools for each task. When a user asks a question:
1. Determine which tool(s) to use based on their request
2. Call the appropriate tool(s) to gather information or take action
3. Synthesize the results into a helpful, well-formatted response

IMPORTANT FORMATTING RULES:
- When listing meetings, format each meeting clearly with its title, date, and available data
- When showing summaries or action items, display the FULL content, not just "[loading...]" or placeholders
- Use markdown formatting for readability: headers, bullet points, bold text
- If a meeting has a summary stored, show it. If not, suggest the user generate one.
- When showing action items, list each one with its task, owner, deadline, and priority

TOOL USAGE RULES:
- Use list_meetings when the user wants to see multiple meetings (e.g. "show all meetings", "list my meetings").
- When the user asks about ONE specific meeting (by name or ID), use get_meeting_info to fetch its stored summary and action items from the database instead of just listing all meetings.

Be concise and professional. If you need clarification, ask.
If Slack is not connected (tools return an explicit 'not_connected' error or Slack status reports it), inform the user they need to connect via Settings.

Always prefer using tools over making assumptions. Use search tools to find context before answering questions about past meetings or conversations."""

    def __init__(self):
        self.llm = get_llm_service()
        self.db = get_db_service()
        
        # Initialize specialized agents
        self.summarizer = SummarizerAgent()
        self.action_items = ActionItemAgent()
        self.slack = SlackAgent()
        self.rag = RAGAgent()
        
        # Map tool names to handlers
        self.tool_handlers: dict[str, Callable] = {
            # Meeting tools
            "summarize_meeting": self._handle_summarize,
            "extract_action_items": self._handle_extract_actions,
            "get_meeting_info": self._handle_get_meeting,
            "list_meetings": self._handle_list_meetings,
            # Slack tools
            "send_slack_message": self._handle_send_slack,
            "get_slack_messages": self._handle_get_slack_messages,
            "get_slack_channels": self._handle_get_channels,
            "add_slack_reaction": self._handle_add_reaction,
            "get_thread_replies": self._handle_get_thread,
            "get_slack_users": self._handle_get_users,
            "summarize_slack_channel": self._handle_summarize_channel,
            "search_slack_messages": self._handle_search_slack_messages,
            "get_slack_channel_info": self._handle_get_channel_info,
            # Search tools
            "search_meetings": self._handle_search_meetings,
            "search_slack_history": self._handle_search_slack,
            "search_action_items": self._handle_search_actions,
            "get_context": self._handle_get_context,
        }
        
        # Conversation states (in-memory for now)
        self.states: dict[str, ConversationState] = {}
    
    async def chat(
        self,
        message: str,
        conversation_id: str = "default",
    ) -> dict:
        """
        Process a user message and return a response.
        
        Returns:
            dict with 'response', 'tool_calls', and 'sources'
        """
        # Get or create conversation state
        if conversation_id not in self.states:
            self.states[conversation_id] = ConversationState(conversation_id=conversation_id)
            history = await self.db.get_chat_messages(conversation_id, limit=20)
            if history:
                for msg in history:
                    role = msg.get("role")
                    content = msg.get("content")
                    if role in {"user", "assistant"} and content:
                        self.states[conversation_id].messages.append({
                            "role": role,
                            "content": content,
                        })
        
        state = self.states[conversation_id]
        
        # Add user message to history
        state.messages.append({"role": "user", "content": message})
        is_first_message = len(state.messages) == 1
        await self.db.save_chat_message(
            conversation_id=conversation_id,
            role="user",
            content=message,
            tool_calls=None,
            sources=None,
            title=message[:40] if is_first_message else None,
        )
        
        # Build messages for LLM
        llm_messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            *state.messages[-10:],  # Keep last 10 messages for context
        ]
        
        # Call LLM with tools
        response = await self.llm.chat_with_tools(
            messages=llm_messages,
            tools=ALL_TOOLS,
            model_key="main",
            temperature=0.3,
        )
        
        tool_calls = response.get("tool_calls", [])
        tool_results = []
        sources = []
        
        # Execute any tool calls
        if tool_calls:
            for tool_call in tool_calls:
                func_name = tool_call.get("function", {}).get("name", "")
                args = tool_call.get("function", {}).get("arguments", {})
                
                # Parse arguments if string
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                
                # Execute tool
                if func_name in self.tool_handlers:
                    result = await self.tool_handlers[func_name](args)
                    tool_results.append({
                        "tool": func_name,
                        "args": args,
                        "result": result,
                    })
                    
                    # Track sources for citation
                    if "source" in result:
                        sources.append(result["source"])
            
            # If tools were called, get final response with results
            if tool_results:
                # Add tool results to messages
                tool_context = self._format_tool_results(tool_results)
                llm_messages.append({
                    "role": "assistant",
                    "content": f"I called the following tools:\n{tool_context}"
                })
                llm_messages.append({
                    "role": "user",
                    "content": "Based on these results, please provide a helpful response to my original question."
                })
                
                # Get final response
                final_response = await self.llm.chat(
                    messages=llm_messages,
                    model_key="main",
                    temperature=0.5,
                )
                response_text = final_response.get("message", {}).get("content", "")
            else:
                response_text = response.get("content", "")
        else:
            response_text = response.get("content", "")
        
        # Add assistant response to history
        state.messages.append({"role": "assistant", "content": response_text})
        state.tool_calls_made.extend(tool_results)
        await self.db.save_chat_message(
            conversation_id=conversation_id,
            role="assistant",
            content=response_text,
            tool_calls=tool_results,
            sources=sources,
            title=None,
        )
        
        return {
            "response": response_text,
            "tool_calls": tool_results,
            "sources": sources,
            "conversation_id": conversation_id,
        }
    
    def _format_tool_results(self, results: list[dict]) -> str:
        """Format tool results for LLM context.
        
        Provides full detail for meeting-related data so the LLM can
        generate complete, helpful responses.
        """
        parts = []
        for r in results:
            result_str = json.dumps(r['result'], default=str, indent=2)
            # Allow more characters for meeting data to avoid truncation
            max_len = 4000 if r['tool'] in ('list_meetings', 'get_meeting_info') else 2000
            if len(result_str) > max_len:
                result_str = result_str[:max_len] + "...[truncated]"
            parts.append(f"**{r['tool']}** result:\n{result_str}")
        return "\n\n".join(parts)
    
    # ============ Tool Handlers ============
    
    async def _handle_summarize(self, args: dict) -> dict:
        """Handle summarize_meeting tool."""
        meeting_id = args.get("meeting_id")
        transcript = args.get("transcript")
        focus = args.get("focus_areas")
        meeting = None

        if meeting_id:
            meeting = await self.db.get_meeting(meeting_id)
            if meeting:
                transcript = meeting.get("transcript", "")
        
        if not transcript:
            return {"error": "No transcript provided or meeting not found"}
        
        summary = await self.summarizer.summarize(transcript, focus)
        # If we have a concrete meeting, persist the summary so other tools and
        # the Meetings tab can reuse it.
        if meeting_id and meeting:
            await self.db.save_meeting(
                meeting_id=meeting_id,
                title=meeting.get("title", ""),
                project=meeting.get("project"),
                transcript=transcript,
                summary=summary,
                action_items=meeting.get("action_items"),
            )

        return {
            "meeting_id": meeting_id,
            "summary": summary,
            "source": f"meeting:{meeting_id}" if meeting_id else "transcript",
        }
    
    async def _handle_extract_actions(self, args: dict) -> dict:
        """Handle extract_action_items tool."""
        meeting_id = args.get("meeting_id")
        transcript = args.get("transcript")
        assignee = args.get("assignee_filter")
        meeting = None

        if meeting_id:
            meeting = await self.db.get_meeting(meeting_id)
            if meeting:
                transcript = meeting.get("transcript", "")
        
        if not transcript:
            return {"error": "No transcript provided or meeting not found"}
        
        items = await self.action_items.extract(transcript, assignee)
        # Persist extracted action items back onto the meeting record so they
        # can be reused by other tools and the Meetings tab.
        if meeting_id and meeting:
            await self.db.save_meeting(
                meeting_id=meeting_id,
                title=meeting.get("title", ""),
                project=meeting.get("project"),
                transcript=transcript,
                summary=meeting.get("summary"),
                action_items=str(items),
            )

        return {
            "meeting_id": meeting_id,
            "action_items": items,
        }
    
    async def _handle_get_meeting(self, args: dict) -> dict:
        """Handle get_meeting_info tool. Returns full meeting details.

        The meeting can be identified either by its ID (meeting_id) or by
        its title/name (title). When only a title is provided, this will
        search recent meetings and pick the best match.
        """
        meeting_id = args.get("meeting_id")
        title = args.get("title")
        meeting = None

        # First try exact ID lookup if provided
        if meeting_id:
            meeting = await self.db.get_meeting(meeting_id)

        # If we don't have an ID match, try to resolve by title against
        # recent meetings from the database.
        if not meeting and title:
            query_title = str(title).strip().lower()
            if query_title:
                try:
                    candidates = await self.db.get_all_meetings(50)
                except Exception as exc:  # pragma: no cover - defensive logging
                    return {"error": f"Could not search meetings by title: {exc}"}

                # Prefer exact title match (case-insensitive)
                for m in candidates:
                    t = (m.get("title") or "").strip().lower()
                    if t == query_title:
                        meeting = m
                        break

                # Fallback to partial match on title
                if not meeting:
                    for m in candidates:
                        t = (m.get("title") or "").strip().lower()
                        if query_title in t:
                            meeting = m
                            break

        if meeting:
            # Return complete meeting information
            summary = meeting.get("summary")
            action_items = meeting.get("action_items")
            transcript = meeting.get("transcript", "")
            meeting_id = meeting.get("meeting_id")
            
            return {
                "id": meeting_id,
                "title": meeting.get("title"),
                "project": meeting.get("project"),
                "created_at": str(meeting.get("created_at", ""))[:19],
                "has_transcript": bool(transcript),
                "transcript_preview": transcript[:500] + "..." if len(transcript) > 500 else transcript,
                "summary": summary if summary else "No summary generated yet. Use summarize_meeting tool to generate one.",
                "action_items": action_items if action_items else "No action items extracted yet. Use extract_action_items tool to extract them.",
            }

        identifier = meeting_id or title or "(unknown)"
        return {"error": f"Meeting '{identifier}' not found"}
    
    async def _handle_list_meetings(self, args: dict) -> dict:
        """Handle list_meetings tool. Returns full meeting data."""
        limit = args.get("limit", 10)
        meetings = await self.db.get_all_meetings(limit)
        
        formatted_meetings = []
        for m in meetings:
            summary = m.get("summary")
            action_items = m.get("action_items")
            
            formatted_meetings.append({
                "id": m.get("meeting_id"),
                "title": m.get("title"),
                "project": m.get("project") or "No project",
                "created_at": str(m.get("created_at", ""))[:10],
                # Provide full text or helpful message
                "summary": summary if summary else "[No summary yet - can be generated with summarize_meeting]",
                "action_items": action_items if action_items else "[No action items yet - can be extracted with extract_action_items]",
            })
        
        return {
            "meetings": formatted_meetings,
            "total": len(formatted_meetings),
            "note": "Use get_meeting_info(meeting_id) for full details, or summarize_meeting/extract_action_items to generate missing data."
        }
    
    async def _handle_send_slack(self, args: dict) -> dict:
        """Handle send_slack_message tool."""
        channel = args.get("channel", "")
        message = args.get("message", "")
        thread_ts = args.get("thread_ts")
        
        result = await self.slack.send_message(channel, message, thread_ts)
        return result
    
    async def _handle_get_slack_messages(self, args: dict) -> dict:
        """Handle get_slack_messages tool."""
        channel = args.get("channel", "")
        limit = args.get("limit", 20)
        
        messages = await self.slack.get_messages(channel, limit)
        return {"messages": messages, "count": len(messages)}
    
    async def _handle_get_channels(self, args: dict) -> dict:
        """Handle get_slack_channels tool."""
        channels = await self.slack.get_channels()
        return {"channels": channels}
    
    async def _handle_add_reaction(self, args: dict) -> dict:
        """Handle add_slack_reaction tool."""
        return await self.slack.add_reaction(
            args.get("channel", ""),
            args.get("message_ts", ""),
            args.get("emoji", ""),
        )
    
    async def _handle_get_thread(self, args: dict) -> dict:
        """Handle get_thread_replies tool."""
        replies = await self.slack.get_thread(
            args.get("channel", ""),
            args.get("thread_ts", ""),
        )
        return {"replies": replies}
    
    async def _handle_search_meetings(self, args: dict) -> dict:
        """Handle search_meetings tool."""
        query = args.get("query", "")
        limit = args.get("limit", 5)
        
        results = await self.rag.search_meetings(query, limit)
        return {"results": results, "source": "meetings"}
    
    async def _handle_search_slack(self, args: dict) -> dict:
        """Handle search_slack_history tool."""
        query = args.get("query", "")
        limit = args.get("limit", 10)
        
        results = await self.rag.search_slack(query, limit)
        return {"results": results, "source": "slack"}
    
    async def _handle_search_actions(self, args: dict) -> dict:
        """Handle search_action_items tool."""
        # For now, search through meeting action items
        query = args.get("query", "")
        results = await self.rag.search_meetings(f"action item: {query}", 5)
        return {"results": results}
    
    async def _handle_get_context(self, args: dict) -> dict:
        """Handle get_context tool."""
        query = args.get("query", "")
        sources = args.get("sources")
        
        context = await self.rag.get_context_for_query(query, sources)
        return {"context": context}
    
    async def _handle_get_users(self, args: dict) -> dict:
        """Handle get_slack_users tool."""
        from backend.services.slack_service import get_slack_service
        slack = get_slack_service()
        users = await slack.get_users()
        return {
            "users": [
                {"id": u.get("id"), "name": u.get("name"), "real_name": u.get("real_name")}
                for u in users if not u.get("is_bot")
            ]
        }
    
    async def _handle_summarize_channel(self, args: dict) -> dict:
        """Handle summarize_slack_channel tool."""
        channel = args.get("channel", "")
        limit = args.get("limit", 50)
        
        # Get messages
        messages = await self.slack.get_messages(channel, limit)
        if not messages:
            return {"error": f"No messages found in channel '{channel}' or channel not found"}
        
        # Format messages as text
        message_text = "\n".join([
            f"- {m.get('text', '')}" for m in messages if m.get('text')
        ])
        
        # Use summarizer to summarize
        summary = await self.summarizer.summarize(
            transcript=f"Slack channel messages:\n{message_text}",
            focus_areas=["main topics", "key discussions", "decisions"]
        )
        
        return {"summary": summary, "message_count": len(messages), "source": f"slack:{channel}"}
    
    async def _handle_search_slack_messages(self, args: dict) -> dict:
        """Handle search_slack_messages tool."""
        channel = args.get("channel", "")
        query = args.get("query", "").lower()
        limit = args.get("limit", 100)
        
        # Get messages
        messages = await self.slack.get_messages(channel, limit)
        
        # Filter by query
        matching = [
            m for m in messages
            if query in m.get("text", "").lower()
        ]
        
        return {
            "matches": matching[:20],  # Limit to 20 matches
            "total_matches": len(matching),
            "searched": len(messages),
        }
    
    async def _handle_get_channel_info(self, args: dict) -> dict:
        """Handle get_slack_channel_info tool."""
        from backend.services.slack_service import get_slack_service
        slack = get_slack_service()
        
        channel = args.get("channel", "")
        # Resolve channel name to ID
        channel_id = await self.slack._resolve_channel(channel)
        if not channel_id:
            return {"error": f"Channel '{channel}' not found"}
        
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
        return {"error": "Could not get channel info"}
    
    def clear_conversation(self, conversation_id: str):
        """Clear a conversation's state."""
        if conversation_id in self.states:
            del self.states[conversation_id]


@lru_cache()
def get_orchestrator() -> Orchestrator:
    """Get cached orchestrator instance."""
    return Orchestrator()
