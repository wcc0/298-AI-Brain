"""Services module for AI Workforce Assistant."""

# Use lazy imports to avoid heavy dependencies at startup


def get_llm_service():
    """Get the LLM service instance."""
    from .llm_service import get_llm_service as _get_llm_service
    return _get_llm_service()


def get_embedding_service():
    """Get the embedding service instance."""
    from .embedding_service import get_embedding_service as _get_embedding_service
    return _get_embedding_service()


def get_ollama_gemma_service():
    """Get the Ollama Gemma service instance."""
    from .ollama_gemma_service import get_ollama_gemma_service as _get_ollama_gemma_service
    return _get_ollama_gemma_service()


__all__ = [
    "get_llm_service",
    "get_embedding_service",
    "get_ollama_gemma_service",
]
