"""
LangGraph-based Orchestrator for multi-agent coordination.
Uses LangGraph StateGraph for proper tool calling and conversation management.
"""
import json
import operator
from typing import Annotated, TypedDict, Sequence, Any
from functools import lru_cache

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

from backend.config import settings


# ============ State Definition ============

class AgentState(TypedDict):
    """State for the LangGraph agent."""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    conversation_id: str
    tool_results: list[dict]
    sources: list[str]


# ============ Tool Definitions ============

# Initialize services (will be done lazily)
_db_service = None
_summarizer = None
_action_items = None
_slack = None
_rag = None


def _get_services():
    """Lazy initialization of services."""
    global _db_service, _summarizer, _action_items, _slack, _rag
    if _db_service is None:
        # Lazy imports to avoid circular dependencies
        from backend.services.db_service import get_db_service
        from backend.agents.summarizer_agent import SummarizerAgent
        from backend.agents.action_item_agent import ActionItemAgent
        from backend.agents.slack_agent import SlackAgent
        from backend.agents.rag_agent import RAGAgent
        
        _db_service = get_db_service()
        _summarizer = SummarizerAgent()
        _action_items = ActionItemAgent()
        _slack = SlackAgent()
        _rag = RAGAgent()
    return _db_service, _summarizer, _action_items, _slack, _rag


@tool
async def list_meetings(limit: int = 10) -> dict:
    """List all meetings with their full data including summaries and action items.
    
    Args:
        limit: Maximum number of meetings to return. Default is 10.
    
    Returns:
        Dictionary with meetings list containing id, title, project, created_at, summary, action_items.
    """
    db, _, _, _, _ = _get_services()
    meetings = await db.get_all_meetings(limit)
    
    formatted_meetings = []
    for m in meetings:
        summary = m.get("summary")
        action_items = m.get("action_items")
        
        formatted_meetings.append({
            "id": m.get("meeting_id"),
            "title": m.get("title"),
            "project": m.get("project") or "No project",
            "created_at": str(m.get("created_at", ""))[:10],
            "summary": summary if summary else "[No summary yet]",
            "action_items": action_items if action_items else "[No action items yet]",
        })
    
    return {
        "meetings": formatted_meetings,
        "total": len(formatted_meetings),
    }


@tool
async def get_meeting_info(meeting_id: str = None, title: str = None) -> dict:
    """Get full information about a specific meeting including its summary and action items.
    
    Use this when the user asks about ONE specific meeting by name or ID.
    
    Args:
        meeting_id: The ID of the meeting to retrieve (if known).
        title: The title or name of the meeting (for searching by name).
    
    Returns:
        Dictionary with meeting details including summary and action_items.
    """
    db, _, _, _, _ = _get_services()
    meeting = None
    
    # Try exact ID lookup first
    if meeting_id:
        meeting = await db.get_meeting(meeting_id)
    
    # Try title search if no ID match
    if not meeting and title:
        query_title = str(title).strip().lower()
        if query_title:
            candidates = await db.get_all_meetings(50)
            
            # Exact match first
            for m in candidates:
                t = (m.get("title") or "").strip().lower()
                if t == query_title:
                    meeting = m
                    break
            
            # Partial match fallback
            if not meeting:
                for m in candidates:
                    t = (m.get("title") or "").strip().lower()
                    if query_title in t or t in query_title:
                        meeting = m
                        break
    
    if meeting:
        summary = meeting.get("summary")
        action_items = meeting.get("action_items")
        transcript = meeting.get("transcript", "")
        
        return {
            "id": meeting.get("meeting_id"),
            "title": meeting.get("title"),
            "project": meeting.get("project"),
            "created_at": str(meeting.get("created_at", ""))[:19],
            "has_transcript": bool(transcript),
            "summary": summary if summary else "No summary generated yet.",
            "action_items": action_items if action_items else "No action items extracted yet.",
        }
    
    identifier = meeting_id or title or "(unknown)"
    return {"error": f"Meeting '{identifier}' not found"}


@tool
async def summarize_meeting(meeting_id: str = None, transcript: str = None) -> dict:
    """Generate a summary for a meeting transcript.
    
    Args:
        meeting_id: The ID of the meeting to summarize.
        transcript: Raw transcript text (if no meeting_id provided).
    
    Returns:
        Dictionary with the generated summary.
    """
    db, summarizer, _, _, _ = _get_services()
    meeting = None
    
    if meeting_id:
        meeting = await db.get_meeting(meeting_id)
        if meeting:
            transcript = meeting.get("transcript", "")
    
    if not transcript:
        return {"error": "No transcript provided or meeting not found"}
    
    summary = await summarizer.summarize(transcript)
    
    # Save summary to DB if we have a meeting
    if meeting_id and meeting:
        await db.save_meeting(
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
    }


@tool
async def extract_action_items(meeting_id: str = None, transcript: str = None) -> dict:
    """Extract action items from a meeting transcript.
    
    Args:
        meeting_id: The ID of the meeting to extract action items from.
        transcript: Raw transcript text (if no meeting_id provided).
    
    Returns:
        Dictionary with the extracted action items.
    """
    db, _, action_agent, _, _ = _get_services()
    meeting = None
    
    if meeting_id:
        meeting = await db.get_meeting(meeting_id)
        if meeting:
            transcript = meeting.get("transcript", "")
    
    if not transcript:
        return {"error": "No transcript provided or meeting not found"}
    
    items = await action_agent.extract(transcript)
    
    # Save action items to DB if we have a meeting
    if meeting_id and meeting:
        await db.save_meeting(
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


@tool
async def search_meetings(query: str, limit: int = 5) -> dict:
    """Search meetings using semantic search.
    
    Args:
        query: The search query.
        limit: Maximum results to return.
    
    Returns:
        Dictionary with search results.
    """
    _, _, _, _, rag = _get_services()
    results = await rag.search_meetings(query, limit)
    return {"results": results, "source": "meetings"}


@tool
async def get_slack_channels() -> dict:
    """Get list of available Slack channels.
    
    Returns:
        Dictionary with list of channels.
    """
    _, _, _, slack, _ = _get_services()
    channels = await slack.get_channels()
    return {"channels": channels}


@tool
async def get_slack_messages(channel: str, limit: int = 20) -> dict:
    """Get recent messages from a Slack channel.
    
    Args:
        channel: Channel name or ID.
        limit: Number of messages to retrieve.
    
    Returns:
        Dictionary with messages.
    """
    _, _, _, slack, _ = _get_services()
    messages = await slack.get_messages(channel, limit)
    return {"messages": messages, "count": len(messages)}


@tool
async def send_slack_message(channel: str, message: str, thread_ts: str = None) -> dict:
    """Send a message to a Slack channel.
    
    Args:
        channel: Channel name or ID.
        message: Message text to send.
        thread_ts: Optional thread timestamp for replies.
    
    Returns:
        Dictionary with send result.
    """
    _, _, _, slack, _ = _get_services()
    result = await slack.send_message(channel, message, thread_ts)
    return result


@tool
async def search_slack_messages(channel: str, query: str, limit: int = 50) -> dict:
    """Search for messages in a Slack channel.
    
    Args:
        channel: Channel name or ID.
        query: Search query.
        limit: Number of messages to search through.
    
    Returns:
        Dictionary with matching messages.
    """
    _, _, _, slack, _ = _get_services()
    messages = await slack.get_messages(channel, limit)
    
    query_lower = query.lower()
    matching = [m for m in messages if query_lower in m.get("text", "").lower()]
    
    return {
        "matches": matching[:20],
        "total_matches": len(matching),
    }


@tool
async def get_meeting_summary(meeting_id: str = None, title: str = None) -> dict:
    """Get ONLY the summary of a specific meeting (no action items).
    
    Use this when the user specifically asks for a meeting summary.
    
    Args:
        meeting_id: The ID of the meeting.
        title: The title of the meeting (for searching by name).
    
    Returns:
        Dictionary with just the meeting summary.
    """
    db, _, _, _, _ = _get_services()
    meeting = None
    
    if meeting_id:
        meeting = await db.get_meeting(meeting_id)
    
    if not meeting and title:
        query_title = str(title).strip().lower()
        if query_title:
            candidates = await db.get_all_meetings(50)
            for m in candidates:
                t = (m.get("title") or "").strip().lower()
                if t == query_title or query_title in t:
                    meeting = m
                    break
    
    if meeting:
        summary = meeting.get("summary")
        return {
            "id": meeting.get("meeting_id"),
            "title": meeting.get("title"),
            "summary": summary if summary else "No summary generated yet. Use summarize_meeting to generate one.",
        }
    
    return {"error": "Meeting not found"}


@tool
async def get_meeting_action_items(meeting_id: str = None, title: str = None) -> dict:
    """Get ONLY the action items of a specific meeting (no summary).
    
    Use this when the user specifically asks for action items from a meeting.
    
    Args:
        meeting_id: The ID of the meeting.
        title: The title of the meeting (for searching by name).
    
    Returns:
        Dictionary with just the meeting action items.
    """
    db, _, _, _, _ = _get_services()
    meeting = None
    
    if meeting_id:
        meeting = await db.get_meeting(meeting_id)
    
    if not meeting and title:
        query_title = str(title).strip().lower()
        if query_title:
            candidates = await db.get_all_meetings(50)
            for m in candidates:
                t = (m.get("title") or "").strip().lower()
                if t == query_title or query_title in t:
                    meeting = m
                    break
    
    if meeting:
        action_items = meeting.get("action_items")
        return {
            "id": meeting.get("meeting_id"),
            "title": meeting.get("title"),
            "action_items": action_items if action_items else "No action items extracted yet. Use extract_action_items to extract them.",
        }
    
    return {"error": "Meeting not found"}


@tool
async def get_all_action_items(limit: int = 20) -> dict:
    """Get all action items across all meetings.
    
    Use this when the user wants to see all their action items or tasks.
    
    Args:
        limit: Maximum number of meetings to check for action items.
    
    Returns:
        Dictionary with action items from all meetings.
    """
    db, _, _, _, _ = _get_services()
    meetings = await db.get_all_meetings(limit)
    
    all_items = []
    for m in meetings:
        action_items = m.get("action_items")
        if action_items and action_items != "[No action items yet]":
            all_items.append({
                "meeting_id": m.get("meeting_id"),
                "meeting_title": m.get("title"),
                "meeting_date": str(m.get("created_at", ""))[:10],
                "action_items": action_items,
            })
    
    return {
        "meetings_with_actions": all_items,
        "total_meetings_checked": len(meetings),
    }


@tool
async def get_meeting_transcript(meeting_id: str = None, title: str = None) -> dict:
    """Get the full transcript of a meeting.
    
    Use this when the user wants to see the original transcript text.
    
    Args:
        meeting_id: The ID of the meeting.
        title: The title of the meeting (for searching by name).
    
    Returns:
        Dictionary with the meeting transcript.
    """
    db, _, _, _, _ = _get_services()
    meeting = None
    
    if meeting_id:
        meeting = await db.get_meeting(meeting_id)
    
    if not meeting and title:
        query_title = str(title).strip().lower()
        if query_title:
            candidates = await db.get_all_meetings(50)
            for m in candidates:
                t = (m.get("title") or "").strip().lower()
                if t == query_title or query_title in t:
                    meeting = m
                    break
    
    if meeting:
        transcript = meeting.get("transcript", "")
        return {
            "id": meeting.get("meeting_id"),
            "title": meeting.get("title"),
            "transcript": transcript if transcript else "No transcript available.",
            "transcript_length": len(transcript) if transcript else 0,
        }
    
    return {"error": f"Meeting not found"}


@tool
async def search_all_sources(query: str, limit: int = 10) -> dict:
    """Search across all data sources (meetings and Slack) for relevant information.
    
    Use this for broad searches across all your data.
    
    Args:
        query: The search query.
        limit: Maximum results per source.
    
    Returns:
        Dictionary with combined search results from all sources.
    """
    _, _, _, _, rag = _get_services()
    results = await rag.search_all(query, limit)
    return results


# Collect all tools
ALL_TOOLS = [
    list_meetings,
    get_meeting_info,
    get_meeting_summary,
    get_meeting_action_items,
    get_meeting_transcript,
    summarize_meeting,
    extract_action_items,
    get_all_action_items,
    search_meetings,
    search_all_sources,
    get_slack_channels,
    get_slack_messages,
    send_slack_message,
    search_slack_messages,
]


# ============ LangGraph Agent ============

SYSTEM_PROMPT = """You are an AI Workforce Assistant that helps users with:
- Meeting management (viewing, summarizing, extracting action items)
- Slack communication (reading/sending messages, searching)
- Cross-source search (finding information across meetings and Slack)

TOOL SELECTION RULES:
1. **list_meetings**: Use when user wants to see ALL meetings or browse available meetings
2. **get_meeting_info**: Use when user asks about a SPECIFIC meeting - returns BOTH summary AND action items
3. **get_meeting_summary**: Use when user ONLY wants the summary of a specific meeting
4. **get_meeting_action_items**: Use when user ONLY wants action items of a specific meeting
5. **get_meeting_transcript**: Use when user wants the raw transcript text
6. **summarize_meeting**: Use when user wants to GENERATE a new summary (requires meeting_id)
7. **extract_action_items**: Use when user wants to EXTRACT action items from transcript
8. **get_all_action_items**: Use when user wants ALL action items across all meetings
9. **search_meetings**: Use for semantic search across meeting content
10. **search_all_sources**: Use for broad searches across ALL data (meetings + Slack)
11. **get_slack_channels**: Use to list available Slack channels
12. **get_slack_messages**: Use to read messages from a specific channel
13. **send_slack_message**: Use to send a message to Slack
14. **search_slack_messages**: Use to search within a specific Slack channel

RESPONSE FORMATTING:
- Always display the ACTUAL data from tool results - never use placeholders
- Format summaries and action items clearly with markdown
- If data doesn't exist yet, tell the user and offer to generate it
- Be concise but complete

Remember: You have access to real data. Use the tools to fetch it, then present it clearly."""


class LangGraphOrchestrator:
    """LangGraph-based orchestrator for multi-agent coordination."""
    
    def __init__(self):
        # Lazy import to avoid circular dependencies
        from backend.services.db_service import get_db_service
        self.db = get_db_service()
        
        # Initialize the LLM with tool support
        self.llm = ChatOpenAI(
            model=settings.OPENAI_MODEL,
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            temperature=0.3,
        ).bind_tools(ALL_TOOLS)
        
        # Build the graph
        self.graph = self._build_graph()
        
        # In-memory conversation history
        self.conversations: dict[str, list[BaseMessage]] = {}
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state graph."""
        
        # Create the graph
        graph = StateGraph(AgentState)
        
        # Add nodes
        graph.add_node("agent", self._agent_node)
        graph.add_node("tools", ToolNode(ALL_TOOLS))
        
        # Add edges
        graph.set_entry_point("agent")
        graph.add_conditional_edges(
            "agent",
            self._should_continue,
            {
                "continue": "tools",
                "end": END,
            }
        )
        graph.add_edge("tools", "agent")
        
        return graph.compile()
    
    async def _agent_node(self, state: AgentState) -> dict:
        """The main agent node that calls the LLM."""
        messages = list(state["messages"])
        
        # Call the LLM
        response = await self.llm.ainvoke(messages)
        
        return {"messages": [response]}
    
    def _should_continue(self, state: AgentState) -> str:
        """Determine if we should continue to tools or end."""
        messages = state["messages"]
        last_message = messages[-1]
        
        # If the LLM made tool calls, continue to tools
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "continue"
        
        return "end"
    
    async def chat(
        self,
        message: str,
        conversation_id: str = "default",
    ) -> dict:
        """Process a user message and return a response."""
        
        # Get or create conversation history
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = []
            # Load history from DB
            history = await self.db.get_chat_messages(conversation_id, limit=20)
            if history:
                for msg in history:
                    role = msg.get("role")
                    content = msg.get("content")
                    if role == "user" and content:
                        self.conversations[conversation_id].append(HumanMessage(content=content))
                    elif role == "assistant" and content:
                        self.conversations[conversation_id].append(AIMessage(content=content))
        
        # Build messages for this request
        messages = [SystemMessage(content=SYSTEM_PROMPT)]
        messages.extend(self.conversations[conversation_id][-10:])  # Last 10 messages
        messages.append(HumanMessage(content=message))
        
        # Save user message to DB
        is_first_message = len(self.conversations[conversation_id]) == 0
        await self.db.save_chat_message(
            conversation_id=conversation_id,
            role="user",
            content=message,
            tool_calls=None,
            sources=None,
            title=message[:40] if is_first_message else None,
        )
        
        # Add to conversation history
        self.conversations[conversation_id].append(HumanMessage(content=message))
        
        # Run the graph
        initial_state: AgentState = {
            "messages": messages,
            "conversation_id": conversation_id,
            "tool_results": [],
            "sources": [],
        }
        
        # Execute the graph
        tool_results = []
        sources = []
        response_text = ""
        
        try:
            result = await self.graph.ainvoke(initial_state)
            
            # Extract tool results and final response
            for msg in result["messages"]:
                if isinstance(msg, AIMessage):
                    if msg.content:
                        response_text = msg.content
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        for tc in msg.tool_calls:
                            tool_results.append({
                                "tool": tc["name"],
                                "args": tc["args"],
                                "result": None,  # Will be filled by ToolMessage
                            })
                elif isinstance(msg, ToolMessage):
                    # Match tool result to tool call
                    for tr in tool_results:
                        if tr["result"] is None:
                            try:
                                tr["result"] = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
                            except json.JSONDecodeError:
                                tr["result"] = msg.content
                            break
                    
                    # Track sources
                    if "source" in str(msg.content):
                        sources.append(f"tool:{msg.name}")
            
            if not response_text:
                response_text = "I processed your request but couldn't generate a response."
                
        except Exception as e:
            response_text = f"Sorry, I encountered an error: {str(e)}"
        
        # Add response to conversation history
        self.conversations[conversation_id].append(AIMessage(content=response_text))
        
        # Save assistant message to DB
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
    
    def clear_conversation(self, conversation_id: str):
        """Clear a conversation's state."""
        if conversation_id in self.conversations:
            del self.conversations[conversation_id]


_orchestrator: LangGraphOrchestrator | None = None


def get_orchestrator() -> LangGraphOrchestrator:
    """Get cached orchestrator instance."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = LangGraphOrchestrator()
    return _orchestrator


def reset_orchestrator():
    """Reset the orchestrator (e.g., after config changes)."""
    global _orchestrator
    _orchestrator = None
