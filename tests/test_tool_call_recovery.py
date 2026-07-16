"""Tests for recovering tool calls the model prints as text.

llama3.2:3b emits proper structured tool_calls on the opening turn, but once
tool results come back it sometimes prints the next call as a JSON blob in the
message content. Ollama does not parse that, so without recovery the blob
reaches the user as the finished audit report.
"""

from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage, ToolMessage

import agent
from agent import _extract_text_tool_call, _last_tool_output, agent_node


# The exact blob observed in the browser during a live run.
OBSERVED_BLOB = (
    '{"name": "generate_audit_report", "parameters": {'
    '"title":"Password Storage Compliance Issue",'
    '"scope":"PCI-DSS Requirement 3 and 4 Violation",'
    '"findings":"MD5 with no salt is insecure.",'
    '"framework":"PCI-DSS"}}'
)


class TestExtractTextToolCall:
    def test_recovers_observed_blob(self):
        got = _extract_text_tool_call(OBSERVED_BLOB)
        assert got is not None
        assert got["name"] == "generate_audit_report"
        assert got["args"]["title"] == "Password Storage Compliance Issue"
        assert got["args"]["framework"] == "PCI-DSS"

    def test_accepts_arguments_key(self):
        blob = '{"name": "lookup_regulation", "arguments": {"framework": "GDPR", "section": "Article 17"}}'
        got = _extract_text_tool_call(blob)
        assert got["name"] == "lookup_regulation"
        assert got["args"]["section"] == "Article 17"

    def test_finds_blob_wrapped_in_prose(self):
        blob = 'Sure, I will do that.\n{"name": "generate_audit_report", "parameters": {"title":"X"}}\nDone.'
        got = _extract_text_tool_call(blob)
        assert got is not None
        assert got["name"] == "generate_audit_report"

    def test_ignores_ordinary_prose(self):
        assert _extract_text_tool_call("MD5 is not compliant with PCI-DSS.") is None

    def test_ignores_unknown_tool_name(self):
        assert _extract_text_tool_call('{"name": "rm_rf", "parameters": {}}') is None

    def test_ignores_non_tool_json(self):
        assert _extract_text_tool_call('{"risk": "high", "score": 0.4}') is None

    def test_ignores_malformed_json(self):
        assert _extract_text_tool_call('{"name": "generate_audit_report", ') is None

    def test_empty_input(self):
        assert _extract_text_tool_call("") is None


class TestAgentNodeReissuesRecoveredCall:
    def test_text_blob_becomes_real_tool_call(self, monkeypatch):
        # The blob must not survive as report content — it must become a call.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        fake = SimpleNamespace(content=OBSERVED_BLOB, tool_calls=[])
        monkeypatch.setattr(agent, "_create_llm", lambda: SimpleNamespace(invoke=lambda m: fake))

        result = agent_node({"messages": [HumanMessage(content="audit us")], "iterations": 0})

        msg = result["messages"][0]
        assert len(msg.tool_calls) == 1
        assert msg.tool_calls[0]["name"] == "generate_audit_report"
        assert msg.content == ""          # raw JSON never shown as the report
        assert result["requires_human_review"] is False   # a call is not a final draft

    def test_repeat_report_call_presents_prior_output(self, monkeypatch):
        # Observed live: the model kept re-requesting generate_audit_report after
        # it had already run, looping until the recursion limit with no answer.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        looping = SimpleNamespace(
            content="",
            tool_calls=[{"name": "generate_audit_report", "args": {"title": "X"}, "id": "c1"}],
        )
        monkeypatch.setattr(agent, "_create_llm", lambda: SimpleNamespace(invoke=lambda m: looping))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: 5.0)

        produced = "# COMPLIANCE AUDIT REPORT\nMD5 is non-compliant."
        state = {
            "messages": [
                HumanMessage(content="audit us"),
                ToolMessage(content=produced, name="generate_audit_report", tool_call_id="c0"),
            ],
            "iterations": 1,
        }
        result = agent_node(state)

        msg = result["messages"][0]
        assert not getattr(msg, "tool_calls", [])   # loop broken
        assert msg.content == produced              # real tool output, not invented

    def test_first_report_call_is_allowed_through(self, monkeypatch):
        # With no prior report, the call must proceed normally to the tool node.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        first = SimpleNamespace(
            content="",
            tool_calls=[{"name": "generate_audit_report", "args": {"title": "X"}, "id": "c1"}],
        )
        monkeypatch.setattr(agent, "_create_llm", lambda: SimpleNamespace(invoke=lambda m: first))

        result = agent_node({"messages": [HumanMessage(content="audit us")], "iterations": 0})
        assert len(result["messages"][0].tool_calls) == 1

    def test_last_tool_output_picks_most_recent(self):
        msgs = [
            ToolMessage(content="old", name="generate_audit_report", tool_call_id="a"),
            ToolMessage(content="other", name="check_compliance", tool_call_id="b"),
            ToolMessage(content="new", name="generate_audit_report", tool_call_id="c"),
        ]
        assert _last_tool_output(msgs, "generate_audit_report") == "new"
        assert _last_tool_output(msgs, "lookup_regulation") is None

    def test_last_tool_output_skips_error_results(self):
        # Observed live: the tool errored on bad kwargs and the error text was
        # presented to the user as the finished audit report.
        err = "Error invoking tool 'generate_audit_report' with kwargs {...}: title: Field required"
        msgs = [
            ToolMessage(content="real report", name="generate_audit_report", tool_call_id="a"),
            ToolMessage(content=err, name="generate_audit_report", tool_call_id="b"),
        ]
        assert _last_tool_output(msgs, "generate_audit_report") == "real report"

    def test_last_tool_output_skips_status_error(self):
        msgs = [
            ToolMessage(content="boom", name="generate_audit_report", tool_call_id="a", status="error"),
        ]
        assert _last_tool_output(msgs, "generate_audit_report") is None

    def test_ordinary_report_is_left_alone(self, monkeypatch):
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        report = "# Report\nMD5 is non-compliant. Confidence Score: 0.9"
        fake = SimpleNamespace(content=report, tool_calls=[])
        monkeypatch.setattr(agent, "_create_llm", lambda: SimpleNamespace(invoke=lambda m: fake))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: 5.0)

        result = agent_node({"messages": [HumanMessage(content="audit us")], "iterations": 0})

        assert result["messages"][0].content == report
        assert not getattr(result["messages"][0], "tool_calls", [])


class TestStripRolePrefix:
    def test_strips_leaked_assistant_line(self):
        from agent import strip_role_prefix
        # Observed live: the report rendered with a bare "assistant" first line.
        assert strip_role_prefix("assistant\n\n# REPORT\nbody").startswith("# REPORT")

    def test_strips_role_with_colon(self):
        from agent import strip_role_prefix
        assert strip_role_prefix("Assistant: # REPORT").strip() == "# REPORT"

    def test_leaves_real_content_untouched(self):
        from agent import strip_role_prefix
        text = "# COMPLIANCE AUDIT REPORT\nThe assistant reviewed the policy."
        assert strip_role_prefix(text) == text

    def test_handles_empty(self):
        from agent import strip_role_prefix
        assert strip_role_prefix("") == ""


class TestMessageTextNormalisation:
    """Gemini returns content as a list of blocks; Ollama returns str.

    Observed live: the list reached the confidence regex and the run rendered
    "expected string or bytes-like object, got 'list'" as the audit report.
    """

    def test_plain_string_passthrough(self):
        from agent import _message_text
        assert _message_text("hello") == "hello"

    def test_gemini_block_list(self):
        from agent import _message_text
        blocks = [{"type": "text", "text": "part one. "}, {"type": "text", "text": "part two."}]
        assert _message_text(blocks) == "part one. part two."

    def test_list_of_bare_strings(self):
        from agent import _message_text
        assert _message_text(["a", "b"]) == "ab"

    def test_message_object_with_list_content(self):
        from agent import _message_text
        msg = SimpleNamespace(content=[{"type": "text", "text": "report body"}])
        assert _message_text(msg) == "report body"

    def test_none_content(self):
        from agent import _message_text
        assert _message_text(SimpleNamespace(content=None)) == ""

    def test_agent_node_handles_gemini_list_content(self, monkeypatch):
        # End-to-end through agent_node: list content must not crash the run.
        monkeypatch.setattr(agent, "is_llm_ready", lambda: True)
        fake = SimpleNamespace(
            content=[{"type": "text", "text": "All good. Confidence Score: 0.95"}],
            tool_calls=[],
        )
        monkeypatch.setattr(agent, "_create_llm", lambda: SimpleNamespace(invoke=lambda m: fake))
        monkeypatch.setattr(agent, "_best_retrieval_score", lambda q: 5.0)

        result = agent_node({"messages": [HumanMessage(content="audit us")], "iterations": 0})
        assert result["confidence_score"] == 0.95
        assert result["requires_human_review"] is False
