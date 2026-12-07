"""Phase 1 tests validating cleaned outputs in data/processed/."""

import json
from pathlib import Path


PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"


def test_processed_files_exist_and_counts_match():
    titles = json.loads((PROCESSED / "titles_clean.json").read_text(encoding="utf-8"))
    watch = json.loads(
        (PROCESSED / "where_to_watch_clean.json").read_text(encoding="utf-8")
    )
    data_dict = json.loads(
        (PROCESSED / "data_dictionary.json").read_text(encoding="utf-8")
    )
    credits_rows = json.loads(
        (PROCESSED / "sources_and_credits.json").read_text(encoding="utf-8")
    )

    assert len(titles) == 3000
    assert len({t["title_id"] for t in titles}) == 3000
    assert len(watch) > 0
    assert len(data_dict) > 0
    assert len(credits_rows) > 0

    valid_ids = {t["title_id"] for t in titles}
    assert all(w["title_id"] in valid_ids for w in watch)
    assert all(w["region"] == "IN" for w in watch)
    assert all(w["platform_group"] for w in watch)
    assert all(t["certification_in"] != "" and t["certification_in"] is not None for t in titles)
