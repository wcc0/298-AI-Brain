# CMPE 298A – Run Log

This file tracks the concrete steps, scripts, and commands we use so you can re‑run everything later.

> **Tip:** All commands below assume you are in the project root:
> `/Users/yashwanthreddy/Desktop/FP` and your virtualenv is activated: `source .venv/bin/activate`.

---

## 1. Environment Setup

- **Create and activate virtualenv** (if not already done)

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
```

- **Core Python deps used so far**

```bash
pip install pandas pyarrow numpy
pip install python-dotenv openai
pip install FlagEmbedding
```

> `FlagEmbedding` pulls in PyTorch, transformers, scikit‑learn, etc., which we use for embeddings and the action‑item model.

---

## 2. OpenAI configuration (.env)

- **Files:**
  - `.env.example` – template (no secrets)
  - `.env` – your real key and model name.

- **.env content (structure only, do NOT commit your real key):**

```bash
# Copy from .env.example and fill these:
OPENAI_API_KEY=your-openai-key-here
OPENAI_MODEL=gpt-5-nano
```

This is used by `scripts/generate_synthetic_meetings.py` via `python-dotenv`.

---

## 3. Real Meetings – AMI + ICSI Preprocessing

- **Script:** `scripts/preprocess_meetings.py`
  - Reads AMI `.txt` / `.trs` content and ICSI `.mrt` transcripts.
  - Skips obvious metadata files (`00README_*`, `MANIFEST_MANUAL`, `LICENCE`).
  - Parses ICSI `<Segment>` XML with `speaker`, `start_time`, `end_time`.

- **Command:**

```bash
python scripts/preprocess_meetings.py
```

- **Output:**
  - `data/curated/meetings/meetings_all.parquet`

---

## 4. Real Action-Sentence Dataset

- **Script:** `scripts/build_action_sentence_dataset.py`
  - Reads `meetings_all.parquet`.
  - Drops README / MANIFEST / LICENCE pseudo‑meetings.
  - Strips AMI timing / spurt metadata from the end of lines.
  - Filters markup / non‑alphabetic lines.

- **Command:**

```bash
python scripts/build_action_sentence_dataset.py --max-rows 500000
```

- **Output:**
  - `data/features/action_items/action_sentence_dataset.parquet`

---

## 5. Synthetic Meeting Generation

- **Script:** `scripts/generate_synthetic_meetings.py`
  - Uses OpenAI chat model (`OPENAI_MODEL` in `.env`) to create synthetic meetings with explicit action items.

- **Command:**

```bash
python scripts/generate_synthetic_meetings.py --num-meetings 20
```

- **Output:**
  - `data/raw/synthetic/meetings/synthetic_meetings.jsonl`

---

## 6. Synthetic Action-Sentence Dataset

- **Script:** `scripts/build_action_sentence_from_synthetic.py`
  - Reads `synthetic_meetings.jsonl`.
  - Flattens transcripts into sentences and labels them `is_action_item` based on the synthetic action items.

- **Command:**

```bash
python scripts/build_action_sentence_from_synthetic.py
```

- **Output:**
  - `data/features/action_items/action_sentence_synthetic.parquet`

---

## 7. Encoder Setup (BGE-M3)

- **Module:** `ml/encoders.py`
  - Wraps `BAAI/bge-m3` via `FlagEmbedding`.
  - Exposes `encode_sentences(texts: List[str]) -> np.ndarray` with L2‑normalised embeddings.

- **Dependency already installed:**

```bash
pip install FlagEmbedding
```

(No separate command needed for the module itself; it is imported by other scripts.)

---

## 8. Embedding Action Sentences

- **Script/Module:** `ml/embed_action_sentences.py`
  - Reads:
    - Real unlabeled dataset: `data/features/action_items/action_sentence_dataset.parquet`
    - Synthetic labeled dataset: `data/features/action_items/action_sentence_synthetic.parquet`
  - Writes:
    - Real embeddings: `data/features/action_items/action_sentence_embeddings.npy`
    - Synthetic embeddings: `data/features/action_items/action_sentence_synthetic_embeddings.npy`

- **Recommended commands:**

Embed **synthetic only** (fast, required for training):

```bash
python -m ml.embed_action_sentences --split synthetic --batch-size 32 --max-length 512
```

Optionally embed **real** later (slower, ~260k sentences):

```bash
python -m ml.embed_action_sentences --split real --batch-size 32 --max-length 512
```

Or both in one go (can be slow on CPU):

```bash
python -m ml.embed_action_sentences --split all --batch-size 32 --max-length 512
```

---

## 9. Train Action-Item Classifier (Synthetic)

- **Script/Module:** `ml/train_action_item_model.py`
  - Loads:
    - `action_sentence_synthetic.parquet`
    - `action_sentence_synthetic_embeddings.npy`
  - Trains logistic regression with `class_weight="balanced"`.
  - Prints classification metrics.
  - Saves model + metadata under `ml/models/action_item/`.

- **Command:**

```bash
python -m ml.train_action_item_model --test-size 0.2 --random-state 42
```

- **Typical output (example):**

```text
Classification report (test set):
              precision    recall  f1-score   support

           0     0.8571    0.7636    0.8077        55
           1     0.3810    0.5333    0.4444        15

    accuracy                         0.7143        70
   macro avg     0.6190    0.6485    0.6261        70
weighted avg     0.7551    0.7143    0.7299        70

ROC-AUC: 0.6339
```

- **Artifacts:**
  - `ml/models/action_item/action_item_logreg.joblib`
  - `ml/models/action_item/action_item_meta.json`

---

## 10. Action-Item Inference Helper

- **Script/Module:** `ml/infer_action_items.py`
  - Loads encoder + trained model.
  - Takes sentences and returns probability + predicted label.

- **Example command:**

```bash
python -m ml.infer_action_items \
  "I'll send the final report by Friday." \
  "We should refactor the payment service this sprint." \
  "Yesterday the server crashed unexpectedly." \
  "Can someone own updating the onboarding docs?"
```

- **Example output:**

```text
                                              sentence  prob_action_item  pred_label
0                I'll send the final report by Friday.          0.638564           1
1  We should refactor the payment service this sprint.          0.464314           0
2           Yesterday the server crashed unexpectedly.          0.428715           0
3        Can someone own updating the onboarding docs?          0.622705           1
```

You can also pass a file with one sentence per line:

```bash
python -m ml.infer_action_items --file sentences.txt --threshold 0.5
```

---

## 11. Task Priority Pipeline

### 11.1 Preprocess Raw GitHub Issues

- **Optional sampling step (for large CSVs):** `scripts/make_github_issues_sample.py`
  - Reads a large `github_issues.csv` from `data/raw/issues/github/github_issues.csv`.
  - Writes a mapped/sample CSV `github_issues_sample.csv` with the first *N* rows (for faster experiments).
  - Example command (used on Dec 4, 2025):

    ```bash
    python scripts/make_github_issues_sample.py --n-rows 50000
    ```

- **Script:** `scripts/preprocess_issues.py`
  - Reads raw GitHub issue dumps from `data/raw/issues/github/` (CSV or JSON).
  - Expects columns: `issue_id, title, body, labels, created_at, closed_at, state, repo`.
  - Normalizes timestamps and derives a coarse `derived_priority` from labels
    into `{low, medium, high, urgent}` using simple keyword rules.

- **Command:**

```bash
python scripts/preprocess_issues.py
```

- **Output:**
  - `data/curated/issues/issues_all.parquet`

> Before running, place one or more CSV/JSON files under
> `data/raw/issues/github/` with the expected columns.

### 11.2 Build task_priority_dataset

- **Script:** `scripts/build_task_priority_dataset.py`
  - Reads `issues_all.parquet`.
  - Filters to rows with valid `derived_priority ∈ {low, medium, high, urgent}`.
  - Creates `split` column with stratified `train` / `val` / `test`.

- **Command:**

```bash
python scripts/build_task_priority_dataset.py --test-size 0.15 --val-size 0.15 --random-state 42
```

- **Output:**
  - `data/features/task_priority/task_priority_dataset.parquet`

- **Example run (Dec 4, 2025):**

  ```text
  Wrote 7991 rows to data/features/task_priority/task_priority_dataset.parquet
  ```

### 11.3 Embed Tasks

- **Script/Module:** `ml/embed_tasks.py`
  - Reads `task_priority_dataset.parquet`.
  - Encodes `title + "\n\n" + body` using the shared encoder (BGE‑M3).
  - Writes `task_priority_embeddings.npy`.
- **Command (full dataset, CPU-friendly settings):**

```bash
python -m ml.embed_tasks --batch-size 32 --max-length 256
```

- You can increase `--max-length` (e.g., 512) for slightly more context at the cost of slower runs.

- **Output:**
  - `data/features/task_priority/task_priority_embeddings.npy`

- **Fast local experiment (subset of tasks):**

  - Example command (used on Dec 4, 2025):

    ```bash
    python -m ml.embed_tasks --batch-size 32 --max-length 256 --limit-rows 1000
    ```

  - This embeds only the first 1,000 tasks and overwrites `task_priority_embeddings.npy` with a 1000×D matrix.

### 11.4 Train Task Priority Model

- **Script/Module:** `ml/train_task_priority_model.py`
  - Loads `task_priority_dataset.parquet` and `task_priority_embeddings.npy`.
  - Encodes `derived_priority` into numeric classes.
  - Trains multinomial Logistic Regression with `class_weight="balanced"`.
   - If embeddings were generated with `--limit-rows`, the loader automatically truncates
     the dataframe to match the number of embedding rows (prints a warning).
  - Saves model + metadata under `ml/models/task_priority/`.

- **Command:**

```bash
python -m ml.train_task_priority_model --test-size 0.2 --random-state 42
```

- **Artifacts:**
  - `ml/models/task_priority/task_priority_logreg.joblib`
  - `ml/models/task_priority/task_priority_meta.json`

- **Example experiment (Dec 4, 2025, subset of 1,000 tasks):**

  - Embeddings were computed with:

    ```bash
    python -m ml.embed_tasks --batch-size 32 --max-length 256 --limit-rows 1000
    ```

  - Training command:

    ```bash
    python -m ml.train_task_priority_model --test-size 0.15 --random-state 42
    ```

  - The loader printed:

    ```text
    Warning: truncating task_priority_dataset from 7991 to 1000 rows to match embeddings.
    ```

  - Example classification report (test set, 150 samples):

    ```text
    Classification report (test set):
                  precision    recall  f1-score   support

            high     0.3939    0.8125    0.5306        16
             low     0.8941    0.6726    0.7677       113
          medium     0.3462    0.5294    0.4186        17
          urgent     0.1667    0.2500    0.2000         4

        accuracy                         0.6600       150
       macro avg     0.4502    0.5661    0.4792       150
    weighted avg     0.7593    0.6600    0.6877       150
    ```

---

## 12. Overdue Risk Pipeline

### 12.1 Build overdue_risk_dataset

- **Script:** `scripts/build_overdue_risk_dataset.py`
  - Reads `data/curated/issues/issues_all.parquet`.
  - Derives a binary `label_overdue` using simple keyword heuristics on `title + body`
    (e.g., "overdue", "past due", "late", "delayed", "deadline", "behind schedule").
  - Engineers basic tabular features:
    - Text length: `title_len`, `body_len`.
    - Time-related placeholders: `issue_age_days`, `time_to_close_days` (based on normalized timestamps where available).
  - Writes `overdue_risk_dataset.parquet`.

- **Command:**

```bash
python scripts/build_overdue_risk_dataset.py
```

- **Output (Dec 4, 2025):**

  ```text
  Wrote 50000 rows to data/features/overdue_risk/overdue_risk_dataset.parquet
  ```

### 12.2 Train Overdue Risk Model

- **Script/Module:** `ml/train_overdue_risk_model.py`
  - Loads `overdue_risk_dataset.parquet`.
  - Uses numeric features `title_len`, `body_len`, `issue_age_days`, `time_to_close_days`.
  - Uses categorical features `derived_priority`, `repo`, `state`.
  - Pipeline:
    - `StandardScaler` on numeric features.
    - `OneHotEncoder(handle_unknown="ignore")` on categorical features.
    - Logistic Regression with `class_weight="balanced"`.
  - Supports an optional `--limit-rows` argument for quick experiments; if the limited subset has only
    one class in `label_overdue` but the full dataset has two, it falls back to using the full dataset.

- **Command (Dec 4, 2025, 10k-row subset):**

```bash
python -m ml.train_overdue_risk_model \
  --test-size 0.2 \
  --random-state 42 \
  --limit-rows 10000
```

- **Example output (test set of 2,000 samples):**

```text
Classification report (test set):
              precision    recall  f1-score   support

           0     0.9522    0.9411    0.9466      1884
           1     0.1957    0.2328    0.2126       116

    accuracy                         0.9000      2000
   macro avg     0.5739    0.5869    0.5796      2000
weighted avg     0.9083    0.9000    0.9040      2000

ROC-AUC: 0.7291
PR-AUC: 0.1748

Saved overdue-risk model to ml/models/overdue_risk/overdue_risk_logreg.joblib
Saved metadata to ml/models/overdue_risk/overdue_risk_meta.json
```

- **Artifacts:**
  - `ml/models/overdue_risk/overdue_risk_logreg.joblib`
  - `ml/models/overdue_risk/overdue_risk_meta.json`

---

## 13. Airflow DAGs (Local Pipeline Orchestration)

We created local Airflow DAGs to orchestrate the full 298A pipeline:

### 13.1 DAG Files

Located in `dags/`:

- **`dag_preprocess_data.py`** – Preprocesses raw meetings and issues.
- **`dag_feature_engineering.py`** – Builds feature datasets and embeddings.
- **`dag_model_training.py`** – Trains all three ML models.
- **`dag_full_pipeline.py`** – Master DAG: preprocess → features → train.

### 13.2 Running Airflow Locally

```bash
# Set AIRFLOW_HOME to the project dags folder
export AIRFLOW_HOME=/Users/yashwanthreddy/Desktop/FP

# Initialize the database (first time only)
airflow db init

# Start the webserver and scheduler in separate terminals
airflow webserver --port 8080
airflow scheduler
```

Then access `http://localhost:8080` to trigger DAGs manually.

---

## 14. AI Brain Backend with LLM Integration

### 14.1 Enhanced AI Brain Service

**Location:** `backend/ai_brain/`

**Files:**
- `main.py` – FastAPI app with ML + LLM endpoints.
- `llm.py` – Ollama integration for LLM calls.

**Endpoints (ML models):**
- `GET /health` – Health check.
- `POST /detect_action_items` – Classifier-based action item detection.
- `POST /predict_task_priority` – Priority prediction using BGE-M3 embeddings.
- `POST /predict_overdue_risk` – Overdue risk prediction.

**Endpoints (LLM-powered via Ollama):**
- `GET /llm/health` – Check Ollama status and available models.
- `POST /summarize_meeting` – Summarize meeting transcripts.
- `POST /extract_action_items_llm` – Extract action items with owner/deadline using LLM.
- `POST /assistant_query` – RAG-style assistant query.

### 14.2 Running the AI Brain

```bash
# Ensure Ollama is running with a model (e.g., qwen3:8b)
ollama serve

# Start the AI Brain backend
cd /Users/yashwanthreddy/Desktop/FP
uvicorn backend.ai_brain.main:app --reload --port 8000
```

### 14.3 Dependencies

```bash
pip install fastapi uvicorn httpx
```

---

## 15. React Frontend (Vite + TypeScript + Tailwind)

### 15.1 Project Structure

```
frontend/
├── package.json
├── tsconfig.json
├── vite.config.ts
├── tailwind.config.js
├── postcss.config.js
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── index.css
    ├── lib/
    │   ├── api.ts          # API client for AI Brain
    │   └── utils.ts        # Tailwind utilities
    └── components/
        ├── MeetingsView.tsx     # Meeting summarization + action items
        ├── TasksView.tsx        # Task priority + overdue risk analysis
        ├── AssistantView.tsx    # AI chat assistant
        ├── StatusBar.tsx        # API/LLM status indicators
        └── ui/                  # shadcn/ui components
            ├── button.tsx
            ├── card.tsx
            ├── tabs.tsx
            ├── badge.tsx
            ├── input.tsx
            └── textarea.tsx
```

### 15.2 Setup and Running

```bash
cd /Users/yashwanthreddy/Desktop/FP/frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

Then open `http://localhost:3000`.

### 15.3 Features

- **Meetings Tab:** Paste transcripts → summarize with LLM → extract action items.
- **Tasks Tab:** Analyze tasks → predict priority (ML) + overdue risk (ML).
- **Assistant Tab:** Chat with AI assistant (LLM-powered).
- **Status Bar:** Real-time API and LLM health indicators.

---

## 16. Pipeline Runner (Airflow Alternative)

Since Airflow 2.x requires Python < 3.13 and the project uses Python 3.13, we created a custom pipeline runner that mimics Airflow functionality.

**Location:** `scripts/pipeline_runner.py`

### 16.1 Usage

```bash
# Run full pipeline (preprocess → features → train)
python scripts/pipeline_runner.py --pipeline full

# Run specific pipelines
python scripts/pipeline_runner.py --pipeline preprocess
python scripts/pipeline_runner.py --pipeline features
python scripts/pipeline_runner.py --pipeline train

# Continue on failure
python scripts/pipeline_runner.py --pipeline full --no-fail-fast
```

### 16.2 Features

- Dependency-based task execution (like Airflow)
- Status tracking (pending, running, success, failed, skipped)
- Fail-fast mode with optional override
- Summary report at the end

---

## 17. PostgreSQL + pgvector Setup

**Location:** `scripts/setup_postgres.py`

### 17.1 Database Setup

```bash
# Create database and tables
python scripts/setup_postgres.py --create-db --create-tables

# Load embeddings into database
python scripts/setup_postgres.py --load-embeddings

# Run all steps
python scripts/setup_postgres.py --all
```

### 17.2 Tables Created

- **meetings** – Meeting transcripts with embeddings
- **meeting_sentences** – Individual sentences for action item detection
- **tasks** – GitHub issues with priority and embeddings
- **action_items** – Extracted action items from meetings

### 17.3 Indexes

- Full-text search indexes (GIN) for hybrid search
- Vector indexes (IVFFlat) when pgvector is available

**Note:** pgvector requires matching PostgreSQL version. If unavailable, FLOAT8[] is used as fallback.

---

## 18. LoRA Fine-tuning

**Location:** `ml/finetune_lora.py`

### 18.1 Usage

```bash
# Fine-tune for action item classification
python -m ml.finetune_lora --task action_item --epochs 3 --limit-rows 5000

# Fine-tune for task priority prediction
python -m ml.finetune_lora --task task_priority --epochs 3 --limit-rows 5000

# Fine-tune for overdue risk prediction
python -m ml.finetune_lora --task overdue_risk --epochs 3 --limit-rows 5000
```

### 18.2 Configuration

- **Base model:** `microsoft/deberta-v3-small` (default)
- **LoRA rank (r):** 16
- **LoRA alpha:** 32
- **Dropout:** 0.1
- **Target modules:** query_proj, key_proj, value_proj, dense

### 18.3 Output

Models saved to `ml/models/{task}_lora/`:
- `adapter_model.safetensors` – LoRA weights
- `adapter_config.json` – LoRA configuration
- `metadata.json` – Training metrics and hyperparameters

---

## 19. Final Verification

### 19.1 Services Running

| Service | URL | Status |
|---------|-----|--------|
| AI Brain Backend | http://localhost:8000 | ✅ Running |
| React Frontend | http://localhost:3001 | ✅ Running |
| Ollama LLM | http://localhost:11434 | ✅ Running (qwen3:8b, gemma3:4b) |
| PostgreSQL | localhost:5432 | ✅ Running (ai_brain_298a database) |

### 19.2 API Endpoints Verified

```bash
# Health check
curl http://localhost:8000/health
# {"status":"ok"}

# LLM health
curl http://localhost:8000/llm/health
# {"status":"ok","available_models":["qwen3:8b","gemma3:4b"],"default_model":"qwen3:8b"}
```

---

## 20. Notes & Next Steps

**Completed for 298A:**
- ✅ Data pipelines (meetings, synthetic, issues)
- ✅ Feature engineering datasets
- ✅ Classical baseline models (action items, priority, overdue risk)
- ✅ AI Brain backend with ML + LLM endpoints
- ✅ Pipeline runner (Airflow alternative)
- ✅ React frontend with Vite + TypeScript + Tailwind + shadcn/ui
- ✅ PostgreSQL database setup with hybrid search support
- ✅ LoRA fine-tuning scripts for all classification tasks

**For 298B:**
- Fine-tune models on full datasets
- Deploy to AWS (EC2, RDS with pgvector, S3)
- Add RAG-based retrieval with pgvector
- Implement real-time meeting transcription integration
- Write final 298A report

We will keep appending to this log as we implement further steps.
