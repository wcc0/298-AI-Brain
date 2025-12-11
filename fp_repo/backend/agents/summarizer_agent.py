"""Summarizer Agent - Specialized agent for meeting summarization.

This version uses the HuggingFace-based HFModelService (QLoRA adapters)
instead of the older Ollama-based LLM service. The public API of the
agent is unchanged: it still returns structured JSON summaries so the
rest of the backend and frontend do not need to change.
"""
import json
from typing import Any

from backend.services.ollama_gemma_service import get_ollama_gemma_service


class SummarizerAgent:
    """Agent specialized in summarizing meeting transcripts."""
    
    SYSTEM_PROMPT = """You are an expert meeting summarizer. Your task is to analyze meeting transcripts and produce clear, structured summaries.

When summarizing a meeting, always include (in natural language, not JSON):
1. A short **Overview** (2-3 sentences)
2. **Key Topics Discussed** as bullet points
3. **Decisions Made** as bullet points
4. **Next Steps** as bullet points
5. Any notable **Participants** and their contributions

Use clear headings like "Overview", "Key Topics", "Decisions", and "Next Steps" in your text. Do NOT output JSON; respond as normal formatted text suitable for display to a user."""

    def __init__(self):
        # Use the shared Ollama-backed Gemma service so that we can run the
        # locally fine-tuned summarizer SLM via gemma3n-summarizer.
        self.hf = get_ollama_gemma_service()
    
    async def summarize(
        self,
        transcript: str,
        focus_areas: list[str] | None = None,
    ) -> str:
        """
        Summarize a meeting transcript.
        
        Args:
            transcript: The full meeting transcript
            focus_areas: Optional list of topics to emphasize
            
        Returns:
            Structured summary dict
        """
        user_prompt = f"Please summarize the following meeting transcript:\n\n{transcript}"
        
        if focus_areas:
            user_prompt += f"\n\nPlease pay special attention to these topics: {', '.join(focus_areas)}"
        
        # Delegate to the Ollama-backed summarizer model.
        content = await self.hf.generate(
            task="summarizer",
            instruction=self.SYSTEM_PROMPT,
            input_text=user_prompt,
            max_new_tokens=512,
            temperature=0.0,
        )
        return content.strip()
    
    async def summarize_chunk(self, chunk: str) -> str:
        """
        Summarize a single chunk of a meeting (for long transcripts).
        Returns a shorter summary suitable for combining.
        """
        content = await self.hf.generate(
            task="summarizer",
            instruction="Summarize this meeting excerpt in 2-3 sentences, focusing on key points and any action items mentioned.",
            input_text=chunk,
            max_new_tokens=128,
            temperature=0.0,
        )
        return content.strip()
    
    async def combine_summaries(self, summaries: list[str]) -> str:
        """
        Combine multiple chunk summaries into a final summary.
        """
        combined_text = "\n\n".join([
            f"Section {i+1}: {s}" for i, s in enumerate(summaries)
        ])
        
        content = await self.hf.generate(
            task="summarizer",
            instruction=self.SYSTEM_PROMPT,
            input_text=(
                "These are summaries of different parts of a long meeting. "
                "Please combine them into a single coherent summary:\n\n" + combined_text
            ),
            max_new_tokens=512,
            temperature=0.0,
        )
        
        return content.strip()
