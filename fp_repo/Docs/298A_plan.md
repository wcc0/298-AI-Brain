# CMPE 298A – AI-Powered Multi-Agent Workforce Assistant

**Updated: December 2025**

This document is the **single source of truth** for the 298A project focusing on a multi-agent architecture with task-specific SLMs, Slack integration, and a master LLM orchestrator.

---

## 0. High-Level Goal (Dec 2025)

Build a **multi-agent AI workforce assistant** that demonstrates:

1. **Task-Specific SLMs** - Fine-tuned small language models for specific tasks (meeting summarization, action item extraction)
2. **Master LLM Orchestrator** - A main LLM with LangGraph that controls specialized agents via tool calling
3. **Slack Integration** - Full two-way communication with Slack workspaces (messages, reactions, threads)
4. **RAG System** - PostgreSQL + pgvector for storing and retrieving meeting/task context
5. **Simple 3-Tab Frontend** - Chat (master chatbot), Meeting (transcript processing), Settings (Slack OAuth, global config)

**NOT in scope for 298A:** GitHub issues, task priority ML models, overdue risk prediction (removed to focus on core multi-agent demo).

---

## 1. Recommended Models (Dec 2025)

### 1.1 Main Orchestrator LLM (Master Agent)

| Model | Size | Tool Calling | Why |
|-------|------|--------------|-----|
| **Qwen3:8b** | 8B | ✅ Native | Best balance of reasoning + tool calling, Hermes-style function calling |
| **Llama 3.1:8b-instruct** | 8B | ✅ Native | Excellent tool calling, wide Ollama support |
| **Qwen2.5:14b** | 14B | ✅ Native | Better reasoning if hardware allows |

**Recommendation:** Start with `qwen3:8b` via Ollama - excellent tool calling, fast inference, 8GB RAM.

### 1.2 Task-Specific SLMs (Specialized Agents)

| Agent | Recommended Model | Task |
|-------|-------------------|------|
| **Meeting Summarizer** | `qwen2.5:7b` or fine-tuned | Condense meeting transcripts |
| **Action Item Extractor** | `qwen2.5:7b` or fine-tuned | Extract action items with owner/deadline |
| **Slack Agent** | `mistral:7b-instruct` | Handle Slack message parsing and responses |

### 1.3 Embedding Model for RAG

| Model | Dimension | Use |
|-------|-----------|-----|
| **BAAI/bge-m3** | 1024 | Multi-lingual, excellent for semantic search |
| **nomic-embed-text** | 768 | Faster, good for English-only |

**Download via Ollama:**
```bash
# Main orchestrator
ollama pull qwen3:8b

# Task-specific agents
ollama pull qwen2.5:7b
ollama pull mistral:7b-instruct

# Embeddings
ollama pull nomic-embed-text
```

---

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           FRONTEND (React + TS)                         │
│  ┌─────────────┐  ┌─────────────────┐  ┌─────────────────────────────┐  │
│  │  Chat Tab   │  │  Meeting Tab    │  │  Settings Tab               │  │
│  │  (Master)   │  │  (Transcripts)  │  │  (Slack OAuth, Config)      │  │
│  └──────┬──────┘  └───────┬─────────┘  └─────────────┬───────────────┘  │
└─────────┼─────────────────┼──────────────────────────┼──────────────────┘
          │                 │                          │
          ▼                 ▼                          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        BACKEND (FastAPI)                                │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                    LangGraph Orchestrator                         │   │
│  │  ┌─────────────┐                                                  │   │
│  │  │ Master LLM  │◄─────── Tool Definitions ──────────────────────┐ │   │
│  │  │ (Qwen3:8b)  │         (Functions for each agent)             │ │   │
│  │  └──────┬──────┘                                                │ │   │
│  │         │ Decides which agent to call                           │ │   │
│  │         ▼                                                       │ │   │
│  │  ┌──────────────────────────────────────────────────────────┐   │ │   │
│  │  │                    Agent Router                           │   │ │   │
│  │  └──────┬────────────┬────────────┬────────────┬────────────┘   │ │   │
│  │         │            │            │            │                │ │   │
│  │         ▼            ▼            ▼            ▼                │ │   │
│  │  ┌───────────┐ ┌───────────┐ ┌───────────┐ ┌───────────────┐   │ │   │
│  │  │ Summarizer│ │Action Item│ │  Slack    │ │  RAG Search   │   │ │   │
│  │  │  Agent    │ │  Agent    │ │  Agent    │ │   Agent       │   │ │   │
│  │  │(qwen2.5:7)│ │(qwen2.5:7)│ │(mistral:7)│ │ (embeddings)  │   │ │   │
│  │  └─────┬─────┘ └─────┬─────┘ └─────┬─────┘ └───────┬───────┘   │ │   │
│  │        │             │             │               │           │ │   │
│  └────────┼─────────────┼─────────────┼───────────────┼───────────┘ │   │
│           │             │             │               │             │   │
│           ▼             ▼             ▼               ▼             │   │
│  ┌─────────────────────────────────────────────────────────────────┐│   │
│  │                    Data Layer                                    ││   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  ││   │
│  │  │ PostgreSQL  │  │   Slack     │  │  Local File Storage     │  ││   │
│  │  │ + pgvector  │  │    API      │  │  (Transcripts, Models)  │  ││   │
│  │  └─────────────┘  └─────────────┘  └─────────────────────────┘  ││   │
│  └─────────────────────────────────────────────────────────────────┘│   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Project Structure (Clean)

```
FP/
├── backend/
│   ├── __init__.py
│   ├── main.py                    # FastAPI app entry
│   ├── config.py                  # Environment & settings
│   ├── agents/                    # Multi-agent system
│   │   ├── __init__.py
│   │   ├── orchestrator.py        # LangGraph master orchestrator
│   │   ├── summarizer_agent.py    # Meeting summarization agent
│   │   ├── action_item_agent.py   # Action item extraction agent
│   │   ├── slack_agent.py         # Slack communication agent
│   │   └── rag_agent.py           # RAG search agent
│   ├── tools/                     # Tool definitions for agents
│   │   ├── __init__.py
│   │   ├── meeting_tools.py
│   │   ├── slack_tools.py
│   │   └── search_tools.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── llm_service.py         # Ollama LLM wrapper
│   │   ├── embedding_service.py   # Embedding generation
│   │   ├── slack_service.py       # Slack API client
│   │   └── db_service.py          # PostgreSQL + pgvector
│   ├── models/                    # Pydantic models
│   │   ├── __init__.py
│   │   ├── meeting.py
│   │   ├── message.py
│   │   └── agent.py
│   └── routers/                   # API routes
│       ├── __init__.py
│       ├── chat.py
│       ├── meetings.py
│       ├── slack.py
│       └── settings.py
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   ├── components/
│   │   │   ├── ChatView.tsx       # Master chatbot (Tab 1)
│   │   │   ├── MeetingView.tsx    # Meeting processing (Tab 2)
│   │   │   ├── SettingsView.tsx   # Settings & Slack OAuth (Tab 3)
│   │   │   └── ui/                # shadcn/ui components
│   │   ├── lib/
│   │   │   ├── api.ts
│   │   │   └── utils.ts
│   │   └── hooks/
│   │       └── useChat.ts
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
├── dags/                          # Airflow/Pipeline DAGs
│   ├── dag_finetune_summarizer.py
│   ├── dag_finetune_action_items.py
│   └── dag_data_pipeline.py
├── data/
│   ├── raw/
│   │   ├── meetings/              # Raw meeting transcripts
│   │   └── slack/                 # Slack message exports (for training)
│   ├── processed/                 # Cleaned data for training
│   │   ├── summarization/
│   │   └── action_items/
│   └── synthetic/                 # LLM-generated training data
├── models/                        # Trained/fine-tuned models
│   ├── summarizer/
│   ├── action_items/
│   └── adapters/                  # LoRA adapters
├── scripts/
│   ├── setup_ollama.py           # Download and configure models
│   ├── setup_postgres.py         # Setup PostgreSQL + pgvector
│   ├── generate_training_data.py # Generate synthetic training data
│   └── finetune_slm.py           # Fine-tuning script
├── Docs/
│   ├── 298A_plan.md              # This file
│   └── 298A_run_log.md
├── .env
├── .env.example
├── requirements.txt
└── README.md
```

---

## 4. Core Components Implementation

### 4.1 LangGraph Orchestrator

The master orchestrator uses LangGraph to:
1. Receive user queries from the Chat tab
2. Decide which specialized agent(s) to invoke via tool calling
3. Coordinate multi-step workflows (e.g., summarize meeting → extract action items → send to Slack)

**Key Features:**
- State management across conversation turns
- Tool definitions for each specialized agent
- Routing logic based on user intent

### 4.2 Specialized Agents

| Agent | Input | Output | Model |
|-------|-------|--------|-------|
| **Summarizer** | Meeting transcript | Structured summary (topics, decisions, next steps) | qwen2.5:7b |
| **Action Item Extractor** | Meeting transcript or summary | List of {task, owner, deadline, priority} | qwen2.5:7b |
| **Slack Agent** | User command + context | Slack API call (send message, react, reply thread) | mistral:7b |
| **RAG Agent** | Query | Retrieved context from meetings/messages | embeddings + pgvector |

### 4.3 Slack Integration

Full two-way Slack integration:
- **OAuth 2.0** flow for workspace connection
- **Read:** Channels, messages, threads, reactions, user info
- **Write:** Send messages, add reactions, reply to threads
- **Events:** Real-time webhooks for new messages (optional for 298A)

### 4.4 RAG System

- **Embeddings:** nomic-embed-text or BGE-M3 via Ollama
- **Storage:** PostgreSQL 17 + pgvector
- **Hybrid Search:** Full-text + vector similarity
- **Indexing:** Meeting transcripts, Slack messages, action items

---

## 5. Training Task-Specific Models

### 5.1 Training Data Strategy

**Option 1: Synthetic Data Generation (Fastest)**
- Use GPT-4/Claude to generate high-quality training pairs
- Meeting transcript → Summary pairs
- Meeting transcript → Action items pairs
- ~500-1000 examples per task is sufficient for LoRA fine-tuning

**Option 2: Public Datasets**
- AMI/ICSI meeting corpus (for summarization)
- DialogSum, SAMSum (for dialogue summarization)

### 5.2 Fine-Tuning Approach (Recommended for 298A)

**LoRA/QLoRA Fine-Tuning** on base models:
- Less compute intensive (can run on single GPU or even CPU with quantization)
- Preserves base model capabilities
- Small adapter files (~10-100MB)

**Training Pipeline:**
```
1. Generate/collect training data → data/processed/
2. Format as instruction-tuning JSONL
3. Run LoRA fine-tuning script
4. Save adapter to models/adapters/
5. Load base model + adapter in agent
```

### 5.3 Quick Training Commands

```bash
# Generate synthetic training data
python scripts/generate_training_data.py --task summarization --count 500

# Fine-tune summarizer (LoRA)
python scripts/finetune_slm.py \
  --base-model qwen2.5:7b \
  --task summarization \
  --data data/processed/summarization/train.jsonl \
  --output models/adapters/summarizer-lora

# Fine-tune action item extractor
python scripts/finetune_slm.py \
  --base-model qwen2.5:7b \
  --task action_items \
  --data data/processed/action_items/train.jsonl \
  --output models/adapters/action-items-lora
```

---

## 6. Development Phases (4-Week Sprint)

### Week 1: Foundation
- [ ] Set up clean project structure
- [ ] Install Ollama and pull models (qwen3:8b, qwen2.5:7b, mistral:7b)
- [ ] Create basic FastAPI backend with health endpoints
- [ ] Set up PostgreSQL + pgvector
- [ ] Create LangGraph orchestrator skeleton

### Week 2: Core Agents
- [ ] Implement Summarizer Agent
- [ ] Implement Action Item Agent
- [ ] Implement RAG Agent with pgvector
- [ ] Create tool definitions for master LLM
- [ ] Test agent routing logic

### Week 3: Slack + Frontend
- [ ] Implement Slack OAuth flow
- [ ] Create Slack service (read/write messages)
- [ ] Implement Slack Agent
- [ ] Build 3-tab React frontend
- [ ] Connect frontend to backend APIs

### Week 4: Training + Polish
- [ ] Generate synthetic training data
- [ ] Fine-tune task-specific models (if time permits)
- [ ] Integration testing
- [ ] Documentation and demo preparation
- [ ] Deploy to cloud (optional)

---

## 7. API Endpoints

### Chat (Master Orchestrator)
```
POST /api/chat
  Body: { "message": "string", "conversation_id": "string" }
  Response: { "response": "string", "agent_calls": [...], "sources": [...] }
```

### Meetings
```
POST /api/meetings/upload
  Body: FormData with transcript file
  Response: { "meeting_id": "string", "status": "processing" }

POST /api/meetings/{id}/summarize
  Response: { "summary": {...}, "action_items": [...] }

GET /api/meetings
  Response: { "meetings": [...] }
```

### Slack
```
GET /api/slack/auth
  Response: Redirect to Slack OAuth

GET /api/slack/callback
  Query: code, state
  Response: { "connected": true, "workspace": "..." }

GET /api/slack/channels
  Response: { "channels": [...] }

GET /api/slack/messages/{channel_id}
  Response: { "messages": [...] }

POST /api/slack/send
  Body: { "channel": "string", "message": "string", "thread_ts": "string?" }
  Response: { "sent": true, "ts": "..." }
```

### Settings
```
GET /api/settings
POST /api/settings
  Body: { "slack_connected": bool, "default_model": "string", ... }
```

---

## 8. Environment Configuration

```env
# .env
# Ollama
OLLAMA_HOST=http://localhost:11434
OLLAMA_MAIN_MODEL=qwen3:8b
OLLAMA_SUMMARIZER_MODEL=qwen2.5:7b
OLLAMA_ACTION_ITEM_MODEL=qwen2.5:7b
OLLAMA_SLACK_MODEL=mistral:7b-instruct
OLLAMA_EMBED_MODEL=nomic-embed-text

# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=ai_workforce_298a
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password

# Slack
SLACK_CLIENT_ID=your_client_id
SLACK_CLIENT_SECRET=your_client_secret
SLACK_REDIRECT_URI=http://localhost:8000/api/slack/callback

# App
APP_SECRET_KEY=your_secret_key
DEBUG=true
```

---

## 9. 298A Requirements Mapping

| Requirement | How We Address It |
|-------------|-------------------|
| **Data Pipeline** | DAGs for processing meeting transcripts, generating embeddings |
| **ML Models** | Fine-tuned SLMs for summarization & action items |
| **LLM Integration** | Ollama-served models with tool calling |
| **Multi-Agent System** | LangGraph orchestrator with specialized agents |
| **External Integration** | Full Slack API integration |
| **RAG** | PostgreSQL + pgvector for context retrieval |
| **Web Application** | React frontend + FastAPI backend |
| **Documentation** | This plan + run log + demo guide |

---

## 10. Bottlenecks & Mitigations

| Bottleneck | Risk | Mitigation |
|------------|------|------------|
| Model fine-tuning time | Medium | Use pre-trained models first, fine-tune as enhancement |
| Slack API rate limits | Low | Implement caching and rate limiting |
| GPU for training | Medium | Use QLoRA (4-bit) or cloud GPU for training |
| Context length limits | Low | Use chunking + summarization for long transcripts |
| Tool calling reliability | Medium | Implement fallback logic and validation |

---

## 11. Demo Script (298A Final)

1. **Settings Tab:** Connect to Slack workspace via OAuth
2. **Meeting Tab:** Upload a meeting transcript
   - Show summarization by Summarizer Agent
   - Show action items extracted by Action Item Agent
3. **Chat Tab:** Ask master chatbot:
   - "What were the key decisions from the last meeting?"
   - "Send a summary to #general channel on Slack"
   - "What action items are assigned to John?"
4. **Show agent routing:** Display which agents were called for each query

---

## 12. Next Steps (Start Here)

1. Run `scripts/setup_ollama.py` to download required models
2. Run `scripts/setup_postgres.py` to set up database
3. Start backend: `uvicorn backend.main:app --reload`
4. Start frontend: `cd frontend && npm run dev`
5. Test basic chat with master orchestrator
6. Incrementally add agents and features

---

*This plan is designed for a 4-week implementation sprint. Adjust scope based on available time and resources.*
