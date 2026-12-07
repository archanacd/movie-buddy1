"""Phase 2: Build entity-level enriched semantic chunks from cleaned processed data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
TITLES_CLEAN_PATH = PROCESSED_DIR / "titles_clean.json"
CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"


def _pipe_join(items: list[str] | None) -> str:
    """Join list items with surrounding pipes for deterministic substring filtering."""
    if not items:
        return ""
    return "|" + "|".join(items) + "|"


def format_chunk_text(record: dict[str, Any]) -> str:
    """Build an enriched semantic document combining vibe, metadata, hook, and plot."""
    title = record["title"]
    year = record.get("release_year") or "Unknown year"
    media_type = record.get("type") or "Title"
    language = record.get("language") or "Unknown language"
    industry = record.get("industry") or ""

    header = f"{title} ({year}) - {language} {media_type}"
    if industry and industry != language:
        header += f" ({industry})"

    parts = [header + "."]

    if record.get("genres"):
        parts.append(f"Genres: {record['genres']}.")
    if record.get("mood"):
        parts.append(f"Mood: {record['mood']}.")
    if record.get("themes"):
        parts.append(f"Themes: {record['themes']}.")
    if record.get("intensity"):
        parts.append(f"Intensity: {record['intensity']}.")
    if record.get("watch_with"):
        parts.append(f"Watch with: {record['watch_with']}.")
    if record.get("keywords"):
        parts.append(f"Keywords: {record['keywords']}.")
    if record.get("director_or_creator"):
        role = "Creator" if media_type == "Series" else "Director"
        parts.append(f"{role}: {record['director_or_creator']}.")
    if record.get("top_cast"):
        parts.append(f"Cast: {record['top_cast']}.")
    if record.get("hook"):
        parts.append(f"Hook: {record['hook']}")
    if record.get("overview"):
        parts.append(f"Overview: {record['overview']}")

    return " ".join(parts)


def build_chunk_metadata(record: dict[str, Any]) -> dict[str, Any]:
    """Extract ChromaDB-friendly flat metadata plus structured card fields."""
    return {
        "title_id": record["title_id"],
        "type": record["type"] or "Unknown",
        "title": record["title"] or "",
        "original_title": record.get("original_title") or "",
        "language": record.get("language") or "Unknown",
        "industry": record.get("industry") or "Unknown",
        "release_year": record.get("release_year") or 0,
        "era": record.get("era") or "Unknown",
        "runtime_min": record["runtime_min"] if record.get("runtime_min") is not None else -1,
        "length_bucket": record.get("length_bucket") or "Unknown",
        "seasons": record["seasons"] if record.get("seasons") is not None else -1,
        "episodes": record["episodes"] if record.get("episodes") is not None else -1,
        "binge_hours": record["binge_hours"] if record.get("binge_hours") is not None else -1.0,
        "certification_in": record.get("certification_in") or "Unknown",
        "intensity": record.get("intensity") or "Unknown",
        "free_to_watch": bool(record.get("free_to_watch")),
        "rating": record["rating"] if record.get("rating") is not None else -1.0,
        "vote_count": record.get("vote_count") or 0,
        "popularity": record.get("popularity") or 0.0,
        "genres": record.get("genres") or "",
        "mood": record.get("mood") or "",
        "themes": record.get("themes") or "",
        "watch_with": record.get("watch_with") or "",
        "content_notes": record.get("content_notes") or "",
        "platform_groups": _pipe_join(record.get("platform_groups")),
        "access_types": _pipe_join(record.get("access_types")),
        "watch_with_pipe": _pipe_join(record.get("watch_with_list")),
        "content_notes_pipe": _pipe_join(record.get("content_notes_list")),
        "data_as_of": record.get("data_as_of") or "",
        "tmdb_url": record.get("tmdb_url") or "",
    }


def build_chunks(
    titles_path: Path = TITLES_CLEAN_PATH, out_path: Path = CHUNKS_PATH
) -> dict[str, Any]:
    """Generate entity-level chunks JSONL from titles_clean.json."""
    titles = json.loads(titles_path.read_text(encoding="utf-8"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    char_lengths: list[int] = []
    with out_path.open("w", encoding="utf-8") as fh:
        for record in titles:
            text = format_chunk_text(record)
            char_lengths.append(len(text))
            chunk = {
                "chunk_id": record["title_id"],
                "title_id": record["title_id"],
                "text": text,
                "metadata": build_chunk_metadata(record),
                "where_to_watch": record.get("where_to_watch", []),
            }
            fh.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    return {
        "chunk_count": len(titles),
        "min_chars": min(char_lengths),
        "avg_chars": round(sum(char_lengths) / len(char_lengths), 1),
        "max_chars": max(char_lengths),
        "output_path": str(out_path),
    }


if __name__ == "__main__":
    summary = build_chunks()
    print("=== Phase 2 Chunking Summary ===")
    print(json.dumps(summary, indent=2))
