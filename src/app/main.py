"""Phase 7: Lightweight FastAPI server for Render serving ui/index.html and /api/chat."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.rag.pipeline import run_chat_pipeline

ROOT_DIR = Path(__file__).resolve().parents[2]
UI_INDEX = ROOT_DIR / "ui" / "index.html"

app = FastAPI(title="Movie Buddy", version="1.0.0")


class ChatRequest(BaseModel):
    query: str


@app.get("/health")
def health() -> dict[str, str]:
    """Render health check endpoint."""
    return {"status": "ok"}


@app.get("/")
def serve_ui() -> FileResponse:
    """Serve the single-page UI from ui/index.html."""
    return FileResponse(UI_INDEX)


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict:
    """Handle natural-language movie/series queries through the guarded RAG pipeline."""
    return run_chat_pipeline(req.query)
