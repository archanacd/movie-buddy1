"""Phase 5 tests validating Groq config, system prompt, and grounded generation."""

from types import SimpleNamespace

from src.rag.generator import SYSTEM_PROMPT, generate_recommendation, get_groq_config
from src.rag.retriever import retrieve


class _FakeGroqClient:
    """Deterministic stub mimicking Groq chat.completions.create."""

    def __init__(self):
        self.last_kwargs = None
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Here are grounded picks from the Movie Buddy dataset."
                    )
                )
            ]
        )


def test_groq_env_config_uses_gpt_oss_20b():
    cfg = get_groq_config()
    assert cfg["model"] == "openai/gpt-oss-20b"
    assert cfg["temperature"] == 0.2
    assert cfg["max_tokens"] == 500
    assert "RETRIEVED_TITLES" in SYSTEM_PROMPT
    assert "NO spoilers" in SYSTEM_PROMPT


def test_scenario_1_grounded_generation_with_retrieve():
    retrieval = retrieve(
        query="lighthearted movie about friendship",
        filters={"languages": ["Hindi"], "intensity": "Light", "free_to_watch": True},
        top_k=5,
    )
    fake_client = _FakeGroqClient()
    out = generate_recommendation(
        "Light Hindi friendship movie, free to watch",
        retrieval,
        client=fake_client,
    )
    assert out["model"] == "openai/gpt-oss-20b"
    assert out["temperature"] == 0.2
    assert out["max_tokens"] == 500
    assert len(out["picks"]) == retrieval["count"]
    assert fake_client.last_kwargs["model"] == "openai/gpt-oss-20b"
    assert fake_client.last_kwargs["temperature"] == 0.2
    assert fake_client.last_kwargs["max_tokens"] == 500


def test_scenario_2_zero_match_skips_llm_and_explains():
    retrieval = retrieve(
        query="1950s Japanese series",
        filters={"languages": ["Japanese"], "type": "Series", "era": "1950s"},
        top_k=5,
    )
    out = generate_recommendation("1950s Japanese series", retrieval)
    assert out["picks"] == []
    assert "No titles in the dataset match" in out["answer"]
