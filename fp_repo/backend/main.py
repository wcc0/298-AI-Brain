"""
AI Workforce Assistant - Main FastAPI Application
Multi-agent system with LLM orchestration for meeting management and Slack integration.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.services.db_service import get_db_service
from backend.services.llm_service import get_llm_service
from backend.services.slack_service import get_slack_service
from backend.routers import agent_router, chat_router, meetings_router, slack_router, settings_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown."""
    # Startup
    print("🚀 Starting AI Workforce Assistant...")
    
    # Initialize database
    db = get_db_service()
    try:
        await db.init_pool()
        await db.setup_schema()
        print("✅ Database initialized")
    except Exception as e:
        print(f"⚠️ Database init failed: {e}")
    
    yield
    
    # Shutdown
    print("👋 Shutting down...")
    await db.close_pool()


app = FastAPI(
    title="AI Workforce Assistant",
    description="Multi-agent AI system for meeting management and Slack integration",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(agent_router)
app.include_router(chat_router)
app.include_router(meetings_router)
app.include_router(slack_router)
app.include_router(settings_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "AI Workforce Assistant",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    """Comprehensive health check."""
    # Lazy import embedding service to avoid loading sentence_transformers at startup
    from backend.services.embedding_service import get_embedding_service
    
    llm = get_llm_service()
    embeddings = get_embedding_service()
    db = get_db_service()
    slack = get_slack_service()
    
    return {
        "status": "healthy",
        "services": {
            "llm": await llm.health_check(),
            "embeddings": await embeddings.health_check(),
            "database": await db.health_check(),
            "slack": await slack.health_check(),
        }
    }


@app.get("/llm/health")
async def llm_health():
    """Simplified LLM health endpoint used by the frontend StatusBar.

    Returns a compact view over LLMService.health_check() so the
    frontend can show whether the orchestrator LLM is available and
    which logical models are configured.
    """
    llm = get_llm_service()
    health = await llm.health_check()
    status = "ok" if health.get("status") in {"healthy", "degraded"} else "error"
    available_models = list(llm.models.keys())
    default_model = llm.models.get("main", "")
    return {
        "status": status,
        "available_models": available_models,
        "default_model": default_model,
    }


@app.get("/api/models")
async def list_models():
    """List available models."""
    llm = get_llm_service()
    health = await llm.health_check()
    
    return {
        "status": health.get("status", "unknown"),
        "configured_models": llm.models,
        # Logical model keys are the main thing we care about here.
        "available_models": list(llm.models.keys()),
        # Keep missing_models for compatibility even though LLMService
        # no longer returns it directly.
        "missing_models": health.get("missing_models", []),
    }


@app.get("/slack/status")
async def slack_status_root():
    """Root-level Slack status alias.
    
    The primary Slack status endpoint is /api/slack/status (in the
    slack router), but some frontend or tooling calls /slack/status
    directly. This keeps both working and avoids 404s.
    """
    slack = get_slack_service()
    return await slack.health_check()


@app.get("/api/ollama/models/{model_name:path}")
async def check_ollama_model(model_name: str):
    """Check if a specific Ollama model is available locally.
    
    Used by the frontend Settings to verify that the Gemma 3n models
    for meeting summarization and action items are installed.
    """
    import httpx
    
    ollama_base = "http://localhost:11434"
    
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            # Try to get model info from Ollama
            resp = await client.post(
                f"{ollama_base}/api/show",
                json={"name": model_name}
            )
            if resp.status_code == 200:
                return {"model": model_name, "available": True}
            else:
                return {"model": model_name, "available": False, "error": "Model not found"}
    except Exception as e:
        return {"model": model_name, "available": False, "error": str(e)}


@app.get("/api/ollama/health")
async def ollama_health():
    """Check overall Ollama availability and list meeting models."""
    import httpx
    
    ollama_base = "http://localhost:11434"
    models_to_check = [
        settings.OLLAMA_SUMMARIZER_MODEL,
        settings.OLLAMA_ACTION_ITEMS_MODEL,
    ]
    results = []
    
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            # Check if Ollama is running
            try:
                await client.get(f"{ollama_base}/api/tags")
                ollama_running = True
            except Exception:
                ollama_running = False
            
            if not ollama_running:
                return {
                    "status": "error",
                    "message": "Ollama is not running",
                    "models": []
                }
            
            # Check each model
            for model_name in models_to_check:
                try:
                    resp = await client.post(
                        f"{ollama_base}/api/show",
                        json={"name": model_name}
                    )
                    results.append({
                        "name": model_name,
                        "available": resp.status_code == 200
                    })
                except Exception:
                    results.append({
                        "name": model_name,
                        "available": False
                    })
            
            all_available = all(r["available"] for r in results)
            return {
                "status": "ok" if all_available else "degraded",
                "message": "All models available" if all_available else "Some models missing",
                "models": results
            }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "models": []
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
    )
