"""Ollama-backed Gemma service for meetings.

This service calls local Ollama models:
- gemma3n-summarizer
- gemma3n-action-items

It exposes a small `generate` API that matches the old HFModelService
interface used by SummarizerAgent and ActionItemAgent so we can swap
implementations without touching the agents' public behavior.
"""

from __future__ import annotations

import json
from typing import Literal

import httpx


TaskName = Literal["summarizer", "action_items"]


class OllamaGemmaService:
    """Thin async client around local Ollama for Gemma 3n meeting models."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        summarizer_model: str = "gemma3n-summarizer:latest",
        action_items_model: str = "gemma3n-action-items:latest",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.summarizer_model = summarizer_model
        self.action_items_model = action_items_model

    def _get_model_name(self, task: TaskName) -> str:
        if task == "summarizer":
            return self.summarizer_model
        if task == "action_items":
            return self.action_items_model
        raise ValueError(f"Unsupported task for OllamaGemmaService: {task}")

    async def generate(
        self,
        task: TaskName,
        instruction: str,
        input_text: str,
        max_new_tokens: int = 512,
        temperature: float = 0.0,
    ) -> str:
        """Generate text using the appropriate Ollama model.

        Args:
            task: "summarizer" or "action_items".
            instruction: High-level instruction / system prompt.
            input_text: User prompt (transcript + any extra guidance).
            max_new_tokens: Max tokens to predict (maps to Ollama `num_predict`).
            temperature: Sampling temperature (passed through to Ollama).
        """

        model_name = self._get_model_name(task)

        # Compose a single prompt. The Ollama Modelfile already sets a
        # chat template and task-specific instruction, but we include the
        # instruction here as extra guidance to stay compatible with the
        # existing agents.
        parts: list[str] = []
        if instruction:
            parts.append(instruction.strip())
        if input_text:
            parts.append(input_text.strip())
        prompt = "\n\n".join(parts)

        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                # Ollama uses `num_predict` instead of max_tokens
                "num_predict": max_new_tokens,
                "temperature": float(temperature),
            },
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(f"{self.base_url}/api/generate", json=payload)
            resp.raise_for_status()
            data = resp.json()

        # Non-streaming /api/generate returns a single JSON object with
        # a `response` field containing the full text.
        if isinstance(data, dict) and "response" in data:
            return str(data["response"])

        # Fallback – should not normally happen, but keeps things robust.
        return json.dumps(data)


# Simple singleton accessor used by agents
_service: OllamaGemmaService | None = None


def get_ollama_gemma_service() -> OllamaGemmaService:
    global _service
    if _service is None:
        _service = OllamaGemmaService()
    return _service
