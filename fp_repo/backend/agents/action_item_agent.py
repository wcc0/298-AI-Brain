"""Action Item Agent - Specialized agent for extracting action items.

This version uses the Ollama-backed Gemma service instead of the older
HFModelService / QLoRA adapters.
"""
import json
from backend.services.ollama_gemma_service import get_ollama_gemma_service


class ActionItemAgent:
    """Agent specialized in extracting action items from meetings."""
    
    SYSTEM_PROMPT = """You are an expert at extracting action items from meeting transcripts.

For each action item, identify:
1. Task: what needs to be done
2. Owner: who is responsible ("Unassigned" if unclear)
3. Deadline: when it is due ("Not specified" if unclear)
4. Priority: High, Medium, or Low

Return your answer as natural language text, using a bullet list where each bullet describes one action item, for example:
- Task: ... | Owner: ... | Deadline: ... | Priority: ...

Do NOT output JSON; respond as formatted text suitable for a user to read directly."""

    def __init__(self):
        self.hf = get_ollama_gemma_service()
    
    async def extract(self, transcript: str, assignee_filter: str | None = None) -> str:
        """Extract action items from a meeting transcript."""
        user_prompt = f"Extract all action items from this meeting:\n\n{transcript}"
        
        if assignee_filter:
            user_prompt += f"\n\nFocus on items for: {assignee_filter}"
        
        content = await self.hf.generate(
            task="action_items",
            instruction=self.SYSTEM_PROMPT,
            input_text=user_prompt,
            max_new_tokens=512,
            temperature=0.0,
        )
        
        # Return raw text so the UI can display the Ollama output directly.
        return content.strip()
