"""
LLM Service - Flexible service supporting any OpenAI-compatible API.
Supports tool calling with GPT-4, DeepSeek, Qwen, and other compatible models.
Tools are defined in a provider-agnostic format that works across different LLMs.
"""
from __future__ import annotations

import json
import httpx
from typing import Any, AsyncIterator

from backend.config import settings


class LLMService:
    """
    Flexible LLM service supporting any OpenAI-compatible API.
    
    Supports:
    - OpenAI (GPT-4, GPT-4o-mini)
    - DeepSeek (deepseek-chat, deepseek-coder)
    - Qwen (qwen-turbo, qwen-plus, qwen-max)
    - Any OpenAI-compatible endpoint (LocalAI, vLLM, etc.)
    
    Tool calling uses the standard OpenAI format which is supported by most providers.
    """
    
    # Known providers and their base URLs
    PROVIDER_URLS = {
        "openai": "https://api.openai.com/v1",
        "deepseek": "https://api.deepseek.com/v1",
        "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    }
    
    def __init__(self):
        # Main model config (works with any OpenAI-compatible API)
        self.api_key = settings.OPENAI_API_KEY
        self.base_url = settings.OPENAI_BASE_URL
        self.model = settings.OPENAI_MODEL
        
        # Detect provider from base URL or model name
        self.provider = self._detect_provider()
        
        # All requests use the main API (gpt-5-nano for orchestration/tools)
        self.models = {
            "main": settings.OPENAI_MODEL,
        }
    
    def _detect_provider(self) -> str:
        """Detect which provider is being used."""
        model_lower = self.model.lower()
        url_lower = self.base_url.lower()
        
        if "deepseek" in model_lower or "deepseek" in url_lower:
            return "deepseek"
        elif "qwen" in model_lower or "dashscope" in url_lower:
            return "qwen"
        elif "gpt" in model_lower or "openai" in url_lower:
            return "openai"
        else:
            return "openai-compatible"  # Generic compatible API
    
    async def chat(
        self,
        messages: list[dict],
        model_key: str = "main",
        tools: list[dict] | None = None,
        stream: bool = False,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> dict | AsyncIterator[dict]:
        """
        Send chat request to OpenAI or Ollama based on model_key.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            model_key: Key for which model to use (main=OpenAI, others=Ollama)
            tools: Optional list of tool definitions for function calling
            stream: Whether to stream the response
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            
        Returns:
            Response dict or async iterator of chunks if streaming
        """
        # All requests go to main API (gpt-5-nano)
        return await self._chat_main_api(messages, tools, stream, temperature, max_tokens)
    
    async def _chat_main_api(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        stream: bool = False,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> dict:
        """Send chat request to main API (OpenAI-compatible).
        
        Works with OpenAI, DeepSeek, Qwen, and other compatible providers.
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "model": self.model,
            "messages": messages,
        }

        # GPT-5 series uses max_completion_tokens and only supports the default
        # temperature, so we omit the temperature field entirely.
        model_lower = self.model.lower()
        if "gpt-5" in model_lower:
            payload["max_completion_tokens"] = max_tokens
        else:
            payload["temperature"] = temperature
            payload["max_tokens"] = max_tokens
        
        # Add tools if provided (standard OpenAI format, supported by most providers)
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload
            )
            response.raise_for_status()
            data = response.json()
            
            # Convert response to standard format (works for all OpenAI-compatible APIs)
            choice = data.get("choices", [{}])[0]
            message = choice.get("message", {})
            
            return {
                "message": {
                    "role": message.get("role", "assistant"),
                    "content": message.get("content", ""),
                    "tool_calls": message.get("tool_calls", []),
                },
                "done": True,
                "provider": self.provider,
            }
    
    async def generate(
        self,
        prompt: str,
        model_key: str = "main",
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """
        Simple text generation without chat format.
        
        Args:
            prompt: The prompt text
            model_key: Which model to use
            system: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens
            
        Returns:
            Generated text
        """
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        
        response = await self.chat(
            messages=messages,
            model_key=model_key,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        
        return response.get("message", {}).get("content", "")
    
    async def chat_with_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        model_key: str = "main",
        temperature: float = 0.3,  # Lower temp for tool calling
    ) -> dict:
        """
        Chat with tool calling support.
        
        Returns dict with 'content' and optionally 'tool_calls'.
        """
        response = await self.chat(
            messages=messages,
            model_key=model_key,
            tools=tools,
            temperature=temperature,
        )
        
        message = response.get("message", {})
        return {
            "content": message.get("content", ""),
            "tool_calls": message.get("tool_calls", []),
            "role": message.get("role", "assistant"),
        }
    
    async def health_check(self) -> dict:
        """Check main API status."""
        result = {
            "status": "unknown",
            "provider": self.provider,
            "model": self.model,
        }
        
        # Check main API (OpenAI-compatible)
        if self.api_key:
            try:
                headers = {"Authorization": f"Bearer {self.api_key}"}
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(
                        f"{self.base_url}/models",
                        headers=headers
                    )
                    if response.status_code == 200:
                        result["status"] = "healthy"
                    else:
                        result["status"] = "error"
                        result["error_code"] = response.status_code
            except Exception as e:
                result["status"] = "error"
                result["error"] = str(e)
        else:
            result["status"] = "not_configured"
            result["message"] = "Set OPENAI_API_KEY in .env"
        
        return result


_llm_service: LLMService | None = None


def get_llm_service() -> LLMService:
    """Get or create LLM service instance.
    
    Note: Not using lru_cache to allow reloading config at runtime.
    """
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service


def reset_llm_service():
    """Reset the LLM service (e.g., after config changes)."""
    global _llm_service
    _llm_service = None
