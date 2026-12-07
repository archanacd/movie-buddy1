"""Phase 2 tests validating entity-level chunks in data/processed/chunks.jsonl."""

import json
from pathlib import Path


CHUNKS_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "chunks.jsonl"


def test_chunks_jsonl_completeness_and_schema():
    lines = CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3000

    seen_ids = set()
    for line in lines:
        chunk = json.loads(line)
        assert chunk["chunk_id"] == chunk["title_id"]
        assert chunk["title_id"] not in seen_ids
        seen_ids.add(chunk["title_id"])
        assert len(chunk["text"].strip()) >= 50
        meta = chunk["metadata"]
        assert meta["certification_in"] != ""
        assert isinstance(meta["free_to_watch"], bool)
        assert isinstance(chunk["where_to_watch"], list)
