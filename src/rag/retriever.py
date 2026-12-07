"""Phase 4: Metadata-filtered ChromaDB retrieval with zero-match relaxation diagnostics."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from fastembed import TextEmbedding

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CHROMA_DIR = ROOT_DIR / "data" / "chroma"
COLLECTION_NAME = "movie_buddy_titles"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"


@lru_cache(maxsize=1)
def _get_embedder() -> TextEmbedding:
    """Lazy-load FastEmbed ONNX model once per process."""
    return TextEmbedding(model_name=EMBEDDING_MODEL_NAME)


@lru_cache(maxsize=1)
def _get_collection(chroma_dir: str | None = None):
    """Lazy-load persistent ChromaDB collection once per process."""
    path = chroma_dir or os.getenv("CHROMA_PERSIST_DIR") or str(DEFAULT_CHROMA_DIR)
    client = chromadb.PersistentClient(
        path=str(path),
        settings=Settings(anonymized_telemetry=False),
    )
    return client.get_collection(name=COLLECTION_NAME)


def _build_chroma_where(filters: dict[str, Any]) -> dict[str, Any] | None:
    """Translate scalar filters into a valid ChromaDB `where` expression."""
    clauses: list[dict[str, Any]] = []

    if filters.get("type"):
        clauses.append({"type": filters["type"]})

    languages = filters.get("languages")
    if isinstance(languages, str):
        languages = [languages]
    if languages:
        if len(languages) == 1:
            clauses.append({"language": languages[0]})
        else:
            clauses.append({"language": {"$in": languages}})

    if filters.get("era"):
        clauses.append({"era": filters["era"]})

    if filters.get("free_to_watch") is True:
        clauses.append({"free_to_watch": True})

    if filters.get("intensity"):
        clauses.append({"intensity": filters["intensity"]})

    if filters.get("max_runtime_min") is not None:
        clauses.append({"runtime_min": {"$gt": 0}})
        clauses.append({"runtime_min": {"$lte": int(filters["max_runtime_min"])}})

    if filters.get("release_year_min") is not None:
        clauses.append({"release_year": {"$gte": int(filters["release_year_min"])}})
    if filters.get("release_year_max") is not None:
        clauses.append({"release_year": {"$lte": int(filters["release_year_max"])}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _matches_post_filters(meta: dict[str, Any], filters: dict[str, Any]) -> bool:
    """Apply multi-valued and guardrail filters in Python."""
    if filters.get("max_seasons") is not None:
        seasons = meta.get("seasons", -1)
        if seasons <= 0 or seasons > int(filters["max_seasons"]):
            return False

    if filters.get("platform_groups"):
        wanted = {p.lower() for p in filters["platform_groups"]}
        avail = {p.lower() for p in meta.get("platform_groups", "").split("|") if p}
        if not (wanted & avail):
            return False

    if filters.get("watch_with"):
        wanted_ww = filters["watch_with"].lower()
        avail_ww = {w.lower() for w in meta.get("watch_with_pipe", "").split("|") if w}
        if wanted_ww not in avail_ww and "anyone" not in avail_ww:
            return False

    if filters.get("certifications"):
        # Never treat 'Unknown' as matching a specific safe certificate
        if meta.get("certification_in") not in set(filters["certifications"]):
            return False

    if filters.get("exclude_content_notes"):
        notes_lower = meta.get("content_notes", "").lower()
        for banned in filters["exclude_content_notes"]:
            if banned.lower() in notes_lower:
                return False

    return True


def _find_seed_embedding(collection, title_name: str) -> tuple[str | None, list[float] | None]:
    """Locate a seed title's stored embedding for 'more like <title>' queries."""
    res = collection.get(
        where={"title": title_name},
        include=["embeddings", "metadatas"],
    )
    if res["ids"]:
        return res["ids"][0], res["embeddings"][0]

    # Case-insensitive fallback scan over metadata titles
    all_rows = collection.get(include=["metadatas"])
    target = title_name.strip().lower()
    for idx, meta in enumerate(all_rows["metadatas"]):
        if meta.get("title", "").strip().lower() == target:
            seed_id = all_rows["ids"][idx]
            seed_res = collection.get(ids=[seed_id], include=["embeddings"])
            return seed_id, seed_res["embeddings"][0]
    return None, None


def _suggest_relaxations(
    collection, query_vec: list[float], filters: dict[str, Any]
) -> list[str]:
    """Identify which single filter, when dropped, yields matches."""
    relaxable_keys = [
        ("free_to_watch", "free-to-watch"),
        ("max_runtime_min", "runtime limit"),
        ("platform_groups", "streaming platform"),
        ("era", "era/decade"),
        ("intensity", "intensity"),
        ("languages", "language"),
        ("certifications", "certificate"),
        ("watch_with", "watch-with"),
    ]
    hints: list[str] = []
    for key, label in relaxable_keys:
        if key not in filters or filters[key] in (None, False, []):
            continue
        relaxed = {k: v for k, v in filters.items() if k != key}
        where = _build_chroma_where(relaxed)
        res = collection.query(
            query_embeddings=[query_vec],
            n_results=20,
            where=where,
            include=["metadatas"],
        )
        matched = [
            m for m in res["metadatas"][0] if _matches_post_filters(m, relaxed)
        ]
        if matched:
            hints.append(f"{label} ({len(matched)}+ matches)")
    return hints[:3]


def retrieve(
    query: str,
    filters: dict[str, Any] | None = None,
    similar_to: str | None = None,
    top_k: int = 5,
    chroma_dir: str | None = None,
) -> dict[str, Any]:
    """Retrieve up to `top_k` grounded titles from ChromaDB, or explain why none matched."""
    filters = dict(filters or {})
    collection = _get_collection(chroma_dir)
    embedder = _get_embedder()

    exclude_id: str | None = None
    if similar_to:
        seed_id, seed_vec = _find_seed_embedding(collection, similar_to)
        if seed_vec is None:
            return {
                "results": [],
                "count": 0,
                "seed_found": False,
                "message": f"'{similar_to}' is not in the 3,000-title Movie Buddy dataset.",
                "relaxation_hints": [],
            }
        exclude_id = seed_id
        query_vec = seed_vec
    else:
        query_vec = next(embedder.query_embed([query])).tolist()

    where = _build_chroma_where(filters)
    n_candidates = max(40, top_k * 8)

    res = collection.query(
        query_embeddings=[query_vec],
        n_results=n_candidates,
        where=where,
        include=["metadatas", "documents", "distances"],
    )

    hits: list[dict[str, Any]] = []
    for i, title_id in enumerate(res["ids"][0]):
        if exclude_id and title_id == exclude_id:
            continue
        meta = dict(res["metadatas"][0][i])
        if not _matches_post_filters(meta, filters):
            continue
        watch_options = json.loads(meta.pop("where_to_watch_json", "[]"))
        distance = float(res["distances"][0][i])
        hits.append(
            {
                "title_id": title_id,
                "score": round(1.0 - distance, 4),
                "metadata": meta,
                "where_to_watch": watch_options,
                "document": res["documents"][0][i],
            }
        )
        if len(hits) >= top_k:
            break

    if not hits:
        hints = _suggest_relaxations(collection, query_vec, filters)
        hint_text = (
            f" Try relaxing: {', '.join(hints)}."
            if hints
            else " Try broadening your mood or filter criteria."
        )
        return {
            "results": [],
            "count": 0,
            "seed_found": True if similar_to else None,
            "message": f"No titles in the dataset match all of your filters.{hint_text}",
            "relaxation_hints": hints,
        }

    return {
        "results": hits,
        "count": len(hits),
        "seed_found": True if similar_to else None,
        "message": "OK",
        "relaxation_hints": [],
    }
