# Movie Buddy — System Architecture

## 1. Architectural Overview
Movie Buddy is split into two distinct pipelines designed to fit comfortably inside **Render's 512 MB RAM free web service** using zero-cost tools:
1. **Offline Ingestion Pipeline** (run locally or during build): Loads `data/movie_buddy_starter_3000.xlsx`, cleans and joins `Titles` with `Where to watch`, builds self-contained semantic chunks + structured metadata, embeds them with `FastEmbed` (`BAAI/bge-small-en-v1.5`, ONNX), and persists the index to `ChromaDB`.
2. **Online Retrieval & Generation Pipeline** (served at runtime): Accepts user chat queries, runs input guardrails, extracts structured filters + vibe query (or `"more like <title>"` anchor), runs metadata-filtered vector search in `ChromaDB`, attaches exact `Where to watch` availability records, validates output guardrails, and streams/renders grounded recommendation cards via Groq free tier.

```mermaid
flowchart LR
    A["Offline Pipeline<br/>Excel -> Clean -> Chunk -> Embed -> ChromaDB"] --> B[("Persistent Vector DB<br/>ChromaDB + Processed JSONL")]
    B --> C["Online Pipeline<br/>FastAPI / Web UI + Groq Free Tier"]
    U["User Query<br/>Natural Language Vibe + Filters"] --> C
    C --> R["Up to 5 Grounded Cards<br/>Legal IN Platforms + TMDB Link"]
```

---

## 2. Offline Ingestion Pipeline
The offline pipeline runs ahead of deployment so the live Render server never needs to parse the raw `.xlsx` workbook or re-embed 3,000 rows in memory.

```mermaid
flowchart TD
    X["Raw Workbook<br/>data/movie_buddy_starter_3000.xlsx"] --> S1["1. Load & Clean<br/>Titles (3,000) + Where to watch (8,886)"]
    S1 --> S2["2. Normalize & Validate<br/>Empty cert -> Unknown<br/>Strip whitespace, enforce types<br/>Aggregate platform_group & access_type"]
    S2 --> P1[("data/processed/<br/>titles_clean.parquet & jsonl<br/>where_to_watch_clean.parquet & jsonl")]
    P1 --> S3["3. Chunking<br/>1 Title = 1 Enriched Semantic Document<br/>+ Flat Filter Metadata"]
    S3 --> P2[("data/processed/chunks.jsonl<br/>3,000 Self-Contained Chunks")]
    P2 --> S4["4. Embed (ONNX)<br/>FastEmbed BAAI/bge-small-en-v1.5<br/>384-dim vectors, batch size 64"]
    S4 --> DB[("data/chroma/<br/>Persistent ChromaDB Collection")]
```

### Offline Design Decisions
- **Why ONNX FastEmbed (`BAAI/bge-small-en-v1.5`)**: Eliminates PyTorch (~1.5 GB+) and `sentence-transformers`, keeping runtime RAM well under Render's 512 MB ceiling while producing high-quality 384-dimensional embeddings.
- **Canonical Platform Field**: Per the Data Dictionary, `platform_group` is used for filtering and display (e.g., `Netflix`, `Amazon Prime Video`, `JioHotstar`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`, `YouTube`, `Prime Video add on`).
- **Precomputed Availability Lookup**: Joining `Where to watch` rows per `title_id` during offline processing ensures $O(1)$ lookup at query time with exact `platform_group`, `access_type`, and `as_of` dates.

---

## 3. Online Retrieval & Generation Pipeline
At runtime, the app processes each user message within a **< 5 second** warm latency budget.

```mermaid
flowchart TD
    Q["User Message"] --> G1{"Input Guardrail<br/>Piracy / Off-topic /<br/>Prompt Injection?"}
    G1 -- "Piracy Request" --> R1["Refuse Piracy & Suggest<br/>Legal IN Platforms Only"]
    G1 -- "Off-topic / Injection" --> R2["Politely Decline &<br/>Redirect to Movies/Series"]
    G1 -- "Valid Query" --> E["Groq Query Parser<br/>Extract Filters + Vibe Text<br/>+ Similar-To Title"]

    E --> M{"More like &lt;title&gt;?"}
    M -- "Yes, found in catalog" --> V1["Lookup Title Vector<br/>Exclude Seed Title"]
    M -- "Yes, not in catalog" --> R3["State Title Missing from Dataset<br/>Offer Closest Vibe Alternatives"]
    M -- "No" --> V2["FastEmbed Query Text<br/>384-dim ONNX Vector"]

    V1 --> C["ChromaDB Hybrid Search<br/>Where Filters + Top-K Cosine"]
    V2 --> C

    C --> H{"Matches Found?"}
    H -- "0 Results" --> R4["Zero-Match Advisor<br/>Suggest Specific Filter to Relax"]
    H -- "1 to 5+ Results" --> J["Attach Exact Metadata &<br/>Where to Watch IN Records"]

    J --> G2["LLM Response Generator (Groq)<br/>One-Line Hook + Why It Matches<br/>No Spoilers, Strict Dataset Grounding"]
    G2 --> G3["Post-Generation Verifier<br/>Confirm all title_ids exist in retrieved set<br/>Attach exact TMDB URL & as_of"]
    G3 --> UI["Render Recommendation Cards<br/>+ TMDB & JustWatch Footer"]
```

### Online Components
1. **Input Guardrail Layer**: Fast deterministic keyword/regex checks + LLM classification to block piracy requests, non-movie/series chatter, and rule-override attempts before spending retrieval budget.
2. **Filter & Intent Extractor (Groq)**: Converts natural language (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*) into structured filter predicates (`language`, `type`, `era`/`release_year`, `runtime_min`, `seasons`, `platform_group`, `free_to_watch`, `certification_in`, `intensity`, `exclude_content_notes`, `watch_with`) plus clean semantic `vibe_query`.
3. **ChromaDB Retrieval + Post-Filtering**: Fetches top candidates (e.g., top 25) using ChromaDB metadata `where` filters + vector similarity, then applies precise multi-value filters (comma-separated fields such as `platform_group`, `watch_with`, and `content_notes` exclusions) in Python.
4. **Empty-Result Relaxation Analyzer**: When strict filters return 0 titles, runs progressive single-filter relaxation counts (e.g., dropping `free_to_watch` or `runtime_min`) so the user gets an accurate suggestion of *which* filter to relax.
5. **Grounded Card Generator & Verifier**: Groq generates only the conversational framing and `"why it matches"` explanation, while structured card fields (`title`, `type`, `release_year`, `language`, `runtime_min`/`seasons`, `rating`, `hook`, `where_to_watch`, `as_of`, `tmdb_url`) are injected directly from verified dataset records so values can never be hallucinated.

---

## 4. Memory & Deployment Budget (Render Free Tier: 512 MB RAM)
| Component | Estimated Runtime RAM | Strategy to Stay Under 512 MB |
| :--- | :--- | :--- |
| Python 3.11 + FastAPI + Uvicorn | ~55 MB | Single worker (`--workers 1`) |
| FastEmbed (`BAAI/bge-small-en-v1.5`, ONNX) | ~160–200 MB | Lazy-loaded singleton cached on disk |
| ChromaDB (3,000 × 384-dim vectors) | ~40–60 MB | Persistent local SQLite + HNSW index |
| Processed Metadata Lookup (`titles` + `where_to_watch`) | ~15–20 MB | Compact JSON/dict in memory |
| **Total Steady-State RAM** | **~270–335 MB** | Leaves >175 MB headroom under 512 MB |
