"""Tests for KG entity extraction (add_to_knowledge_graph).

Observed live on Gemini: extraction returned
"'list' object has no attribute 'strip'" and added nothing, because Gemini
returns message content as a list of blocks while Ollama returns a str. The
tool now normalises content via llm_factory.message_text() before parsing.
"""

from types import SimpleNamespace

import pytest

import tools
from llm_factory import message_text


_EXTRACTION_JSON = (
    '[{"source": "User Password", "relation": "PROHIBITS", '
    '"target": "Plaintext Storage", "reason": "forbidden"}, '
    '{"source": "Admin Account", "relation": "REQUIRES", '
    '"target": "MFA", "reason": "mandatory"}]'
)


class TestMessageTextNormalisation:
    def test_str_passthrough(self):
        assert message_text("hello") == "hello"

    def test_gemini_block_list(self):
        blocks = [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]
        assert message_text(blocks) == "ab"

    def test_message_object_with_list_content(self):
        msg = SimpleNamespace(content=[{"type": "text", "text": _EXTRACTION_JSON}])
        assert message_text(msg) == _EXTRACTION_JSON


def _run_extraction_with(monkeypatch, response_content, kg_file):
    """Invoke the tool with a stubbed LLM whose content is response_content."""
    # Point the tool's KG store at a throwaway file so the real seed graph is
    # never touched by the test.
    from kg_store import KnowledgeGraphStore

    store = KnowledgeGraphStore(str(kg_file))
    store.clear()
    monkeypatch.setattr(tools, "_kg_store", store)

    fake = SimpleNamespace(content=response_content)
    monkeypatch.setattr(
        tools, "get_chat_model", lambda **kw: SimpleNamespace(invoke=lambda msgs: fake),
        raising=False,
    )
    # get_chat_model is imported inside the function from llm_factory, so patch there too.
    import llm_factory

    monkeypatch.setattr(
        llm_factory, "get_chat_model", lambda **kw: SimpleNamespace(invoke=lambda msgs: fake)
    )

    result = tools.add_to_knowledge_graph.invoke(
        {"text": "some policy text", "source_name": "unit-test"}
    )
    return result, store


class TestExtractionAcrossProviders:
    def test_ollama_style_str_content(self, monkeypatch, tmp_path):
        result, store = _run_extraction_with(
            monkeypatch, _EXTRACTION_JSON, tmp_path / "kg.json"
        )
        assert "2 relationship" in result
        assert store.get_stats()["num_edges"] == 2

    def test_gemini_style_list_content(self, monkeypatch, tmp_path):
        # The exact failure mode: content is a list of blocks.
        result, store = _run_extraction_with(
            monkeypatch,
            [{"type": "text", "text": _EXTRACTION_JSON}],
            tmp_path / "kg.json",
        )
        assert "list' object has no attribute" not in result
        assert "2 relationship" in result
        assert store.get_stats()["num_edges"] == 2

    def test_json_wrapped_in_prose_and_fence(self, monkeypatch, tmp_path):
        wrapped = "Here are the triplets:\n```json\n" + _EXTRACTION_JSON + "\n```"
        result, store = _run_extraction_with(monkeypatch, wrapped, tmp_path / "kg.json")
        assert "2 relationship" in result

    def test_malformed_content_does_not_crash(self, monkeypatch, tmp_path):
        result, store = _run_extraction_with(
            monkeypatch, "sorry, I cannot do that", tmp_path / "kg.json"
        )
        # No triplets, but a clean message rather than a traceback.
        assert store.get_stats()["num_edges"] == 0
        assert isinstance(result, str)
