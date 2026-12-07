"""End-to-end guarded RAG pipeline connecting Phases 4, 5, and 6."""

from __future__ import annotations

import re
from typing import Any

from src.rag.generator import generate_recommendation, get_groq_config
from src.rag.guardrails import check_input, verify_output
from src.rag.retriever import retrieve

_LANGUAGES = [
    "Kannada", "Hindi", "Tamil", "Telugu", "Malayalam",
    "English", "Korean", "Japanese", "Spanish", "French",
]


def _extract_query_intent(query: str) -> tuple[dict[str, Any], str | None]:
    """Extract lightweight deterministic filters and 'more like <title>' from text."""
    q_lower = query.lower()
    filters: dict[str, Any] = {}

    langs = [lang for lang in _LANGUAGES if re.search(rf"\b{lang.lower()}\b", q_lower)]
    if langs:
        filters["languages"] = langs

    if re.search(r"\b(series|show|shows|web\s*series|tv)\b", q_lower):
        filters["type"] = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", q_lower):
        filters["type"] = "Movie"

    if re.search(r"\bfree(\s+to\s+watch)?\b", q_lower):
        filters["free_to_watch"] = True

    if re.search(r"\b(light|lighthearted|feel\s*good|comforting)\b", q_lower):
        filters["intensity"] = "Light"
    elif re.search(r"\b(heavy|dark|intense)\b", q_lower):
        filters["intensity"] = "Heavy"

    if re.search(r"\b(under\s*2\s*h(ou)?rs?|less\s*than\s*2\s*h(ou)?rs?|<\s*120)\b", q_lower):
        filters["max_runtime_min"] = 120
    elif re.search(r"\b(under\s*90\s*min|under\s*1\.5\s*h(ou)?rs?)\b", q_lower):
        filters["max_runtime_min"] = 90

    if re.search(r"\b(with\s+family|family\s+friendly|parents)\b", q_lower):
        filters["watch_with"] = "Family"

    if re.search(r"\bno\s+gore\b", q_lower):
        filters.setdefault("exclude_content_notes", []).append("Gore")
    if re.search(r"\bno\s+violence\b", q_lower):
        filters.setdefault("exclude_content_notes", []).append("Violence")

    era_match = re.search(r"\b(19\d0|20\d0)s\b", q_lower)
    if era_match:
        filters["era"] = era_match.group(1) + "s"
    elif re.search(r"\b90s\b", q_lower):
        filters["era"] = "1990s"

    similar_to: str | None = None
    m = re.search(r"more\s+like\s+(.+)", query, re.IGNORECASE)
    if m:
        similar_to = m.group(1).strip().rstrip("?.!")

    return filters, similar_to


def _format_card(hit: dict[str, Any]) -> dict[str, Any]:
    """Convert a retrieved hit into a clean UI card payload."""
    m = hit["metadata"]
    return {
        "title_id": hit["title_id"],
        "title": m.get("title", ""),
        "type": m.get("type", "Movie"),
        "release_year": m.get("release_year"),
        "language": m.get("language", ""),
        "runtime_min": m.get("runtime_min", -1),
        "seasons": m.get("seasons", -1),
        "rating": m.get("rating", -1.0),
        "certification_in": m.get("certification_in", "Unknown"),
        "genres": m.get("genres", ""),
        "mood": m.get("mood", ""),
        "where_to_watch": hit.get("where_to_watch", []),
        "tmdb_url": m.get("tmdb_url", ""),
        "score": hit.get("score", 0.0),
    }


def run_chat_pipeline(user_query: str, client: Any | None = None) -> dict[str, Any]:
    """Run pre-guardrail -> retrieval -> Groq generation -> post-guardrail."""
    guard_in = check_input(user_query)
    if not guard_in["allowed"]:
        return {
            "allowed": False,
            "reason": guard_in["reason"],
            "answer": guard_in["message"],
            "picks": [],
        }

    sanitized = guard_in["sanitized_query"]
    filters, similar_to = _extract_query_intent(sanitized)
    retrieval = retrieve(
        query=sanitized,
        filters=filters,
        similar_to=similar_to,
        top_k=5,
    )

    cfg = get_groq_config()
    has_live_key = bool(cfg["api_key"] and cfg["api_key"] != "your_groq_api_key_here")

    if client is not None or has_live_key or retrieval["count"] == 0:
        gen = generate_recommendation(sanitized, retrieval, client=client)
        answer_text = gen["answer"]
    else:
        titles = ", ".join(r["metadata"]["title"] for r in retrieval["results"][:5])
        answer_text = (
            f"Here are {retrieval['count']} grounded picks from the Movie Buddy dataset: {titles}."
        )

    guard_out = verify_output(answer_text, retrieval["results"])
    return {
        "allowed": True,
        "reason": "ok",
        "answer": guard_out["answer"],
        "picks": [_format_card(hit) for hit in guard_out["picks"]],
    }
