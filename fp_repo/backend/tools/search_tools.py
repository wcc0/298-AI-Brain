"""
Tool definitions for search and RAG operations.
These tools enable semantic search over meetings and messages.
"""

SEARCH_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_meetings",
            "description": "Search through meeting transcripts and summaries using semantic search. Returns relevant meeting excerpts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query describing what you're looking for."
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return. Default is 5."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_slack_history",
            "description": "Search through cached Slack message history using semantic search.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query describing what you're looking for."
                    },
                    "channel": {
                        "type": "string",
                        "description": "Optional channel to limit search to."
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return. Default is 10."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_action_items",
            "description": "Search through action items from all meetings.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query for finding action items."
                    },
                    "assignee": {
                        "type": "string",
                        "description": "Optional filter by assignee name."
                    },
                    "status": {
                        "type": "string",
                        "enum": ["pending", "completed", "all"],
                        "description": "Filter by status. Default is 'all'."
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_context",
            "description": "Get relevant context from all sources (meetings, Slack, action items) for answering a question.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The question or topic to find context for."
                    },
                    "sources": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["meetings", "slack", "action_items"]
                        },
                        "description": "Which sources to search. Default is all sources."
                    }
                },
                "required": ["query"]
            }
        }
    }
]
