"""Unit tests for the Legal Critic Agent verdict parsing and honesty guarantees.

Covers:
- The exact regression from Problem 3: a bare "FAILED" substring must NOT flip a
  PASSED verdict (e.g. "No controls failed. Critic Status: PASSED" -> PASSED).
- The Problem 1/2 honesty guarantee: with no live LLM the critic raises
  LLMUnavailableError instead of fabricating a verdict.
"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

import agent
from agent import (
    critic_node,
    parse_critic_status,
    LLMUnavailableError,
    create_compliance_agent,
)


class TestParseCriticStatus:
    def test_prose_mentioning_failed_parses_as_passed(self):
        # The exact regression being fixed: bare "failed" in prose must not win.
        assert parse_critic_status("No controls failed. Critic Status: PASSED") == "PASSED"

    def test_explicit_failed_marker(self):
        assert parse_critic_status("- Missing GDPR Art. 32\nCritic Status: FAILED") == "FAILED"

    def test_explicit_passed_marker_on_own_line(self):
        assert parse_critic_status("All good.\nCritic Status: PASSED") == "PASSED"

    def test_last_marker_wins_when_both_present(self):
        text = "Critic Status: FAILED\nAfter revision:\nCritic Status: PASSED"
        assert parse_critic_status(text) == "PASSED"

    def test_no_marker_returns_none(self):
        assert parse_critic_status("The report looks reasonable overall.") is None

    def test_empty_returns_none(self):
        assert parse_critic_status("") is None


class TestCriticHonesty:
    def test_raises_when_llm_unavailable(self, monkeypatch):
        monkeypatch.setattr(agent, "is_ollama_model_ready", lambda: False)
        state = {
            "messages": [AIMessage(content="# COMPLIANCE AUDIT REPORT\nDraft findings.")],
            "iterations": 0,
        }
        with pytest.raises(LLMUnavailableError):
            critic_node(state)

    def test_does_not_fabricate_across_iterations(self, monkeypatch):
        monkeypatch.setattr(agent, "is_ollama_model_ready", lambda: False)
        report = [AIMessage(content="# COMPLIANCE AUDIT REPORT\nDraft findings.")]
        for iterations in (0, 1, 2, 3):
            with pytest.raises(LLMUnavailableError):
                critic_node({"messages": report, "iterations": iterations})

    def test_empty_messages_short_circuits_without_llm(self):
        result = critic_node({"messages": [], "iterations": 0})
        assert result["critic_status"] == "PASSED"
        assert result["critic_feedback"] == ""

    def test_graph_propagates_error_when_llm_unavailable(self, monkeypatch):
        # End-to-end: the compiled graph must surface the critic's error rather
        # than swallowing it and shipping a fabricated verdict.
        monkeypatch.setattr(agent, "is_ollama_model_ready", lambda: False)
        graph = create_compliance_agent()
        config = {
            "configurable": {"thread_id": "test_critic_error_thread"},
            "recursion_limit": 20,
        }
        msg = [HumanMessage(content="Generate a SOC 2 audit report for access controls")]
        with pytest.raises(LLMUnavailableError):
            list(graph.stream({"messages": msg}, config=config))
