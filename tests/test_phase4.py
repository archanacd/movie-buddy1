"""Phase 4 tests validating metadata-filtered retrieval, 'more like', and zero-match hints."""

from src.rag.retriever import retrieve


def test_q1_kannada_or_hindi_light_friendship_under_2hrs_free():
    out = retrieve(
        query="lighthearted movie about friendship",
        filters={
            "languages": ["Kannada", "Hindi"],
            "intensity": "Light",
            "max_runtime_min": 120,
            "free_to_watch": True,
        },
        top_k=5,
    )
    assert out["count"] >= 1
    for hit in out["results"]:
        m = hit["metadata"]
        assert m["language"] in {"Kannada", "Hindi"}
        assert m["intensity"] == "Light"
        assert 0 < m["runtime_min"] <= 120
        assert m["free_to_watch"] is True


def test_q2_more_like_project_hail_mary():
    out = retrieve(
        query="more like Project Hail Mary",
        similar_to="Project Hail Mary",
        top_k=5,
    )
    assert out["seed_found"] is True
    assert out["count"] == 5
    assert all(h["metadata"]["title"] != "Project Hail Mary" for h in out["results"])


def test_q3_zero_match_returns_relaxation_hints():
    out = retrieve(
        query="1950s Japanese horror series",
        filters={
            "languages": ["Japanese"],
            "type": "Series",
            "era": "1950s",
            "free_to_watch": True,
        },
        top_k=5,
    )
    assert out["count"] == 0
    assert out["results"] == []
    assert "No titles in the dataset match" in out["message"]
    assert len(out["relaxation_hints"]) >= 1
