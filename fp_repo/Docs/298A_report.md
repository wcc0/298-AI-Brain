# 298A Final Report – AI Brain: Workforce Assistant with Slack + Meetings + Cloud DAG

## 1. Introduction

This report documents the design, implementation, training, and deployment of **AI Brain – Workforce Assistant**, built as part of course 298A. The system augments knowledge workers by:

- Summarizing meetings and extracting structured action items.
- Searching across meetings and Slack messages.
- Providing a unified conversational interface that routes queries to specialized agents.
- Maintaining a production-style data pipeline from Slack → Postgres (Supabase) using an Airflow DAG deployed on AWS EC2.

The project covers end-to-end work: model training with QLoRA, backend agent architecture, frontend UX, database schema design, and cloud deployment.

---

## 2. System Architecture Overview

### 2.1 High-Level Components

The system is composed of four major layers:

1. **Frontend (React + TypeScript)**
   - Single-page interface with three main views: Chat, Meetings, Slack.
   - Communicates with the backend via REST APIs under `/api/*` routes.

2. **Backend (FastAPI, async)**
   - Services for database access, Slack integration, embeddings, and LLM access.
   - An Orchestrator agent that routes user queries to task-specific agents.

3. **Data & Models**
   - Supabase Postgres with pgvector as the unified data store.
   - Slack and meeting content stored as text plus embeddings.
   - LLM fine-tuned using QLoRA to handle multi-tool workflows.

4. **Cloud DAG (Airflow on EC2)**
   - Airflow 2.9.3 running on an EC2 instance.
   - `slack_sync_dag` ingests Slack channels and messages into Supabase.
   - DAG runs only on manual trigger, with minimal dependencies.

A single Supabase project serves as the database for both the local backend and the EC2-hosted DAG, ensuring that newly ingested Slack data is immediately visible to the application.

### 2.2 Technology Stack

- **Frontend:** React + TypeScript + Vite, TailwindCSS, shadcn/ui components, lucide-react icons.
- **Backend:** FastAPI (Python 3.9+), async/await, `asyncpg` for Postgres, `sentence-transformers` for embeddings.
- **Database:** Supabase Postgres with `pgvector` extension.
- **Model training:** QLoRA fine-tuning of Gemma 3n summarizer and action-items models in Colab (Unsloth).
- **LLM runtime:** OpenAI-compatible `LLMService` for chat + tool calling (GPT-4/5–style APIs), plus local Ollama-hosted Gemma 3n models (`gemma3n-summarizer`, `gemma3n-action-items`) for meeting summarization and action item extraction.
- **Cloud & Orchestration:** AWS EC2 (Amazon Linux 2023), Apache Airflow (SequentialExecutor), tmux for long-running processes.

---

## 3. Data Sources and Schema Design

### 3.1 Data Sources

- **Meetings**
  - Source: Human meeting transcripts (Zoom/Meet exports or manually added text).
  - Each record includes title, project, transcript, summary, and structured action items.

- **Slack**
  - Source: Slack workspace via a bot token.
  - Data pulled via Slack Web API:
    - Channel list (public and private where the bot is present).
    - Channel message history, including edits, deletions, reactions, and files.
    - Threaded replies.

### 3.2 Postgres Schema

All tables are created and managed via `backend/services/db_service.py`.

Key tables:

- **meetings**
  - `meeting_id`: external identifier.
  - `title`, `project`, `transcript`, `summary`.
  - `action_items`: JSONB field storing extracted tasks.
  - `embedding`: `vector` column for semantic search.

- **meeting_chunks**
  - Chunked transcript segments with embeddings for fine-grained RAG.

- **slack_messages**
  - `channel_id`, `message_ts`, `user_id`, `text`, `thread_ts`.
  - `embedding`: vector for semantic search (computed only in app path).
  - `is_deleted`, `edited_at`.
  - `reactions`: JSONB (normalized from Slack reactions).
  - `files`: JSONB (Slack attachments metadata).
  - `raw`: JSONB storing the full Slack payload.

- **slack_channels**
  - `channel_id`, `name`, `is_private`, timestamps.

- **action_items**
  - Separate table for action items extracted from meetings.

- **settings**
  - `key`: e.g., `"slack_sync_state"`.
  - `value`: JSONB blob containing DAG state.

- **chat_conversations** and **chat_messages**
  - Conversations and messages for the master chat UI.
  - `tool_calls` and `sources` stored as JSONB, recording which tools and data sources were used.

The schema is optimized for:

- RAG over both meetings and Slack.
- Incremental Slack ingestion with idempotent upserts.
- Maintaining chat history, including tool-call metadata, for future analysis.

Indexes and constraints:

- `idx_meeting_chunks_embedding` and `idx_slack_messages_embedding` (`ivfflat` over `vector` columns) for fast cosine-similarity search.
- `UNIQUE(channel_id, message_ts)` on `slack_messages` so Slack upserts from both the app and the DAG remain idempotent.
- Foreign keys from `meeting_chunks` and `action_items` to `meetings(meeting_id)` to keep derived data tied to its source meeting.

---

## 4. Model Training and QLoRA Fine-Tuning

### 4.1 Objectives

The project targets a **model stack** that can:

1. Summarize meetings into concise natural language summaries.
2. Extract structured action items (task, owner, deadline, priority, status) from transcripts.
3. Route user questions to appropriate tools (Slack search, meeting search, etc.).
4. Combine retrieved context into clear answers.

In the final implementation these responsibilities are split between:

- A **generic OpenAI-compatible chat model** (via `LLMService`) that handles conversation, tool calling, and reasoning over retrieved context.
- **Gemma 3n QLoRA models** (via `OllamaGemmaService`) that specialize in meeting summarization and action-item extraction.

### 4.2 Models Trained and Evaluated

Over the course of 298A we experimented with several open-weight families:

- **Gemma 3n** (primary SLM family for meetings)
- **Qwen 2.5** variants
- **Phi** family variants

All of these can be fine-tuned with QLoRA, but in practice the larger Qwen 2.5 and Phi models were **too heavy to run reliably on the local Mac** (CPU + RAM limits) once fine-tuned, especially when multiple agents and the rest of the stack were also running.

To keep inference practical while still owning the weights, we standardized on **Gemma 3n** for task-specific models:

- A **Gemma 3n summarizer model** fine-tuned to produce rich natural-language meeting summaries.
- A **Gemma 3n action-items model** fine-tuned to output structured action items.

Both Gemma 3n models were:

1. Fine-tuned with QLoRA in Colab using the Unsloth tooling.
2. Saved as merged, inference-ready HuggingFace models.
3. Exported to **GGUF** format and quantized (Q4_K_M) for local use.
4. Registered as **Ollama models** (`gemma3n-summarizer`, `gemma3n-action-items`).

On the backend, these Ollama-hosted Gemma 3n models are accessed through `backend/services/ollama_gemma_service.py` (the `OllamaGemmaService`), which is used by the `SummarizerAgent` and the action-item extraction path. Heavier Qwen 2.5 and Phi variants remain available for future experimentation but are **not part of the deployed inference stack** due to hardware constraints.

### 4.3 QLoRA Approach

Fine-tuning is performed using **QLoRA**:

- Base model: Gemma 3n checkpoints accessible from HuggingFace.
- Quantization: 4-bit quantization of base weights to fit within Colab GPU memory.
- LoRA adapters: low-rank matrices added to attention modules; only adapters are trained.

Training is documented in notebooks:

- `notebooks/Training_QLoRA_Colab.ipynb`
- `notebooks/Training_QLoRA_Colab_Gemma2Tasks.ipynb`

These notebooks:

- Load and tokenize instruction-style examples.
- Use chat templates compatible with the chosen base model.
- Train for a fixed number of epochs with optimizer and scheduler settings tuned for Colab.

### 4.4 Training Data Design

Training data consists of:

- **Meeting summarization examples**
  - Input: meeting transcript.
  - Output: summary + bullet list of action items.

- **Slack + RAG examples**
  - Inputs that require searching Slack and/or meetings.
  - Outputs that show the model how to call tools, interpret results, and respond.

- **Tool-calling demonstrations**
  - Model is given tool definitions and example conversations where it chooses tools.
  - This shapes the model to be compatible with the runtime Orchestrator.

### 4.5 Integration into Backend

`backend/services/llm_service.py` exposes a generic **OpenAI-compatible** chat API:

- `chat_with_tools(messages, tools, model_key, temperature)`:
  - Packages the conversation for the model.
  - Passes tool schemas.
  - Parses returned tool calls and text.

- `health_check()`:
  - Verifies model or external API availability.

This service is configured via `OPENAI_BASE_URL` and `OPENAI_MODEL` and is typically pointed at GPT-4/5-class APIs for orchestration and tool use.

Separately, the QLoRA-trained Gemma 3n models are integrated through:

- `backend/services/ollama_gemma_service.py` (`OllamaGemmaService`), which calls the local Ollama HTTP API.
- `backend/agents/summarizer_agent.py` and `backend/agents/action_item_agent.py`, which use `OllamaGemmaService` to power meeting summarization and action-item extraction (both from the Meetings router and via Orchestrator tools).

The Orchestrator (see next section) depends on `LLMService` for chat + tools and delegates summarization/action-items work to the specialized Gemma-based agents.

---

## 5. Backend Services and Agents

### 5.1 Database Service

`backend/services/db_service.py` handles:

- Connection pooling with `asyncpg`.
- Schema creation (tables + pgvector extension).
- Meeting storage and retrieval.
- Slack channel/message upserts and queries.
- Hybrid and pure embedding-based search.
- Settings table operations.
- Chat conversation and message persistence.

Key implementation details:

- Uses `from __future__ import annotations` for Python 3.9 compatibility.
- Uses a permissive SSL context when connecting to Supabase (managed Postgres), suitable for development.
- Carefully JSON-encodes complex Python objects before inserting into JSONB columns:
  - `json.dumps(..., default=str)` for `tool_calls`, `sources`, and Slack `reactions`, `files`, and `raw`.

### 5.2 Slack Service

`backend/services/slack_service.py` provides a high-level interface to Slack:

- `get_channels()`
- `get_messages(channel_id, limit, oldest, latest)`
- `get_thread_replies(channel_id, thread_ts)`
- `send_message(channel_id, text, thread_ts)`
- `add_reaction(channel_id, message_ts, emoji)`
- `health_check()`

This service uses the Slack Web API with the configured bot token and is used by both live APIs and the Airflow ingestion logic (via a lighter wrapper).

### 5.3 Embedding Service

`backend/services/embedding_service.py` wraps `sentence-transformers`:

- `embed(text)` → list of floats.
- Embeddings are used for vector search over meetings and Slack.

The embedding service **is not** used on EC2 by the DAG; embeddings are computed in the main backend only.

### 5.4 Orchestrator Agent

`backend/agents/orchestrator.py` is the brain of the system:

- Maintains in-memory `ConversationState` objects keyed by `conversation_id`.
- On first message for a conversation, loads up to 20 previous messages from DB.
- Appends new user messages and sends the resulting history to `llm_service.chat_with_tools`.
- Receives a response that may include tool calls:
  - Slack tools: fetch Slack messages, send Slack messages.
  - Meeting tools: retrieve summaries, search transcripts, fetch action items.
- Executes tools, aggregates results, and adds a final assistant message.
- Persists both user and assistant messages into `chat_messages`, including serialized `tool_calls` and `sources`.

This leads to a multi-tool conversational experience in the frontend.

### 5.5 API Routers

Core routers:

- `backend/routers/chat.py`
  - POST `/api/chat`: main chatbot endpoint.
  - GET `/api/chat/conversations`: conversation list.
  - GET `/api/chat/conversations/{conversation_id}`: message history.
  - POST `/api/chat/conversations/{conversation_id}/rename`.
  - DELETE `/api/chat/{conversation_id}`: clear a conversation.

  The router normalizes `tool_calls` and `sources` back into arrays (decoding JSON strings where needed) so the frontend never breaks.

- `backend/routers/slack.py`
  - Live endpoints (`/status`, `/channels`, `/messages/{channel_id}`, `/send`, `/thread/...`).
  - Cache endpoints (`/cache/channels`, `/cache/channels/{channel_id}/messages`, `/cache/channels/{channel_id}/threads/{thread_ts}`) backed by Postgres.
  - Sync-state endpoint `/sync-state` returning the latest `slack_sync_state` from the settings table.

---

## 6. Frontend Implementation

### 6.1 Chat View

`frontend/src/components/ChatView.tsx`:

- Shows a sidebar of conversations and a main chat area.
- On mount, fetches `/api/chat/conversations` and loads the latest conversation.
- Allows starting new conversations and renaming/deleting them.
- Sends messages to `/api/chat` and renders:
  - Assistant responses.
  - Tool usage badges (which agents were invoked).
  - Source badges (e.g., meeting IDs, Slack channels).

Robustness improvements:

- Handles cases where `tool_calls` and `sources` were stored as JSON strings by having the backend normalize them.
- Prevents runtime errors like `msg.toolCalls.map is not a function`.

### 6.2 Slack View

`frontend/src/components/SlackView.tsx`:

- Left panel:
  - Fetches `/api/slack/cache/channels` and displays channels.
  - Shows sync state (last full and incremental sync times) via `/api/slack/sync-state`.

- Right panel:
  - Fetches `/api/slack/cache/channels/{channel_id}/messages?limit=300`.
  - Groups messages by thread, displays root messages and threaded replies.
  - Shows user, timestamp, edits, deletions, reactions, and files.

Key fixes:

- Backend normalization guarantees `reactions` and `files` are always arrays, preventing errors like `root.files.map is not a function` when some DB rows store JSON strings.

### 6.3 Meetings View

`frontend/src/components/MeetingView.tsx` implements the Meetings tab:

- **Upload & creation**
  - Upload `.txt` transcripts or paste raw text, along with a `title` and optional `project`.
  - Creates meetings via `/api/meetings` or `/api/meetings/upload`, which persist the record and index chunks for RAG.
  - Immediately triggers `/api/meetings/{id}/summarize` and `/api/meetings/{id}/action-items` so Gemma 3n (via Ollama) generates a summary and action items.

- **Meeting list & editing**
  - Lists recent meetings with created date, project badge, and a `Processed` badge once a summary exists.
  - Supports inline title editing and deletion via PATCH/DELETE endpoints.

- **Insights & Slack export**
  - Lets the user toggle between **Summary** and **Action Items** views for the selected meeting.
  - Parses action-item text into structured rows (task, owner, deadline, priority).
  - Fetches Slack channels from `/api/slack/channels` and allows sending the current summary or action items to one or more channels via `/api/slack/send`.

- **Global action-items board**
  - Uses `/api/meetings/action-items/board` to render an aggregate view of action items across meetings.

---

## 7. EC2 + Airflow + Slack Sync DAG

### 7.1 Goals

- Run Slack→DB ingestion in the cloud, independent of the main app.
- Use a **minimal dependency set** on EC2 (no sentence-transformers, no heavy ML).
- Make the DAG **manual-trigger only**, to avoid unwanted background load.
- Avoid touching main app code and routes, isolating DAG-specific logic.

### 7.2 EC2 Setup

Documented in `docs/ec2_airflow_slack_supabase.md`:

- EC2 instance: Amazon Linux 2023, `t3.small` (2 vCPU), 30 GB disk.
- Install:
  - System packages, Python 3.x, Git, tmux.
  - Airflow 2.9.3 via pip with `SequentialExecutor`.
- Clone the FP repo and configure `.env` with Supabase and Slack credentials.
- Set environment variables:
  - `AIRFLOW_HOME=/home/ec2-user/airflow`
  - `PYTHONPATH=/home/ec2-user/FP`
- Run `airflow webserver` and `airflow scheduler` in separate tmux sessions so they survive SSH disconnects.

### 7.3 DAG-Specific Services

To avoid heavy deps and collisions with the main app, two DAG-only services were created under `backend/dag_services`:

- `db_service_dag.py` (DagDatabaseService)
  - Connects to Supabase with asyncpg and SSL.
  - `save_slack_channels(channels)`
  - `save_slack_messages_raw(channel_id, messages)`
    - Inserts messages into `slack_messages` without computing embeddings.
    - JSON-encodes `reactions`, `files`, and full raw payload before inserting to JSONB columns.
  - `get_setting(key)` and `set_setting(key, value)` for the `settings` table.

- `slack_service_dag.py` (DagSlackService)
  - Minimal Slack client for DAG ingestion only.
  - Methods: `health_check`, `get_channels`, `get_messages`.

These services ensure the DAG does not import the main `embedding_service` or other heavy libraries.

### 7.4 DAG Definition and Logic

`dags/slack_sync_dag.py`:

- Imports DAG-specific services:

  ```python
  from backend.dag_services.slack_service_dag import get_slack_service as get_dag_slack_service
  from backend.dag_services.db_service_dag import get_db_service as get_dag_db_service
  ```

- Constants:
  - `INCREMENTAL_LOOKBACK_HOURS = 24`
  - `BATCH_SIZE = 500`

- **Full Sync** (`_full_sync_slack`):
  - Confirms Slack connectivity.
  - Fetches all channels and upserts them.
  - For each channel, pages through history and calls `save_slack_messages_raw`.
  - Tracks `total_messages` and records a new `slack_sync_state` in the `settings` table.

- **Incremental Sync** (`_incremental_sync_slack`):
  - Reads prior `slack_sync_state`.
  - Rescans a lookback window per channel using `oldest` parameter.
  - Updates `last_incremental_sync`, `last_run_mode`, `incremental_lookback_hours`, and `last_incremental_message_count`.

- **Entry point** (`sync_slack`):
  - Determines whether to run full or incremental based on whether a state exists and optional `full` flag.

- **Airflow DAG configuration**:

  - DAG is only defined if Airflow is installed.
  - `schedule_interval=None` to enforce manual triggering.
  - `start_date=datetime(2025, 1, 1)` and `catchup=False`.

### 7.5 Network Challenges and Fixes

Challenges encountered:

1. **Supabase direct DB endpoint was IPv6-only**
   - EC2 instance was IPv4-only.
   - Direct connections to `db.<project>.supabase.co:5432` failed with `[Errno 101] Network is unreachable`.
   - Fix:
     - Use Supabase **Session Pooler** / pooler host (e.g., `aws-1-us-east-1.pooler.supabase.com`) with an IPv4-compatible port.
     - Update `.env` on EC2 and confirm connectivity with `nc -vz <host> <port>`.

2. **JSONB encoding errors in asyncpg**
   - Initial attempts passed Python dicts directly to parameters cast as `::jsonb`.
   - Supabase’s asyncpg codec expected strings: `TypeError: expected str, got dict`.
   - Fix:
     - JSON-encode dicts and lists with `json.dumps(..., default=str)`.
     - Use `$param::jsonb` in SQL statements to cast encoded strings.
     - Apply this consistently to:
       - Slack `reactions`, `files`, and `raw`.
       - `settings.value` for `slack_sync_state`.

3. **Performance / Slowness During First Full Sync**
   - Full history sync on a `t3.small` is CPU-intensive, causing sluggish SSH and UI.
   - Mitigation:
     - Accept the cost for the first full run.
     - Ensure that `slack_sync_state` is successfully written so subsequent runs are incremental and much lighter.
     - Provide guidance on potentially reducing `BATCH_SIZE` or upsizing the instance if necessary.

### 7.6 EC2 + Airflow Guide

All steps are documented in `docs/ec2_airflow_slack_supabase.md`, including:

- EC2 provisioning.
- Airflow installation and environment configuration.
- Pulling the latest FP code from GitHub.
- Managing Airflow processes with tmux.
- Using the correct Supabase pooler host/port.
- Manually triggering and monitoring `slack_sync_dag`.

Note that this guide describes an earlier version of the DAG that imported `backend.services.*`. The final deployed DAG in this project instead uses the lightweight `backend.dag_services.db_service_dag` and `backend.dag_services.slack_service_dag`, while all EC2/Airflow/Supabase/Slack setup steps remain the same.

---

## 8. Debugging and Stability Improvements

Throughout the project, multiple issues were identified and fixed:

1. **500 Internal Server Error on chat**
   - Caused by invalid JSONB inserts for `tool_calls` and `sources`.
   - Fix: JSON-encode payloads before insertion; decode on read.

2. **TypeError on union type annotations under Python 3.9**
   - Fixed by adding `from __future__ import annotations` to multiple services.

3. **Unnecessary DAG imports of heavy ML libraries**
   - Fixed by creating `backend.dag_services` and refactoring the DAG to use only lightweight services.

4. **DAG auto-scheduling every 3 hours**
   - User requirement: manual-trigger only.
   - Fixed by setting `schedule_interval=None` in the DAG definition.

5. **Frontend crashes due to mismatched JSON shapes**
   - Chat: `msg.toolCalls.map is not a function`.
   - Slack: `root.files.map is not a function`.
   - Fix: routers normalize DB values to arrays/objects, frontend remains simple.

6. **Network unreachable to Supabase**
   - Diagnosed as IPv4 vs IPv6 incompatibility and resolved via Session Pooler.

7. **Settings JSONB writing errors from DAG**
   - Fixed with JSON-encoded values and `::jsonb` casts in `set_setting`.

---

## 9. Current Status and Future Work

### 9.1 Current Status

- **LLMs**:
  - `LLMService` using an OpenAI-compatible API for chat and tool calling in the Orchestrator.
  - QLoRA fine-tuned Gemma 3n models served via `OllamaGemmaService` for meeting summarization and action-item extraction.
- **Backend**: Orchestrator, services, and routers functioning; meeting and Slack data can be queried and used as context.
- **Database**: Supabase with pgvector storing meetings, Slack messages, action items, and chat history.
- **Frontend**: Chat, Meetings, and Slack views stable and robust.
- **DAG**: `slack_sync_dag` successfully imports Slack channels and messages into Supabase on EC2, with a usable sync state for the Slack tab.

### 9.2 Future Enhancements

- Add automatic quality evaluation for meeting summaries and action items.
- Extend DAG to optionally compute embeddings on a separate worker or batch job.
- Implement more advanced retrieval strategies (hybrid search tuned for Slack vs. meetings).
- Add multi-tenant support by partitioning data per workspace.
- Enhance observability with dashboards for DAG performance, error rates, and LLM usage.

---

## 10. Conclusion

This 298A project delivers a fully working **AI Workforce Assistant** that integrates LLMs, Slack, meeting transcripts, and a production-style data pipeline. It demonstrates:

- Practical LLM fine-tuning with QLoRA for domain-specific tasks.
- A modular backend with services and agents that can be extended.
- A user-friendly frontend that visualizes both chat and Slack/meeting context.
- Realistic cloud deployment using EC2, Supabase, and Airflow for scheduled (or manual) ingestion.

The resulting system is a strong foundation for further research and productization in AI-assisted knowledge work.
