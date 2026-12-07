"""Phase 1: Load and clean all sheets from movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_XLSX = ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"


def _clean_str(value: Any) -> str | None:
    """Strip whitespace and convert empty/NaN values to None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text if text else None


def _clean_int(value: Any) -> int | None:
    """Convert numeric values to int, preserving None for missing values."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return int(round(float(value)))


def _clean_float(value: Any, decimals: int = 2) -> float | None:
    """Convert numeric values to rounded float, preserving None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return round(float(value), decimals)


def _clean_bool(value: Any) -> bool:
    """Normalize Excel boolean-like values to Python bool."""
    if isinstance(value, bool):
        return value
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return False
    return str(value).strip().lower() in {"true", "1", "yes"}


def _clean_certification(value: Any) -> str:
    """Normalize India certification; empty values become 'Unknown' per Data Dictionary."""
    cleaned = _clean_str(value)
    if not cleaned:
        return "Unknown"
    if cleaned.upper() == "U/A":
        return "UA"
    return cleaned


def _split_csv_tags(value: str | None) -> list[str]:
    """Split comma-separated metadata strings into a deduplicated list."""
    if not value:
        return []
    seen: set[str] = set()
    tags: list[str] = []
    for part in value.split(","):
        item = part.strip()
        if item and item not in seen:
            seen.add(item)
            tags.append(item)
    return tags


def _load_sheet_dicts(wb: openpyxl.Workbook, sheet_name: str) -> list[dict[str, Any]]:
    """Read an Excel sheet into a list of raw row dictionaries."""
    ws = wb[sheet_name]
    rows = ws.iter_rows(values_only=True)
    headers = [str(h).strip() for h in next(rows)]
    records: list[dict[str, Any]] = []
    for row in rows:
        if not any(cell is not None for cell in row):
            continue
        records.append(dict(zip(headers, row)))
    return records


def clean_titles(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Clean and normalize the Titles sheet according to Data Dictionary rules."""
    cleaned_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for raw in raw_rows:
        title_id = _clean_str(raw.get("title_id"))
        if not title_id or title_id in seen_ids:
            continue
        seen_ids.add(title_id)

        record: dict[str, Any] = {
            "title_id": title_id,
            "type": _clean_str(raw.get("type")),
            "title": _clean_str(raw.get("title")),
            "original_title": _clean_str(raw.get("original_title")),
            "language": _clean_str(raw.get("language")),
            "industry": _clean_str(raw.get("industry")),
            "origin_country": _clean_str(raw.get("origin_country")),
            "release_year": _clean_int(raw.get("release_year")),
            "era": _clean_str(raw.get("era")),
            "runtime_min": _clean_int(raw.get("runtime_min")),
            "length_bucket": _clean_str(raw.get("length_bucket")),
            "seasons": _clean_int(raw.get("seasons")),
            "episodes": _clean_int(raw.get("episodes")),
            "binge_hours": _clean_float(raw.get("binge_hours"), 1),
            "status": _clean_str(raw.get("status")),
            "certification_in": _clean_certification(raw.get("certification_in")),
            "genres": _clean_str(raw.get("genres")),
            "keywords": _clean_str(raw.get("keywords")),
            "mood": _clean_str(raw.get("mood")),
            "themes": _clean_str(raw.get("themes")),
            "intensity": _clean_str(raw.get("intensity")),
            "watch_with": _clean_str(raw.get("watch_with")),
            "content_notes": _clean_str(raw.get("content_notes")),
            "hook": _clean_str(raw.get("hook")),
            "overview": _clean_str(raw.get("overview")),
            "director_or_creator": _clean_str(raw.get("director_or_creator")),
            "top_cast": _clean_str(raw.get("top_cast")),
            "rating": _clean_float(raw.get("rating"), 1),
            "vote_count": _clean_int(raw.get("vote_count")) or 0,
            "popularity": _clean_float(raw.get("popularity"), 2) or 0.0,
            "streaming_in": _clean_str(raw.get("streaming_in")),
            "free_to_watch": _clean_bool(raw.get("free_to_watch")),
            "watch_page_url": _clean_str(raw.get("watch_page_url")),
            "poster_url": _clean_str(raw.get("poster_url")),
            "tmdb_url": _clean_str(raw.get("tmdb_url")),
            "imdb_url": _clean_str(raw.get("imdb_url")),
            "has_plot": _clean_bool(raw.get("has_plot")),
            "search_text": _clean_str(raw.get("search_text")),
            "data_as_of": _clean_str(raw.get("data_as_of")),
        }

        # Derived normalized lists for reliable filtering later
        record["genres_list"] = _split_csv_tags(record["genres"])
        record["mood_list"] = _split_csv_tags(record["mood"])
        record["themes_list"] = _split_csv_tags(record["themes"])
        record["watch_with_list"] = _split_csv_tags(record["watch_with"])
        record["content_notes_list"] = _split_csv_tags(record["content_notes"])
        cleaned_rows.append(record)

    return cleaned_rows


def clean_where_to_watch(
    raw_rows: list[dict[str, Any]], valid_title_ids: set[str]
) -> list[dict[str, Any]]:
    """Clean the Where to watch sheet, enforcing India region and valid title_id joins."""
    cleaned_rows: list[dict[str, Any]] = []
    seen_entries: set[tuple[str, str, str, str]] = set()

    for raw in raw_rows:
        title_id = _clean_str(raw.get("title_id"))
        if not title_id or title_id not in valid_title_ids:
            continue

        region = (_clean_str(raw.get("region")) or "IN").upper()
        if region != "IN":
            continue

        platform_group = _clean_str(raw.get("platform_group")) or _clean_str(
            raw.get("platform")
        )
        access_type = _clean_str(raw.get("access_type")) or "Unknown"
        as_of = _clean_str(raw.get("as_of")) or ""

        dedup_key = (title_id, platform_group or "", access_type, as_of)
        if dedup_key in seen_entries:
            continue
        seen_entries.add(dedup_key)

        cleaned_rows.append(
            {
                "title_id": title_id,
                "title": _clean_str(raw.get("title")),
                "platform": _clean_str(raw.get("platform")),
                "platform_group": platform_group,
                "access_type": access_type,
                "region": region,
                "as_of": as_of,
            }
        )

    return cleaned_rows


def clean_reference_sheet(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Trim whitespace across reference sheets (Data dictionary, Sources and credits)."""
    return [{k: _clean_str(v) for k, v in row.items()} for row in raw_rows]


def run_cleaning(
    xlsx_path: Path = RAW_XLSX, out_dir: Path = PROCESSED_DIR
) -> dict[str, Any]:
    """Load all sheets from the workbook, clean them, and save outputs to data/processed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        titles_raw = _load_sheet_dicts(wb, "Titles")
        watch_raw = _load_sheet_dicts(wb, "Where to watch")
        dict_raw = _load_sheet_dicts(wb, "Data dictionary")
        credits_raw = _load_sheet_dicts(wb, "Sources and credits")
    finally:
        wb.close()

    titles_clean = clean_titles(titles_raw)
    valid_ids = {row["title_id"] for row in titles_clean}
    watch_clean = clean_where_to_watch(watch_raw, valid_ids)
    dict_clean = clean_reference_sheet(dict_raw)
    credits_clean = clean_reference_sheet(credits_raw)

    # Attach aggregated platform_groups & access_types onto titles for fast lookup
    watch_by_title: dict[str, list[dict[str, Any]]] = {}
    for w in watch_clean:
        watch_by_title.setdefault(w["title_id"], []).append(
            {
                "platform_group": w["platform_group"],
                "access_type": w["access_type"],
                "as_of": w["as_of"],
            }
        )

    for t in titles_clean:
        options = watch_by_title.get(t["title_id"], [])
        t["where_to_watch"] = options
        t["platform_groups"] = sorted(
            {o["platform_group"] for o in options if o["platform_group"]}
        )
        t["access_types"] = sorted(
            {o["access_type"] for o in options if o["access_type"]}
        )

    (out_dir / "titles_clean.json").write_text(
        json.dumps(titles_clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "where_to_watch_clean.json").write_text(
        json.dumps(watch_clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "data_dictionary.json").write_text(
        json.dumps(dict_clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "sources_and_credits.json").write_text(
        json.dumps(credits_clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    pd.DataFrame(titles_clean).to_csv(out_dir / "titles_clean.csv", index=False)
    pd.DataFrame(watch_clean).to_csv(out_dir / "where_to_watch_clean.csv", index=False)

    summary = {
        "titles_raw_count": len(titles_raw),
        "titles_clean_count": len(titles_clean),
        "where_to_watch_raw_count": len(watch_raw),
        "where_to_watch_clean_count": len(watch_clean),
        "where_to_watch_dedup_dropped": len(watch_raw) - len(watch_clean),
        "data_dictionary_count": len(dict_clean),
        "sources_and_credits_count": len(credits_clean),
        "unknown_certifications_count": sum(
            1 for t in titles_clean if t["certification_in"] == "Unknown"
        ),
        "titles_with_watch_options": sum(
            1 for t in titles_clean if len(t["where_to_watch"]) > 0
        ),
    }
    (out_dir / "cleaning_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    stats = run_cleaning()
    print("=== Phase 1 Cleaning Summary ===")
    print(json.dumps(stats, indent=2))
