# CMPE 298A Final Project Plan
## AI Workforce Assistant - Multi-Agent Meeting Intelligence System

---

## Executive Summary

Build an end-to-end AI system for meeting intelligence using:
- **Hugging Face models** fine-tuned with QLoRA on AMI/ICSI meeting data
- **Multi-agent architecture** for task-specific processing
- **Cloud-deployed DAGs** (Apache Airflow) for training pipelines
- **Full-stack application** with React frontend + FastAPI backend

---

## 298A Requirements Checklist

| Requirement | How We Address It |
|-------------|-------------------|
| 1. Research state of the art | Multi-agent LLM systems, QLoRA fine-tuning, RAG |
| 2. Find datasets | AMI Corpus, ICSI Corpus (meeting transcripts) |
| 3. Data Pipeline + DW | Airflow DAGs, PostgreSQL + pgvector |
| 4. Improve state of the art | Task-specific SLMs vs. general LLMs |
| 5. Build prototype in Cloud | AWS deployment with GitHub CI/CD |
| 6. Document it | This plan + code documentation |

---

## Demo Requirements Coverage

### Demo 1: Data Extraction, Cleaning, Preprocessing ✅

| Requirement | Implementation |
|-------------|----------------|
| **Data Collection** | AMI Corpus (139 meetings), ICSI Corpus (75 meetings) |
| **Raw data sources** | XML transcripts (.mrt), text files (.txt, .trs) |
| **Parameters** | speaker, timestamp, utterance text, meeting_id |
| **Data Preprocessing** | `scripts/preprocess_meetings.py` |
| **Missing values** | Speaker imputation, timestamp handling |
| **Normalization** | Text cleaning, speaker name standardization |
| **Quality Assessment** | EDA notebook with visualizations |
| **Output format** | Parquet files in `data/curated/` |

**Deliverables:**
- `data/curated/meetings/meetings_all.parquet` - Preprocessed meeting data
- `notebooks/01_data_exploration.ipynb` - EDA visualizations

---

### Demo 2: Data Transformation + Cloud Pipeline ✅

| Requirement | Implementation |
|-------------|----------------|
| **Format conversion** | XML → Parquet, JSON training format |
| **Feature engineering** | Transcript chunking, speaker turns, embeddings |
| **Cloud service** | AWS (S3, MWAA Airflow) |
| **Storage** | S3 buckets + PostgreSQL RDS |
| **Compute** | AWS MWAA (Managed Airflow) |
| **Processing** | Pandas + HuggingFace Transformers |
| **Automation** | DAG-based training pipeline |
| **Monitoring** | Airflow logs + CloudWatch |

**DAGs:**
- `dags/dag_preprocess_data.py` - Data preprocessing pipeline
- `dags/dag_train_models.py` - Model training pipeline
- `dags/dag_evaluate_models.py` - Model evaluation pipeline

---

### Demo 3: Proof-of-Concept Model Development ✅

| Requirement | Implementation |
|-------------|----------------|
| **Data split** | 80/10/10 train/val/test with stratified sampling |
| **Model choice** | Qwen3-4B-Instruct-2507-FP8 (HuggingFace) |
| **Training method** | QLoRA (4-bit quantization + LoRA adapters) |
| **Cross-validation** | K-fold on training set |
| **Metrics** | ROUGE, BERTScore, Exact Match for action items |
| **Hyperparameter tuning** | Learning rate, LoRA rank, epochs |
| **Visualizations** | Training curves, confusion matrix, metrics plots |

**Models Trained:**
1. `summarizer-slm` - Meeting summarization
2. `action-item-slm` - Action item extraction
3. `slack-agent-slm` - Professional communication

---

## Technical Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (React)                          │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐                │
│  │  Chat Tab   │ │ Meeting Tab │ │ Settings Tab│                │
│  └─────────────┘ └─────────────┘ └─────────────┘                │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend                               │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                   Orchestrator Agent                         ││
│  │            (Routes queries to specialized agents)            ││
│  └─────────────────────────────────────────────────────────────┘│
│       │              │              │              │             │
│       ▼              ▼              ▼              ▼             │
│  ┌─────────┐   ┌─────────┐   ┌─────────┐   ┌─────────┐         │
│  │Summarizer│   │Action   │   │ Slack   │   │  RAG    │         │
│  │   SLM   │   │Item SLM │   │Agent SLM│   │ Agent   │         │
│  └─────────┘   └─────────┘   └─────────┘   └─────────┘         │
│       │              │              │              │             │
│       └──────────────┴──────────────┴──────────────┘             │
│                              │                                   │
│                              ▼                                   │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │              HuggingFace Model Server                        ││
│  │         (Fine-tuned QLoRA models served locally)             ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              PostgreSQL + pgvector (RAG Storage)                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## Model Training Strategy

### Base Model Selection

| Task | Base Model | Size | Why |
|------|------------|------|-----|
| Summarizer | `Qwen/Qwen3-4B-Instruct-2507-FP8` | 4B | Latest Qwen3, FP8 optimized |
| Action Items | `Qwen/Qwen3-4B-Instruct-2507-FP8` | 4B | Structured JSON output |
| Slack Agent | `microsoft/Phi-4-mini-flash-reasoning` | 3.8B | Latest Phi-4, reasoning optimized |

### Training Configuration (QLoRA)

```python
# QLoRA Config for fast training (<10 hours total)
qlora_config = {
    "r": 16,                    # LoRA rank
    "lora_alpha": 32,           # LoRA scaling
    "lora_dropout": 0.05,
    "target_modules": ["q_proj", "v_proj", "k_proj", "o_proj"],
    "bits": 4,                  # 4-bit quantization
    "double_quant": True,
}

training_config = {
    "max_samples": 500,         # Per task (reduced for speed)
    "epochs": 3,
    "batch_size": 4,
    "learning_rate": 2e-4,
    "warmup_ratio": 0.1,
    "max_seq_length": 2048,
}
```

### Training Data Format

```json
// Summarization training sample
{
  "instruction": "Summarize this meeting transcript into a structured format with Overview, Key Topics, Decisions, and Action Items.",
  "input": "Speaker A: Let's discuss the Q4 roadmap...\nSpeaker B: I think we should prioritize...",
  "output": "## Overview\nThe team discussed Q4 roadmap priorities...\n\n## Key Topics\n- Roadmap planning\n- Resource allocation\n\n## Decisions\n- Prioritize feature X\n\n## Action Items\n- John to prepare estimates by Friday"
}

// Action Item training sample
{
  "instruction": "Extract all action items from this meeting transcript. Return as JSON array.",
  "input": "Speaker A: John, can you send the report by Friday?...",
  "output": "[{\"task\": \"Send the report\", \"owner\": \"John\", \"deadline\": \"Friday\", \"priority\": \"High\"}]"
}
```

---

## Project File Structure

```
FP/
├── backend/
│   ├── agents/                 # Multi-agent system
│   │   ├── orchestrator.py     # Main routing agent
│   │   ├── summarizer_agent.py # Uses summarizer-slm
│   │   ├── action_item_agent.py# Uses action-item-slm
│   │   ├── slack_agent.py      # Uses slack-agent-slm
│   │   └── rag_agent.py        # Vector search agent
│   ├── models/                 # Pydantic schemas
│   ├── routers/                # API endpoints
│   ├── services/
│   │   ├── hf_model_service.py # HuggingFace model inference
│   │   ├── db_service.py       # PostgreSQL + pgvector
│   │   └── embedding_service.py# Text embeddings
│   ├── config.py               # Settings
│   └── main.py                 # FastAPI app
│
├── frontend/
│   └── src/components/
│       ├── ChatView.tsx        # Master chatbot
│       ├── MeetingView.tsx     # Upload & analyze
│       └── SettingsView.tsx    # System config
│
├── dags/                       # Airflow DAGs (cloud-deployable)
│   ├── dag_preprocess_data.py  # Data preprocessing
│   ├── dag_train_models.py     # Model training
│   └── dag_evaluate_models.py  # Model evaluation
│
├── scripts/
│   ├── preprocess_meetings.py  # AMI/ICSI preprocessing
│   ├── prepare_training_data.py# Create training JSONL
│   ├── train_qlora.py          # QLoRA fine-tuning
│   └── evaluate_models.py      # Model evaluation
│
├── models/                     # Trained model storage
│   ├── adapters/
│   │   ├── summarizer-lora/    # LoRA adapter weights
│   │   ├── action-item-lora/
│   │   └── slack-agent-lora/
│   └── merged/                 # Merged full models (optional)
│
├── data/
│   ├── raw/meetings/           # AMI, ICSI corpora
│   ├── curated/                # Preprocessed parquet
│   ├── processed/              # Training JSONL files
│   └── evaluation/             # Test results
│
├── notebooks/                  # Demo notebooks
│   ├── 01_data_exploration.ipynb
│   ├── 02_model_training.ipynb
│   └── 03_model_evaluation.ipynb
│
└── Docs/
    ├── 298A_plan_final.md      # This document
    └── 298A_run_log.md         # Progress log
```

---

## Implementation Timeline

### Phase 1: Data Pipeline (Demo 1) - DONE ✅
- [x] Collect AMI/ICSI datasets
- [x] Preprocess transcripts to parquet
- [x] Data quality assessment

### Phase 2: Cloud Pipeline (Demo 2) - IN PROGRESS
- [x] Create Airflow DAGs
- [ ] Deploy to AWS MWAA
- [ ] Set up S3 storage
- [ ] Configure monitoring

### Phase 3: Model Training (Demo 3) - NEXT
- [ ] Prepare training data (JSONL format)
- [ ] Train summarizer-slm with QLoRA
- [ ] Train action-item-slm with QLoRA
- [ ] Train slack-agent-slm with QLoRA
- [ ] Evaluate models with metrics
- [ ] Generate visualizations

### Phase 4: Integration & Deployment
- [ ] Integrate trained models into backend
- [ ] Test end-to-end flow
- [ ] Deploy to AWS
- [ ] Final documentation

---

## Evaluation Metrics

### Summarization (ROUGE + BERTScore)
```
| Metric      | Target | Current |
|-------------|--------|---------|
| ROUGE-1     | > 0.40 | TBD     |
| ROUGE-2     | > 0.20 | TBD     |
| ROUGE-L     | > 0.35 | TBD     |
| BERTScore   | > 0.85 | TBD     |
```

### Action Item Extraction (Precision/Recall/F1)
```
| Metric    | Target | Current |
|-----------|--------|---------|
| Precision | > 0.80 | TBD     |
| Recall    | > 0.75 | TBD     |
| F1 Score  | > 0.77 | TBD     |
```

---

## Environment Configuration

```bash
# .env configuration
# HuggingFace Configuration
HF_TOKEN=your_huggingface_token
HF_MODEL_CACHE=/path/to/models

# Model Paths (after training)
SUMMARIZER_MODEL_PATH=models/adapters/summarizer-lora
ACTION_ITEM_MODEL_PATH=models/adapters/action-item-lora
SLACK_AGENT_MODEL_PATH=models/adapters/slack-agent-lora

# Base Models (downloaded from HuggingFace)
BASE_MODEL_SUMMARIZER=Qwen/Qwen3-4B-Instruct-2507-FP8
BASE_MODEL_ACTION=Qwen/Qwen3-4B-Instruct-2507-FP8
BASE_MODEL_SLACK=microsoft/Phi-4-mini-flash-reasoning

# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=ai_workforce_298a
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password

# Slack (optional)
SLACK_CLIENT_ID=your_client_id
SLACK_CLIENT_SECRET=your_client_secret
```

---

## Quick Start Commands

```bash
# 1. Setup environment
python scripts/setup_project.py

# 2. Preprocess data (Demo 1)
python scripts/preprocess_meetings.py

# 3. Prepare training data
python scripts/prepare_training_data.py

# 4. Train models (Demo 3) - ~8 hours total
python scripts/train_qlora.py --task summarizer
python scripts/train_qlora.py --task action_items
python scripts/train_qlora.py --task slack_agent

# 5. Evaluate models
python scripts/evaluate_models.py

# 6. Start backend (uses trained models)
uvicorn backend.main:app --reload

# 7. Start frontend
cd frontend && npm run dev
```

---

## Cloud Deployment (AWS)

### Components
- **S3**: Store training data, model artifacts
- **MWAA**: Managed Airflow for DAGs
- **EC2/ECS**: Run inference server
- **RDS**: PostgreSQL with pgvector

### GitHub Actions CI/CD
```yaml
# .github/workflows/deploy.yml
on:
  push:
    branches: [main]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Deploy to AWS
        run: |
          # Sync DAGs to S3
          aws s3 sync dags/ s3://my-bucket/dags/
          # Update ECS service
          aws ecs update-service --cluster my-cluster --service my-service
```

---

## State of the Art Improvements

| Traditional Approach | Our Improvement |
|---------------------|-----------------|
| Single large LLM for all tasks | Task-specific SLMs with multi-agent routing |
| Full fine-tuning (expensive) | QLoRA (4-bit quantization, 10x cheaper) |
| Generic summarization | Domain-trained on meeting transcripts |
| Manual action item extraction | Automated with structured JSON output |
| No context retention | RAG with pgvector for historical context |

---

## References

1. AMI Corpus: https://groups.inf.ed.ac.uk/ami/corpus/
2. ICSI Meeting Corpus: https://www1.icsi.berkeley.edu/Speech/mr/
3. QLoRA Paper: https://arxiv.org/abs/2305.14314
4. LangGraph Multi-Agent: https://langchain-ai.github.io/langgraph/
5. pgvector: https://github.com/pgvector/pgvector
