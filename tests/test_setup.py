"""Phase 0 smoke tests verifying environment, dependencies, and project structure."""

from pathlib import Path


def test_required_directories_and_files_exist():
    root = Path(__file__).resolve().parent.parent
    assert (root / "data" / "movie_buddy_starter_3000.xlsx").is_file()
    assert (root / "docs" / "problemStatement.txt").is_file()
    assert (root / "docs" / "problemStatement.md").is_file()
    assert (root / "docs" / "architecture.md").is_file()
    assert (root / "docs" / "implementation.md").is_file()
    assert (root / "docs" / "edgecases.md").is_file()
    assert (root / ".gitignore").is_file()
    assert ".env" in (root / ".gitignore").read_text(encoding="utf-8")


def test_core_dependencies_importable():
    import chromadb  # noqa: F401
    import dotenv  # noqa: F401
    import fastapi  # noqa: F401
    import fastembed  # noqa: F401
    import groq  # noqa: F401
    import openpyxl  # noqa: F401
    import pandas  # noqa: F401
