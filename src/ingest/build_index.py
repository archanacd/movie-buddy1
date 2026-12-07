"""Phase 3: Embed all 3,000 chunks with FastEmbed (ONNX) and store in ChromaDB."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from fastembed import TextEmbedding

ROOT_DIR = Path(__file__).resolve().parents[2]
CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "chunks.jsonl"
CHROMA_DIR = ROOT_DIR / "data" / "chroma"
COLLECTION_NAME = "movie_buddy_titles"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"


def load_chunks(chunks_path: Path = CHUNKS_PATH) -> list[dict[str, Any]]:
    """Read all chunk records from chunks.jsonl."""
    return [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _prepare_chroma_metadata(chunk: dict[str, Any]) -> dict[str, Any]:
    """Ensure all metadata values conform to ChromaDB scalar types."""
    meta = dict(chunk["metadata"])
    meta["where_to_watch_json"] = json.dumps(
        chunk.get("where_to_watch", []), ensure_ascii=False
    )
    return meta


def build_vector_index(
    chunks_path: Path = CHUNKS_PATH,
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
    model_name: str = EMBEDDING_MODEL_NAME,
    batch_size: int = 16,
    upsert_batch_size: int = 64,
) -> dict[str, Any]:
    """Embed all chunks locally on CPU in streaming batches and persist to ChromaDB."""
    t0 = time.perf_counter()
    chunks = load_chunks(chunks_path)

    chroma_dir.mkdir(parents=True, exist_ok=True)
    embedder = TextEmbedding(model_name=model_name)

    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    existing_ids = set(collection.get(include=[])["ids"])
    pending = [c for c in chunks if c["chunk_id"] not in existing_ids]
    pending.sort(key=lambda c: len(c["text"]))
    print(f"Total chunks: {len(chunks)}, already indexed: {len(existing_ids)}, pending: {len(pending)}", flush=True)

    embedding_dim = 384
    for start in range(0, len(pending), upsert_batch_size):
        batch = pending[start : start + upsert_batch_size]
        texts = [c["text"] for c in batch]
        ids = [c["chunk_id"] for c in batch]
        metadatas = [_prepare_chroma_metadata(c) for c in batch]

        embeddings = [
            vec.tolist()
            for vec in embedder.passage_embed(texts, batch_size=batch_size)
        ]
        if embeddings:
            embedding_dim = len(embeddings[0])

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )
        done = len(existing_ids) + min(start + upsert_batch_size, len(pending))
        print(f"Indexed {done}/{len(chunks)} chunks ({round(time.perf_counter() - t0, 1)}s)", flush=True)

    elapsed_sec = round(time.perf_counter() - t0, 2)
    return {
        "collection_name": collection_name,
        "chroma_dir": str(chroma_dir),
        "model_name": model_name,
        "indexed_count": collection.count(),
        "embedding_dim": embedding_dim,
        "elapsed_sec": elapsed_sec,
    }


def search_chroma(
    query_text: str,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
    where_document: dict[str, Any] | None = None,
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
    model_name: str = EMBEDDING_MODEL_NAME,
) -> list[dict[str, Any]]:
    """Run a local semantic + optional metadata search against ChromaDB."""
    embedder = TextEmbedding(model_name=model_name)
    query_vec = next(embedder.query_embed([query_text])).tolist()

    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    collection = client.get_collection(name=collection_name)

    query_kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where:
        query_kwargs["where"] = where
    if where_document:
        query_kwargs["where_document"] = where_document

    res = collection.query(**query_kwargs)
    hits: list[dict[str, Any]] = []
    for i, title_id in enumerate(res["ids"][0]):
        meta = dict(res["metadatas"][0][i])
        watch_options = json.loads(meta.pop("where_to_watch_json", "[]"))
        distance = res["distances"][0][i]
        hits.append(
            {
                "title_id": title_id,
                "score": round(1.0 - float(distance), 4),
                "metadata": meta,
                "where_to_watch": watch_options,
                "document": res["documents"][0][i],
            }
        )
    return hits


if __name__ == "__main__":
    summary = build_vector_index()
    print("=== Phase 3 Indexing Summary ===")
    print(json.dumps(summary, indent=2))
