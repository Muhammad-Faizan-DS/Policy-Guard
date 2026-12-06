"""Unit tests for the honest Human-in-the-Loop (HITL) trigger (Problem 4).

HITL must be driven by *observable* signals, never the model's self-graded
confidence number:
1. The auditor emitted an uncertainty marker ([HITL_FLAG] / uncertainty phrase).
2. The critic STILL returned FAILED after exhausting self-correction iterations.
3. Retrieval was weak — no regulation chunk cleared the reranker threshold.
"""

from types import SimpleNamespace

from langchain_core.messages import HumanMessage

import agent
from agent import (
    agent_node,
    critic_condition,
    _best_retrieval_score,
    parse_self_reported_confidence,
)
from config import HITL_MIN_RERANK_SCORE


def _fake_llm(content: str, tool_calls=None):
    """Build a stand-in LLM whose invoke() returns a fixed response object."""
    response = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    return SimpleNamespace(invoke=lambda messages: response)


class TestSelfReportedConfidenceIsDisplayOnly:
    def test_low_self_reported_score_does_not_trigger_review(self, monkeypatch):
        # A confident-looking report with a LOW self-graded score and STRONG
        # retrieval must NOT be flagged: the score is not a HITL gate anymore.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        monkeypatch.setattr(agent, "_create_llm", lambda: _fake_llm("All controls satisfied. Confidence Score: 0.10"))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: 5.0)  # strong match

        state = {"messages": [HumanMessage(content="Audit our GDPR posture.")], "iterations": 0}
        result = agent_node(state)

        assert result["confidence_score"] == 0.10
        assert result["requires_human_review"] is False


class TestUncertaintyMarkerTriggersReview:
    def test_hitl_flag_marker_triggers_review(self, monkeypatch):
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        monkeypatch.setattr(
            agent, "_create_llm",
            lambda: _fake_llm("[HITL_FLAG] This clause may vary by jurisdiction."),
        )
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: 5.0)  # strong match

        state = {"messages": [HumanMessage(content="Is X compliant?")], "iterations": 0}
        result = agent_node(state)

        assert result["requires_human_review"] is True

    def test_pending_tool_call_never_triggers_review(self, monkeypatch):
        # Mid-reasoning turns (tool calls pending) are not final drafts.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        monkeypatch.setattr(
            agent, "_create_llm",
            lambda: _fake_llm("[HITL_FLAG] looking...", tool_calls=[{"name": "lookup_regulation", "args": {}}]),
        )
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: -10.0)  # would be weak

        state = {"messages": [HumanMessage(content="Is X compliant?")], "iterations": 0}
        result = agent_node(state)

        assert result["requires_human_review"] is False


class TestWeakRetrievalTriggersReview:
    def test_weak_retrieval_triggers_review(self, monkeypatch):
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        monkeypatch.setattr(agent, "_create_llm", lambda: _fake_llm("Report body, no marker."))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: HITL_MIN_RERANK_SCORE - 1.0)

        state = {"messages": [HumanMessage(content="Obscure niche question")], "iterations": 0}
        result = agent_node(state)

        assert result["requires_human_review"] is True

    def test_strong_retrieval_and_no_marker_does_not_trigger(self, monkeypatch):
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        monkeypatch.setattr(agent, "_create_llm", lambda: _fake_llm("Clean report, no marker."))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: HITL_MIN_RERANK_SCORE + 3.0)

        state = {"messages": [HumanMessage(content="Clear GDPR question")], "iterations": 0}
        result = agent_node(state)

        assert result["requires_human_review"] is False

    def test_missing_retrieval_score_requires_review(self, monkeypatch):
        # Phase 2 fails closed when retrieval is unavailable or empty.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        monkeypatch.setattr(agent, "_create_llm", lambda: _fake_llm("Report, no marker."))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: None)

        state = {"messages": [HumanMessage(content="Question")], "iterations": 0}
        result = agent_node(state)

        assert result["requires_human_review"] is True


class TestBestRetrievalScore:
    def test_prefers_rerank_over_similarity_and_takes_max(self, monkeypatch):
        monkeypatch.setattr(agent, "search_knowledge_base", lambda q: [
            {"rerank_score": 1.5, "similarity_score": 0.9},
            {"rerank_score": 4.2, "similarity_score": 0.8},
        ])
        assert _best_retrieval_score("q") == 4.2

    def test_falls_back_to_similarity_when_no_rerank(self, monkeypatch):
        monkeypatch.setattr(agent, "search_knowledge_base", lambda q: [
            {"similarity_score": 0.7},
            {"similarity_score": 0.3},
        ])
        assert _best_retrieval_score("q") == 0.7

    def test_empty_results_returns_none(self, monkeypatch):
        monkeypatch.setattr(agent, "search_knowledge_base", lambda q: [])
        assert _best_retrieval_score("q") is None

    def test_empty_query_returns_none(self):
        assert _best_retrieval_score("") is None


class TestCriticFailedAfterRetriesEscalates:
    def test_failed_within_budget_loops_back_to_agent(self):
        state = {"critic_status": "FAILED", "iterations": 1}
        assert critic_condition(state) == "agent"

    def test_failed_after_retries_escalates_to_human(self):
        state = {"critic_status": "FAILED", "iterations": 3, "critic_revisions": 1}
        assert critic_condition(state) == "human_gatekeeper"

    def test_passed_with_no_review_ends(self):
        state = {"critic_status": "PASSED", "iterations": 3}
        assert critic_condition(state) == agent.END

    def test_requires_review_escalates_to_human(self):
        state = {"critic_status": "PASSED", "iterations": 3, "requires_human_review": True}
        assert critic_condition(state) == "human_gatekeeper"

    def test_old_approval_cannot_bypass_failed_critic(self):
        state = {
            "critic_status": "FAILED",
            "iterations": 3,
            "requires_human_review": True,
            "human_approved": True,
            "critic_revisions": 1,
        }
        assert critic_condition(state) == "human_gatekeeper"


def test_self_reported_confidence_parses_number():
    assert parse_self_reported_confidence("Confidence Score: 0.42") == 0.42
