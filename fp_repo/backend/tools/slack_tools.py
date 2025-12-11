"""
Tool definitions for Slack-related operations.
These tools enable the master LLM to interact with Slack.

Tool format follows OpenAI function calling spec, which is compatible with:
- OpenAI (GPT-4, GPT-4o-mini)
- DeepSeek (deepseek-chat)
- Qwen (qwen-turbo, qwen-plus, qwen-max)
- Other OpenAI-compatible APIs
"""

SLACK_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "send_slack_message",
            "description": "Send a message to a Slack channel. Can also reply to a thread.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel name (e.g., 'general') or channel ID to send the message to."
                    },
                    "message": {
                        "type": "string",
                        "description": "The message text to send."
                    },
                    "thread_ts": {
                        "type": "string",
                        "description": "Optional thread timestamp to reply to a specific thread."
                    }
                },
                "required": ["channel", "message"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_slack_messages",
            "description": "Get recent messages from a Slack channel.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel name or ID to get messages from."
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of messages to retrieve. Default is 20."
                    }
                },
                "required": ["channel"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_slack_channels",
            "description": "List all available Slack channels in the connected workspace.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_slack_reaction",
            "description": "Add an emoji reaction to a Slack message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel ID where the message is."
                    },
                    "message_ts": {
                        "type": "string",
                        "description": "Timestamp of the message to react to."
                    },
                    "emoji": {
                        "type": "string",
                        "description": "Emoji name without colons (e.g., 'thumbsup', 'check')."
                    }
                },
                "required": ["channel", "message_ts", "emoji"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_thread_replies",
            "description": "Get all replies in a Slack thread.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel ID where the thread is."
                    },
                    "thread_ts": {
                        "type": "string",
                        "description": "Timestamp of the parent message."
                    }
                },
                "required": ["channel", "thread_ts"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_slack_users",
            "description": "Get all users in the Slack workspace.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_slack_channel",
            "description": "Get recent messages from a Slack channel and summarize them. Useful for catching up on channel activity.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel name or ID to summarize."
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of recent messages to include in summary. Default is 50."
                    }
                },
                "required": ["channel"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_slack_messages",
            "description": "Search for messages in Slack containing specific keywords or from a specific user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel name or ID to search in."
                    },
                    "query": {
                        "type": "string",
                        "description": "Search query - keywords to look for in messages."
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of messages to search through. Default is 100."
                    }
                },
                "required": ["channel", "query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_slack_channel_info",
            "description": "Get detailed information about a Slack channel including topic, purpose, and member count.",
            "parameters": {
                "type": "object",
                "properties": {
                    "channel": {
                        "type": "string",
                        "description": "Channel name or ID to get info for."
                    }
                },
                "required": ["channel"]
            }
        }
    }
]
