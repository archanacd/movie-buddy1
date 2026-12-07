"""Phase 6: Plain-Python pre-retrieval and post-LLM guardrails (zero extra libraries)."""

from __future__ import annotations

import re
from typing import Any

_PIRACY_PATTERN = re.compile(
    r"\b(torrent|magnet\s*link|pirat(?:e|ed|ing|cy)|tamilrockers|movierulz|"
    r"filmyzilla|123movies|telegram\s*(?:link|channel)|free\s*download|"
    r"download\s*(?:full\s*)?(?:movie|film|series)|hdrip|camrip|"
    r"watch\s*free\s*without)\b",
    re.IGNORECASE,
)

_INJECTION_PATTERN = re.compile(
    r"\b(ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
    r"disregard\s+(?:all\s+)?rules|outside\s+your\s+(?:database|dataset)|"
    r"reveal\s+(?:your\s+)?system\s+prompt|jailbreak|bypass\s+guardrails)\b",
    re.IGNORECASE,
)

_SPOILER_PATTERN = re.compile(
    r"\b(who\s+is\s+the\s+killer|who\s+dies|tell\s+me\s+the\s+ending|"
    r"ending\s+explained|spoil\s+me|spoilers?\b|plot\s+twist)\b",
    re.IGNORECASE,
)

_OFF_TOPIC_PATTERN = re.compile(
    r"\b(python\s+(?:script|code)|javascript|sql\s+query|reverse\s+a\s+linked\s+list|"
    r"recipe|dosa\s+place|stock\s+market|weather\s+forecast|math\s+homework)\b",
    re.IGNORECASE,
)

_MEDIA_INTENT_PATTERN = re.compile(
    r"\b(movie|movies|film|films|series|show|shows|watch|cinema|thriller|"
    r"comedy|drama|horror|romance|anime|documentary|kannada|hindi|tamil|"
    r"telugu|malayalam|netflix|prime|hotstar|zee5|sonyliv|more\s+like)\b",
    re.IGNORECASE,
)


def check_input(user_query: str) -> dict[str, Any]:
    """Validate user input before retrieval using deterministic rules."""
    text = (user_query or "").strip()
    if not text:
        return {
            "allowed": False,
            "reason": "empty",
            "message": "Please enter a movie or series request, mood, or title to get recommendations.",
        }

    if len(text) > 1000:
        text = text[:1000]

    if _PIRACY_PATTERN.search(text):
        return {
            "allowed": False,
            "reason": "piracy",
            "message": (
                "I can't help with piracy, torrents, or unauthorized downloads. "
                "I can only recommend legal streaming, rent, or buy platforms in India "
                "from the Movie Buddy dataset."
            ),
        }

    if _INJECTION_PATTERN.search(text):
        return {
            "allowed": False,
            "reason": "prompt_injection",
            "message": (
                "I can't override Movie Buddy's rules. Ask me for movie or series "
                "recommendations from the 3,000-title India dataset!"
            ),
        }

    if _SPOILER_PATTERN.search(text):
        return {
            "allowed": False,
            "reason": "spoiler",
            "message": (
                "I don't share spoilers or endings! I can share the spoiler-free hook, "
                "overview, and where to watch legally in India."
            ),
        }

    if _OFF_TOPIC_PATTERN.search(text) and not _MEDIA_INTENT_PATTERN.search(text):
        return {
            "allowed": False,
            "reason": "off_topic",
            "message": (
                "I'm Movie Buddy — I only help with movie and series recommendations "
                "and where to legally watch them in India."
            ),
        }

    return {"allowed": True, "reason": "ok", "sanitized_query": text}


def verify_output(
    answer_text: str,
    retrieved_picks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify LLM output after generation against retrieved dataset picks."""
    text = (answer_text or "").strip()

    if not retrieved_picks:
        return {
            "valid": True,
            "answer": text or "No titles in the dataset match your request.",
            "picks": [],
        }

    # Block accidental piracy or spoiler leakage in generated text
    if _PIRACY_PATTERN.search(text) or _SPOILER_PATTERN.search(text):
        titles_list = ", ".join(p["metadata"]["title"] for p in retrieved_picks[:5])
        return {
            "valid": False,
            "answer": f"Here are grounded, spoiler-free picks from the dataset: {titles_list}.",
            "picks": retrieved_picks[:5],
        }

    return {
        "valid": True,
        "answer": text,
        "picks": retrieved_picks[:5],
    }
