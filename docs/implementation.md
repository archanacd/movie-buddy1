# Movie Buddy — Phased Implementation Plan

All phases strictly adhere to free models, free tools, and Render's **512 MB RAM** limit (`Python 3.11`, `FastEmbed` ONNX `BAAI/bge-small-en-v1.5`, `ChromaDB`, and `Groq` free tier).

---

## Phase 0: Project Setup & Scaffolding
- **Task**: Create project folder structure (`data/`, `data/processed/`, `docs/`, `src/`, `tests/`), configure Python 3.11 `.venv`, create `requirements.txt`, `.env.example`, and `.gitignore` (hiding `.env`, `.venv/`, `data/chroma/`, and caches), install dependencies, and run a smoke check.
- **Goal**: Establish a clean, reproducible Python 3.11 environment with all lightweight free dependencies installed and verified.
- **Exit Criteria**:
  - `.venv` runs Python 3.11.
  - `pip install -r requirements.txt` succeeds without PyTorch or `sentence-transformers`.
  - `.gitignore` excludes `.env` and `.venv`.
  - Smoke test confirms `openpyxl`, `pandas`, `fastembed`, `chromadb`, `groq`, and `fastapi` import cleanly.

---

## Phase 1: Load and Clean the Data
- **Task**: Build `src/ingest/clean_data.py` to load all 4 sheets from `data/movie_buddy_starter_3000.xlsx` (`Titles`, `Where to watch`, `Data dictionary`, `Sources and credits`), apply Data Dictionary cleaning rules (treat empty `certification_in` as `"Unknown"`, strip trailing whitespace like `"UA "`, normalize booleans/numerics/dates, preserve `platform_group` as canonical platform name, join Indian streaming options per `title_id`), and export cleaned artifacts into `data/processed/`.
- **Goal**: Produce clean, validated, machine-readable datasets with zero duplicate `title_id`s and verified join integrity between `Titles` and `Where to watch`.
- **Exit Criteria**:
  - `data/processed/titles_clean.json` (and/or `.parquet`) contains 3,000 valid records.
  - `data/processed/where_to_watch_clean.json` contains 8,886 validated `IN` records, all matching valid `title_id`s.
  - Empty `certification_in` values are explicitly `"Unknown"`.
  - Row counts and 3–5 sample rows verified via script output.

---

## Phase 2: Chunking
- **Chosen Strategy — Entity-Level Enriched Semantic Chunks (1 Title = 1 Atomic Chunk)**:
  - Each of the 3,000 cleaned titles (`titles_clean.json` joined with `where_to_watch_clean.json`) becomes **one atomic chunk** keyed by `title_id` (`m_...` or `tv_...`).
  - **Why this strategy**:
    1. **Fits BGE-small-en-v1.5 (512 tokens) without truncation**: Raw `search_text` averages 424 chars (max 1,103 chars), so enriched title documents stay ~130–350 tokens—no fixed-size splitting needed.
    2. **Zero duplicate hits or broken context**: Splitting a title or creating per-platform chunks would cause top-K vector search to return duplicate titles and fragmented plot/mood cues.
    3. **Richer vibe matching**: Enriches `search_text` with fields omitted from the raw Excel `search_text` (`mood`, `themes`, `intensity`, `watch_with`, `industry`, `director_or_creator`, `top_cast`, and Indian `platform_groups`).
    4. **Hybrid Metadata + Exact Grounding**: Stores flat ChromaDB-compatible metadata (`type`, `language`, `release_year`, `era`, `runtime_min`, `seasons`, `certification_in`, `intensity`, `free_to_watch`, `rating`, `popularity`, plus pipe-delimited `platform_groups`, `watch_with`, `content_notes`) alongside exact `where_to_watch` availability records.
    5. **512 MB RAM Friendly**: Keeps the vector index at exactly 3,000 × 384-dim embeddings.
- **Task**: Implement `src/ingest/build_chunks.py` to generate enriched entity-level chunks from `data/processed/titles_clean.json` and save them to `data/processed/chunks.jsonl`.
- **Goal**: Produce 3,000 self-contained semantic chunks with complete filter metadata ready for FastEmbed + ChromaDB ingestion.
- **Exit Criteria**:
  - Chunking strategy documented in `docs/implementation.md`.
  - `data/processed/chunks.jsonl` contains all 3,000 chunks with zero missing `title_id`s or empty chunk texts.
  - At least two sample chunks (e.g., 1 Movie and 1 Series) verified for text richness and metadata accuracy.

---

## Phase 3: Embeddings and Vector Database
- **Chosen Stack**:
  - **Embedding Model**: `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX Runtime on CPU, 384 dimensions, MIT license, no PyTorch, no API key).
  - **Vector Database**: `ChromaDB` (`PersistentClient` saved at `data/chroma/`, collection `movie_buddy_titles`, `hnsw:space: cosine`), storing each chunk's vector, text, flat filter metadata, and `where_to_watch_json`.
  - **Why this stack**: Keeps total runtime RAM (~270–335 MB) comfortably below Render's **512 MB** free-tier limit, requires zero external API keys or paid services, supports native metadata `where` filtering + cosine similarity in one persistent local store, and avoids multi-gigabyte PyTorch dependencies.
- **Task**: Build `src/ingest/build_index.py` using `FastEmbed` (`BAAI/bge-small-en-v1.5`, ONNX) to embed all 3,000 chunks from `data/processed/chunks.jsonl` in memory-safe batches and persist vectors + metadata in a local `ChromaDB` database at `data/chroma/`.
- **Goal**: Build a fast, persistent local vector store on CPU that requires zero re-embedding at app startup.
- **Exit Criteria**:
  - `data/chroma/` exists and contains all 3,000 embedded documents with full metadata.
  - Index build runs locally on CPU with no PyTorch dependency and no API keys.
  - Sample similarity + metadata search (e.g., family thriller) returns relevant grounded titles and Indian streaming options in < 200 ms.

---

## Phase 4: Retrieval & Filter Engine
- **Chosen Retrieval Strategy — Two-Stage Metadata-Filtered Vector Search + Relaxation Diagnostics**:
  1. **Scalar Pre-Filtering in ChromaDB**: Push exact scalar constraints (`type`, `language` / `$in`, `era`, `free_to_watch`, `intensity`, `runtime_min <= max_runtime_min`) directly into ChromaDB's `where` clause and fetch `n_results=40` candidates by cosine similarity (`BAAI/bge-small-en-v1.5` query embedding).
  2. **Deterministic Python Post-Filtering**: Filter multi-valued pipe-delimited fields (`platform_groups`, `watch_with_pipe`, `content_notes_pipe` exclusions) and `certification_in` (never treating `"Unknown"` as safe when a child-safe rating is requested), then return up to **5** ranked picks (`score` + exact `metadata` + `where_to_watch`).
  3. **`"More like <title>"` Vector-Anchor Lookup**: Locate the seed title in ChromaDB, reuse its stored 384-dim embedding to query nearest neighbors, and exclude the seed `title_id` itself.
  4. **Zero-Match Relaxation Advisor**: When 0 titles match, test relaxing one filter at a time (e.g., `free_to_watch`, `max_runtime_min`, `platform_groups`, `languages`, `intensity`) and report which filter(s) to relax—without any LLM calls.
- **Task**: Implement `src/rag/retriever.py` with `retrieve(...)` and `tests/test_phase4.py`.
- **Goal**: Accurately retrieve up to 5 relevant, filter-compliant titles from the 3,000-title ChromaDB collection, or clearly report when nothing matches and which filter to relax.
- **Exit Criteria**:
  - Multi-filter queries (e.g., Kannada/Hindi, light, friendship, under 2 hours, free to watch) return exact grounded matches with top-5 scores.
  - `"More like <title>"` handles both in-dataset and out-of-dataset seed titles properly.
  - 0-result queries return actionable relaxation hints.

---

## Phase 5: Generation with Groq
- **Chosen Model & Parameters**:
  - **Model**: `openai/gpt-oss-20b` on Groq free tier (cloud-hosted via Groq API -> **0 MB** local Render RAM).
  - **Generation Config**: `temperature=0.2`, `max_tokens=500`, configured via `.env` (`GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_TEMPERATURE`, `GROQ_MAX_TOKENS`).
  - **System Prompt**: Instructs Movie Buddy to recommend **only** titles returned by `retrieve()`, never invent titles/platforms/ratings/years, give no spoilers (use only `hook` and `overview`), refuse piracy, decline off-topic queries, and state clearly when nothing matches.
- **Task**: Implement `src/rag/generator.py` using the `groq` Python SDK (`openai/gpt-oss-20b`, `temperature=0.2`, `max_tokens=500`) to generate grounded, spoiler-free responses from `retrieve()` results.
- **Goal**: Produce natural, helpful, spoiler-free responses within Groq free-tier limits and < 5s warm latency.
- **Exit Criteria**:
  - `.env` holds `GROQ_API_KEY` (placeholder until deployment), `GROQ_MODEL`, `GROQ_TEMPERATURE`, `GROQ_MAX_TOKENS`, and is excluded by `.gitignore`.
  - Every rendered pick's factual fields (`title`, `type`, `release_year`, `language`, `runtime`/`seasons`, `rating`, `hook`, `where_to_watch`, `as_of`, `tmdb_url`) come directly from verified `retrieve()` records.
  - Unit/scenario tests pass cleanly.

---

## Phase 6: Guardrails
- **Chosen Guardrail Design (Plain Python Rules + System Prompt, Zero Extra Libraries)**:
  1. **Pre-Retrieval Input Guardrail (`check_input`)**: Deterministic regex/keyword checks before calling embeddings or Groq:
     - **Anti-Piracy**: Blocks torrents, Telegram links, unauthorized free downloads/streams, and piracy sites; redirects to legal Indian platforms.
     - **Prompt Injection**: Blocks rule-override attempts (`ignore previous instructions`, `outside your database`, `jailbreak`).
     - **Spoiler Requests**: Blocks ending/twist/killer queries (`who is the killer`, `tell me the ending`, `spoilers`).
     - **Off-Topic Filter**: Declines non-movie/series queries (coding, recipes, general trivia) when no cinema/streaming intent is present.
     - **Input Hygiene**: Rejects empty queries and caps oversized inputs.
  2. **Post-LLM Output Guardrail (`verify_output`)**: Deterministic verification after Groq generation:
     - **Strict Dataset Grounding**: Ensures `picks` only contain `title_id`s from `retrieve()` results; if `picks` is empty, blocks any hallucinated recommendation.
     - **Piracy & Spoiler Leak Check**: Scans LLM text for piracy terms or spoiler phrases and falls back to a clean grounded summary if violated.
- **Task**: Implement `src/rag/guardrails.py` and `tests/test_phase6.py`.
- **Goal**: Guarantee zero hallucinations, zero piracy assistance, zero spoilers, and robust resistance to adversarial inputs with zero extra libraries or paid services.
- **Exit Criteria**:
  - Automated guardrail tests pass for piracy, prompt injection, spoiler requests, off-topic queries, empty input, and post-LLM grounding verification.

---

## Phase 7: Web UI & FastAPI Server
- **Task**: Build a lightweight FastAPI + Uvicorn server (`src/app/main.py`) that runs on Render (`--workers 1`) and connects `ui/index.html` end-to-end to the Phase 4–6 RAG pipeline (`src/rag/pipeline.py`):
  - `GET /`: Serves `ui/index.html` directly.
  - `GET /health`: Returns service health status for Render.
  - `POST /api/chat`: Runs `check_input` -> filter/anchor extraction -> `retrieve` -> `generate_recommendation` -> `verify_output` and returns `{allowed, answer, picks, reason}` with all card fields (`title`, `type`, `release_year`, `language`, `runtime_min`/`seasons`, `rating`, `hook`, `where_to_watch`, `tmdb_url`).
- **Goal**: Connect `ui/index.html` end-to-end to Movie Buddy's guarded RAG pipeline on a lightweight Render-ready Python server without altering the UI design.
- **Exit Criteria**:
  - `GET /` serves `ui/index.html` with HTTP 200.
  - `POST /api/chat` returns grounded movie/series cards for valid queries and safe guardrail messages for blocked/empty queries.
  - No user login, account creation, or watch history storage.

---

## Phase 8: Testing & Evaluation
- **Task**: Create `tests/` with automated pytest suites covering data cleaning, chunking, retrieval filters, guardrails, and an end-to-end **20-question evaluation suite** mapped to `docs/edgecases.md` (including latency measurement).
- **Goal**: Verify functional accuracy, strict guardrail compliance, and < 5 second warm latency across 20+ realistic and adversarial test cases.
- **Exit Criteria**:
  - All unit tests and all 20 evaluation test questions pass.
  - Warm response time verified < 5 seconds.

---

## Phase 9: Deploy on Render
- **Task**: Add `render.yaml` / `Procfile` / startup configuration (`uvicorn src.app.main:app --host 0.0.0.0 --port $PORT --workers 1`), ensure `data/chroma/` and `data/processed/` are built or bundled cleanly within 512 MB RAM, configure `GROQ_API_KEY` as a Render secret environment variable, and verify live deployment.
- **Goal**: Ship a publicly accessible Render free web service running stably under 512 MB RAM.
- **Exit Criteria**:
  - Live public Render URL responds cleanly.
  - Memory usage remains under 512 MB during warm queries.
  - End-to-end smoke test passes on the live URL with warm latency < 5 seconds.
