# Gemma 3n Fine‑Tuning & Ollama Inference Pipeline

This doc summarizes the end‑to‑end setup we implemented for Gemma 3n models:

- Fine‑tuning summarizer & action‑items models in Colab (Unsloth + QLoRA)
- Saving **merged, inference‑ready** HF models for backend use
- Exporting those merged models to **GGUF** for Ollama
- Registering & using the GGUF models locally via Ollama

> Note: The backend currently uses **OpenAI GPT‑5‑nano** for chat + tools. Gemma 3n is for Meetings summarization and action items, and is now also available as Ollama models if we choose to call them from the backend.

---

## 1. Training & Merging in Colab

Notebook: `notebooks/Training_QLoRA_Colab_Gemma2Tasks.ipynb`

### 1.1 Base model & config

- Base: `unsloth/gemma-3n-E2B-it-unsloth-bnb-4bit`
- Tasks:
  - `summarizer`
  - `action_items`
- QLoRA via Unsloth (`FastLanguageModel` + `get_peft_model`)

Key config cell:
- Set `HF_TOKEN`
- Confirm GPU availability
- `MAX_SAMPLES`, `EPOCHS`, `LEARNING_RATE`

### 1.2 Synthetic training data

Cell 4 builds simple synthetic datasets and saves:

- `data/processed/summarizer/train.jsonl`, `val.jsonl`
- `data/processed/action_items/train.jsonl`, `val.jsonl`

Each sample uses a **chat‑style format** with:

- `instruction`
- `input` (transcript)
- `output` (structured summary or JSON action items)

### 1.3 Training + saving inference‑ready models

Core function in Cell 5:

- `train_and_save_inference_model(task, output_name)`
  - Loads base model via `FastLanguageModel.from_pretrained(BASE_MODEL, load_in_4bit=True)`
  - Adds LoRA with Unsloth
  - Fine‑tunes using `SFTTrainer`
  - Saves **merged 16‑bit inference model** via:
    ```python
    model.save_pretrained_merged(
        str(inference_dir),
        tokenizer,
        save_method="merged_16bit",
    )
    ```
  - Writes `training_info.json` alongside weights.

Outputs on Colab filesystem:

- `models/inference/summarizer/`
- `models/inference/action-items/`

Cell 6 & 7 call this for each task.

### 1.4 Evaluation in Colab

Cell 8 compares **base vs fine‑tuned summarizer** on a test transcript:

- Base: load via `FastLanguageModel.from_pretrained(BASE_MODEL, load_in_4bit=True)`
- Fine‑tuned: load HF model from `models/inference/summarizer` using `AutoModelForCausalLM`
- Shared helper `generate_output(...)` with Gemma chat template:
  ```text
  <start_of_turn>user
  {instruction}
  
  {input}<end_of_turn>
  <start_of_turn>model
  ```

### 1.5 Interactive Inference Playground

Cell 11 (`Interactive Inference Playground`) lets you test both models directly in Colab:

- Loads tokenizer once from base Gemma 3n.
- Loads:
  - `models/inference/summarizer`
  - `models/inference/action-items`
- Function `run_demo(transcript)`:
  - Prints **summary** using summarizer model.
  - Prints **JSON‑style action items** using action‑items model.

This is where we verified the models give good results before exporting.

---

## 2. Exporting to GGUF for Ollama (Colab)

### 2.1 Conversion cell

Cell 12: `Export Gemma 3n Inference Models to GGUF for Ollama`:

1. Verifies existence of:
   - `models/inference/summarizer`
   - `models/inference/action-items`

2. Clones & builds **llama.cpp** if needed:
   - `git clone https://github.com/ggerganov/llama.cpp`
   - `cmake -S llama.cpp -B llama.cpp/build ...`
   - Builds `llama-quantize` & `llama-cli`, then copies binaries into `llama.cpp/`.

3. Locates the **HF→GGUF** script, handling both possible names:
   - `llama.cpp/convert_hf_to_gguf.py`
   - `llama.cpp/convert-hf-to-gguf.py`

4. For each task (`summarizer`, `action-items`) it:

   - Converts HF folder → **f16 GGUF**:
     ```bash
     python llama.cpp/convert_hf_to_gguf.py models/inference/<task> \
       --outfile gguf/<task>/gemma3n-<task>-f16.gguf \
       --outtype f16
     ```

   - Quantizes f16 → **Q4_K_M** (good quality vs size):
     ```bash
     llama.cpp/llama-quantize \
       gguf/<task>/gemma3n-<task>-f16.gguf \
       gguf/<task>/gemma3n-<task>-Q4_K_M.gguf \
       q4_k_m
     ```

   - Final GGUF files:
     - `gguf/summarizer/gemma3n-summarizer-Q4_K_M.gguf`
     - `gguf/action-items/gemma3n-action-items-Q4_K_M.gguf`

5. Zips both GGUFs:
   - `gemma3n_ollama_gguf.zip` containing the two Q4 models.

6. **Saves to Google Drive** instead of direct browser download:
   - Mounts Drive: `/content/drive`
   - Copies zip to:
     ```text
     /content/drive/MyDrive/gemma3n_ollama/gemma3n_ollama_gguf.zip
     ```

From Drive we then downloaded the zip to the local Mac.

---

## 3. Local GGUF files

On the Mac, we unzipped into:

```text
/Users/yashwanthreddy/Desktop/FP/models/gemma3n_ollama_gguf/
  gemma3n-summarizer-Q4_K_M.gguf
  gemma3n-action-items-Q4_K_M.gguf
```

These are the **Ollama‑ready** models.

---

## 4. Creating Ollama models

In the folder `models/gemma3n_ollama_gguf`:

```bash
cd /Users/yashwanthreddy/Desktop/FP/models/gemma3n_ollama_gguf
```

### 4.1 Summarizer Modelfile

`GemmaSummarizer.Modelfile`:

```text
FROM ./gemma3n-summarizer-Q4_K_M.gguf

PARAMETER temperature 0.1
PARAMETER num_ctx 4096

TEMPLATE """
<start_of_turn>user
Summarize this meeting transcript into a structured format with Overview, Key Topics, Decisions Made, and Action Items.

{{ .Prompt }}<end_of_turn>
<start_of_turn>model
"""
```

Register with Ollama:

```bash
ollama create gemma3n-summarizer -f GemmaSummarizer.Modelfile
```

### 4.2 Action‑items Modelfile

`GemmaActionItems.Modelfile`:

```text
FROM ./gemma3n-action-items-Q4_K_M.gguf

PARAMETER temperature 0.1
PARAMETER num_ctx 4096

TEMPLATE """
<start_of_turn>user
Extract all action items from this meeting transcript. Return as a JSON array with task, owner, deadline, and priority fields.

{{ .Prompt }}<end_of_turn>
<start_of_turn>model
"""
```

Register with Ollama:

```bash
ollama create gemma3n-action-items -f GemmaActionItems.Modelfile
```

---

## 5. Testing locally via Ollama CLI

### 5.1 Summarizer

```bash
ollama run gemma3n-summarizer -p "PASTE MEETING TRANSCRIPT HERE"
```

Expected: structured summary with **Overview, Key Topics, Decisions Made, Action Items**.

### 5.2 Action‑items

```bash
ollama run gemma3n-action-items -p "PASTE MEETING TRANSCRIPT HERE"
```

Expected: JSON‑style list of action items with fields:

- `task`
- `owner`
- `deadline`
- `priority`

---

## 6. Next possible step (not yet implemented)

Currently:

- **Backend**: uses merged HF Gemma 3n models (from `models/inference/...`) when running locally with PyTorch, and uses **GPT‑5‑nano** via OpenAI for chat/tools.
- **Ollama**: has equivalent Gemma 3n models (summarizer + action‑items) in GGUF form, accessible via `ollama run`.

Future work (optional):

- Add a `GemmaOllamaService` that calls Ollama’s HTTP API (`http://localhost:11434/api/generate` or `/api/chat`) with the same chat template and routes Meetings summarization + action‑items requests to:
  - `gemma3n-summarizer`
  - `gemma3n-action-items`

This would let the backend use the **Ollama‑hosted** Gemma models instead of loading them via PyTorch, while keeping the rest of the pipeline unchanged.
