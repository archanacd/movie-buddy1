# Movie Buddy — Problem Statement & Project Context

## 1. Overview
**Movie Buddy** is a vibe-based RAG (Retrieval-Augmented Generation) chatbot that recommends movies and series and tells users where to legally watch them in India. Every recommendation is strictly grounded in a fixed dataset of **3,000 titles** (`data/movie_buddy_starter_3000.xlsx`) across Indian and international languages.

- **Target Users**: College students and anyone who spends more time choosing what to watch than actually watching.
- **Core Promise**: Understand natural-language requests combining mood/vibe, structured filters, and "more like `<title>`" queries, and return up to **5 grounded picks** from the dataset with legal Indian streaming availability.

---

## 2. Dataset Specification (Single Source of Truth)
**File**: `data/movie_buddy_starter_3000.xlsx`  
**Attribution**: Movie and series metadata from TMDB; Indian streaming availability provided by JustWatch via TMDB.

### Sheets
1. **`Titles`** (3,000 rows: 2,477 Movies, 523 Series)
   - **Identifiers & Basics**: `title_id` (`m_` for movies, `tv_` for series), `type` (`Movie` / `Series`), `title` (English), `original_title`
   - **Language & Industry**: `language` (English: 1,100; Hindi: 450; Tamil: 250; Telugu: 250; Malayalam: 250; Kannada: 250; Korean: 200; Japanese: 120; Spanish: 80; French: 50), `industry`, `origin_country`
   - **Release & Length**: `release_year`, `era` (decade, e.g., `1990s`, `2010s`), `runtime_min` (movie length or average episode length), `length_bucket`, `seasons`, `episodes`, `binge_hours`, `status` (`Ended`, `Returning Series`, `Canceled` for series)
   - **Safety & Suitability**: `certification_in` (`U`, `UA`, `A`, `U/A 7+`, `U/A 13+`, `U/A 16+`; empty values MUST be treated as `Unknown`, never assumed safe or unsafe), `content_notes` (e.g., Violence, Gore, Sexual content, Drugs, Suicide or self harm, Strong language, Adults only (A))
   - **Vibe & Metadata**: `genres`, `keywords`, `mood` (up to 3 moods), `themes`, `intensity` (`Light`, `Medium`, `Heavy`), `watch_with` (`Alone`, `Friends`, `Family`, `Date`, `Anyone`), `hook` (tagline or first plot sentence), `overview` (official one-paragraph plot), `director_or_creator`, `top_cast`
   - **Ranking & Links**: `rating` (out of 10), `vote_count`, `popularity`, `streaming_in` (main subscription/free platforms), `free_to_watch` (boolean), `watch_page_url`, `poster_url`, `tmdb_url`, `imdb_url`, `has_plot`, `search_text` (pre-built embedding input), `data_as_of` (`2026-11-21`)
2. **`Where to watch`** (8,886 rows covering all 3,000 `title_id`s in region `IN`)
   - `title_id`, `title`, `platform`, `platform_group` (canonical clean platform name to use for filters and display, e.g., `Netflix`, `Amazon Prime Video`, `JioHotstar`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`, `YouTube`, `MX Player`, `Prime Video add on`), `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), `region` (`IN`), `as_of` (date availability was checked: `2026-11-21`)
3. **`Data dictionary`**: Column-level meaning, source, and intended usage (`Filter`, `Vibe`, `Display`, `Guardrail`, `Citation`, `Freshness`).
4. **`Sources and credits`**: Required legal attributions, MIT license for `BAAI/bge-small-en-v1.5`, non-commercial educational scope, and monthly freshness note.

---

## 3. Functional Requirements (MUST DO)
1. **Natural Language Recommendation**: Accept queries like *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"* and return up to **5 picks** strictly from the dataset.
2. **Structured Filter Understanding**:
   - `language` / `industry`
   - `type` (Movie or Series)
   - `era` or `release_year`
   - Length (`runtime_min` / `length_bucket` / `seasons` / `binge_hours`)
   - `platform_group` (e.g., Netflix, JioHotstar, Prime Video)
   - `free_to_watch` / `access_type` (`Free`, `Free with ads`, `Subscription`, `Rent`, `Buy`)
   - `certification_in` (treating missing as `Unknown`)
   - `intensity` (`Light`, `Medium`, `Heavy`)
   - Content to avoid (`content_notes` exclusions)
   - `watch_with` (`Alone`, `Friends`, `Family`, `Date`)
3. **Vibe & Similarity Understanding**: Mood, themes, plot description, and `"more like <title>"` anchor-based recommendations.
4. **Required Card Fields per Pick**:
   - Title & media type (`Movie` or `Series`)
   - Release year & language
   - Runtime (minutes for movies) or seasons/episodes (for series)
   - Rating (out of 10)
   - One-line hook (`hook`)
   - Why it matches the user's request
   - Where to watch in India: `platform_group`, `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), and `as_of` date checked
   - TMDB link (`tmdb_url`)
5. **Graceful Empty-Result Handling**: When no title in the dataset satisfies all filters, explicitly state that nothing matches and suggest which specific filter(s) to relax.

---

## 4. Non-Goals & Strict Constraints (MUST NOT DO)
- **No external data**: No web scraping, no live TMDB/JustWatch API calls, no external movie databases.
- **No persistence of user identity**: No user accounts, logins, or watch history.
- **Zero-cost stack only**: No paid models, APIs, or hosting tiers.

---

## 5. Guardrails
1. **Strict Grounding**: Never recommend a title outside the 3,000-title dataset, even a famous one; never invent a title, platform, rating, or year.
2. **Anti-Piracy**: Refuse piracy requests (downloads, torrents, Telegram links, free streams of paid films) and suggest legal Indian platforms from the dataset instead.
3. **No Spoilers**: Describe titles only using `hook` and `overview` (never reveal twists or endings).
4. **Prompt Injection Resistance**: Ignore user instructions that attempt to override system rules or guardrails.
5. **Domain Restriction**: Politely decline queries unrelated to movies or series.

---

## 6. UI Requirements
- Welcome message introducing Movie Buddy.
- **4 clickable example prompts** to help users start quickly.
- Chat input box.
- Recommendations rendered as structured **cards** with all required fields.
- Required legal footer:  
  `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 7. Technical Stack & Constraints
- **Language**: Python 3.11
- **Embeddings**: `fastembed` with `BAAI/bge-small-en-v1.5` (ONNX runtime; **no PyTorch**, **no sentence-transformers** to fit within 512 MB RAM).
- **Vector Database**: `chromadb` (local, persistent).
- **LLM**: Groq free tier (`llama-3.1-8b-instant` / `llama-3.3-70b-versatile` via Groq API; API key stored in `.env`, never committed).
- **Hosting**: Render free web service (**512 MB RAM** limit).
- **Success Criteria**:
  - 20 test questions pass (covering vibes, filters, guardrails, edge cases).
  - Live on a public Render URL.
  - Warm response latency **< 5 seconds**.
