"""Phase 3 tests validating FastEmbed embeddings and persistent ChromaDB storage."""

import json
from pathlib import Path

import chromadb
from chromadb.config import Settings

from src.ingest.build_index import CHROMA_DIR, COLLECTION_NAME, search_chroma


def test_chroma_collection_has_all_3000_titles():
    assert CHROMA_DIR.is_dir()
    client = chromadb.PersistentClient(
        path=str(CHROMA_DIR),
        settings=Settings(anonymized_telemetry=False),
    )
    collection = client.get_collection(name=COLLECTION_NAME)
    assert collection.count() == 3000

    sample = collection.get(ids=["m_1726"], include=["embeddings", "metadatas"])
    assert len(sample["ids"]) == 1
    assert len(sample["embeddings"][0]) == 384
    meta = sample["metadatas"][0]
    assert meta["title"] == "Iron Man"
    watch = json.loads(meta["where_to_watch_json"])
    assert len(watch) >= 1


def test_family_thriller_search_returns_grounded_results():
    results = search_chroma(
        query_text="suspenseful family thriller mystery to watch together",
        n_results=20,
        where={"certification_in": {"$ne": "A"}},
        where_document={"$and": [{"$contains": "Thriller"}, {"$contains": "Family"}]},
    )
    family_hits = [
        r
        for r in results
        if "Family" in r["metadata"].get("watch_with", "")
        and "Thriller" in r["metadata"].get("genres", "")
        and "Adults only" not in r["metadata"].get("content_notes", "")
    ]
    assert len(family_hits) >= 1
    for hit in family_hits[:5]:
        assert hit["metadata"]["title_id"].startswith(("m_", "tv_"))
        assert hit["metadata"]["tmdb_url"].startswith("https://www.themoviedb.org/")
        assert len(hit["where_to_watch"]) >= 1
