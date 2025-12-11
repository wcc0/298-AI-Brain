"""
Tool definitions for meeting-related operations.
These tools are provided to the master LLM for function calling.
"""

MEETING_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "summarize_meeting",
            "description": "Summarize a meeting transcript. Returns a structured summary with key topics, decisions, and next steps.",
            "parameters": {
                "type": "object",
                "properties": {
                    "meeting_id": {
                        "type": "string",
                        "description": "The ID of the meeting to summarize. If not provided, uses the most recent meeting."
                    },
                    "transcript": {
                        "type": "string",
                        "description": "Raw meeting transcript text. Provide this if no meeting_id."
                    },
                    "focus_areas": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of topics to focus on in the summary."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "extract_action_items",
            "description": "Extract action items from a meeting transcript. Returns a list of tasks with owners, deadlines, and priorities.",
            "parameters": {
                "type": "object",
                "properties": {
                    "meeting_id": {
                        "type": "string",
                        "description": "The ID of the meeting to extract action items from."
                    },
                    "transcript": {
                        "type": "string",
                        "description": "Raw meeting transcript text. Provide this if no meeting_id."
                    },
                    "assignee_filter": {
                        "type": "string",
                        "description": "Optional filter to only return action items for a specific person."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_meeting_info",
            "description": "Get FULL information about a specific meeting including its complete summary text and all action items. Use this when you need detailed info about ONE meeting (for example: 'show me the summary and action items for the test meeting'). You can identify the meeting either by ID or by its title/name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "meeting_id": {
                        "type": "string",
                        "description": "The ID of the meeting to retrieve, if you know it."
                    },
                    "title": {
                        "type": "string",
                        "description": "The title or name of the meeting if you don't know the ID (you can use the exact title or a distinctive part of it)."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_meetings",
            "description": "List all meetings with their FULL data including complete summaries and action items. Returns: id, title, project, created_at, summary (full text), action_items (full text). Use this to show users their meetings with summaries.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of meetings to return. Default is 10."
                    }
                },
                "required": []
            }
        }
    }
]
