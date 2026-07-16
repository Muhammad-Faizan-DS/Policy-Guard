"""Tests for the pluggable LLM backend.

Both providers must stay fully working: selecting Gemini must not break Ollama,
and selecting Ollama must not require any Google credentials.

The provider is read from config at import time, so these tests reload
llm_factory with patched config values rather than mutating os.environ after
the fact.
"""

import importlib

import pytest

import config
import llm_factory


def _reload_factory(monkeypatch, provider, api_key="", model="gemini-2.0-flash"):
    """Re-import llm_factory as if config had been loaded with this provider."""
    monkeypatch.setattr(config, "LLM_PROVIDER", provider, raising=False)
    monkeypatch.setattr(config, "GOOGLE_API_KEY", api_key, raising=False)
    monkeypatch.setattr(config, "GEMINI_MODEL", model, raising=False)
    return importlib.reload(llm_factory)


@pytest.fixture(autouse=True)
def _restore_factory():
    # Leave the module in its real, config-driven state for other test files.
    yield
    importlib.reload(llm_factory)


class TestProviderSelection:
    def test_ollama_builds_chat_ollama(self, monkeypatch):
        f = _reload_factory(monkeypatch, "ollama")
        model = f.get_chat_model(temperature=0.1, max_tokens=64)
        assert type(model).__name__ == "ChatOllama"
        assert f.active_provider() == "ollama"

    def test_gemini_builds_chat_google(self, monkeypatch):
        f = _reload_factory(monkeypatch, "gemini", api_key="test-key")
        model = f.get_chat_model(temperature=0.1, max_tokens=64)
        assert type(model).__name__ == "ChatGoogleGenerativeAI"
        assert f.active_provider() == "gemini"

    def test_ollama_needs_no_google_key(self, monkeypatch):
        # Selecting Ollama must never require Google credentials.
        f = _reload_factory(monkeypatch, "ollama", api_key="")
        assert f.get_chat_model(temperature=0.1) is not None

    def test_gemini_without_key_raises_actionable_error(self, monkeypatch):
        f = _reload_factory(monkeypatch, "gemini", api_key="")
        with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
            f.get_chat_model(temperature=0.1)


class TestActiveModelName:
    def test_reports_ollama_model(self, monkeypatch):
        f = _reload_factory(monkeypatch, "ollama")
        assert f.active_model_name() == config.OLLAMA_MODEL

    def test_reports_gemini_model(self, monkeypatch):
        f = _reload_factory(monkeypatch, "gemini", api_key="k", model="gemini-2.0-flash")
        assert f.active_model_name() == "gemini-2.0-flash"


class TestReadiness:
    def test_gemini_ready_only_with_key(self, monkeypatch):
        assert _reload_factory(monkeypatch, "gemini", api_key="k").is_llm_ready() is True
        assert _reload_factory(monkeypatch, "gemini", api_key="").is_llm_ready() is False

    def test_gemini_readiness_never_probes_ollama(self, monkeypatch):
        # A Gemini deployment must not be marked unhealthy because a local
        # Ollama server is down — it must not even look.
        f = _reload_factory(monkeypatch, "gemini", api_key="k")

        def _boom(*a, **k):
            raise AssertionError("Ollama must not be probed when provider=gemini")

        monkeypatch.setattr(f.requests, "get", _boom)
        assert f.is_llm_ready() is True

    def test_ollama_readiness_checks_server(self, monkeypatch):
        f = _reload_factory(monkeypatch, "ollama")

        class _Resp:
            status_code = 200

            @staticmethod
            def json():
                return {"models": [{"name": config.OLLAMA_MODEL}]}

        monkeypatch.setattr(f.requests, "get", lambda *a, **k: _Resp())
        assert f.is_llm_ready() is True

    def test_ollama_not_ready_when_model_missing(self, monkeypatch):
        f = _reload_factory(monkeypatch, "ollama")

        class _Resp:
            status_code = 200

            @staticmethod
            def json():
                return {"models": [{"name": "some-other-model"}]}

        monkeypatch.setattr(f.requests, "get", lambda *a, **k: _Resp())
        assert f.is_llm_ready() is False


class TestUnavailableMessage:
    def test_gemini_message_mentions_key_not_ollama(self, monkeypatch):
        msg = _reload_factory(monkeypatch, "gemini").llm_unavailable_message()
        assert "GOOGLE_API_KEY" in msg
        assert "ollama serve" not in msg.lower()

    def test_gemini_message_does_not_blame_the_key_alone(self, monkeypatch):
        # Observed live: a valid key hit a 429 daily-quota cap and the message
        # claimed the key was "missing or rejected", pointing at the wrong fix.
        msg = _reload_factory(monkeypatch, "gemini", api_key="valid").llm_unavailable_message()
        assert "quota" in msg.lower()
        assert "rejected" not in msg.lower()

    def test_ollama_message_mentions_ollama(self, monkeypatch):
        msg = _reload_factory(monkeypatch, "ollama").llm_unavailable_message()
        assert "ollama" in msg.lower()


class TestConfigValidation:
    def test_supported_providers_declared(self):
        assert config.SUPPORTED_LLM_PROVIDERS == ("ollama", "gemini")

    def test_api_key_is_not_hardcoded_in_config_source(self):
        # The key must come from the environment only — never a tracked file.
        src = open("config.py", encoding="utf-8").read()
        assert 'GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")' in src
