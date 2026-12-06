"""Single place where the chat model object is constructed.

The provider is chosen by LLM_PROVIDER (see config.py). Nothing else in the
system is provider-aware: the LangGraph wiring, ToolNode, checkpointer, tools,
RAG, critic loop and HITL gatekeeper all receive an ordinary LangChain chat
model and behave identically either way.

Adding a provider means adding a branch in get_chat_model() and a readiness
check in is_llm_ready() — nothing further.
"""

from __future__ import annotations

import requests

from config import (
    GEMINI_MODEL,
    GOOGLE_API_KEY,
    LLM_PROVIDER,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_NUM_CTX,
    OLLAMA_TEMPERATURE,
)


def message_text(msg_or_content) -> str:
    """Normalise an LLM message's content to plain text, provider-agnostic.

    Ollama returns ``content`` as a str; Gemini returns a LIST of content
    blocks (dicts with a 'text' key, or bare strings). Callers that do
    ``response.content.strip()`` crash on Gemini with
    "'list' object has no attribute 'strip'". Route content through here first.
    """
    content = getattr(msg_or_content, "content", msg_or_content)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return "" if content is None else str(content)


def active_provider() -> str:
    """Return the configured provider name ("ollama" | "gemini")."""
    return LLM_PROVIDER


def active_model_name() -> str:
    """Return the model id of the configured provider, for display/health."""
    return GEMINI_MODEL if LLM_PROVIDER == "gemini" else OLLAMA_MODEL


def get_chat_model(
    *,
    temperature: float = OLLAMA_TEMPERATURE,
    max_tokens: int | None = None,
    context_window: int | None = OLLAMA_NUM_CTX,
    timeout: float = 120,
):
    """Build a chat model for the configured provider.

    Parameters are expressed in provider-neutral terms and mapped per backend:

    - ``max_tokens``     -> Ollama ``num_predict``      / Gemini ``max_output_tokens``
    - ``context_window`` -> Ollama ``num_ctx``          / no Gemini equivalent (ignored;
                            Gemini's context window is fixed by the model)

    Callers keep their own caching — this function always returns a new object.
    """
    if LLM_PROVIDER == "gemini":
        # Imported lazily so an Ollama-only install does not need the Google
        # package, and vice versa.
        from langchain_google_genai import ChatGoogleGenerativeAI

        if not GOOGLE_API_KEY:
            raise ValueError(
                "LLM_PROVIDER=gemini but GOOGLE_API_KEY is not set. "
                "Add it to your .env file (never to a tracked file)."
            )
        return ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=GOOGLE_API_KEY,
            temperature=temperature,
            max_output_tokens=max_tokens,
            timeout=timeout,
            max_retries=0,
        )

    from langchain_ollama import ChatOllama

    # Unchanged from the original Ollama configuration.
    kwargs = {
        "model": OLLAMA_MODEL,
        "base_url": OLLAMA_BASE_URL,
        "temperature": temperature,
        "client_kwargs": {"timeout": timeout},
    }
    if context_window is not None:
        kwargs["num_ctx"] = context_window
    if max_tokens is not None:
        kwargs["num_predict"] = max_tokens
    return ChatOllama(**kwargs)


def llm_unavailable_message() -> str:
    """Actionable message telling the operator how to bring the LLM online.

    The Gemini text deliberately does not assert a single cause. agent_node
    prepends this to any failed invocation, and the most common real failure is
    a 429 quota exhaustion on a key that is perfectly valid — claiming the key
    is "missing or rejected" there would send the operator hunting the wrong
    problem. The underlying provider error is appended by the caller.
    """
    if LLM_PROVIDER == "gemini":
        return (
            f"Gemini call could not be completed for model '{GEMINI_MODEL}'. "
            f"Check, in order: (1) GOOGLE_API_KEY is set in .env, (2) the free-tier "
            f"quota for this model is not exhausted (it is per-day, per-project, "
            f"per-model), (3) the model name is valid."
        )
    return (
        f"Ollama is not reachable at {OLLAMA_BASE_URL} or model '{OLLAMA_MODEL}' "
        f"is not pulled. Run: ollama serve && ollama pull {OLLAMA_MODEL}"
    )


def is_llm_ready() -> bool:
    """Whether the configured provider can serve a request.

    Ollama: the server answers and the model is pulled.
    Gemini: an API key is present. This is deliberately a local check — it does
    not spend a network call (and quota) on every readiness probe, so a wrong
    or revoked key surfaces as an error at call time, not here.
    """
    if LLM_PROVIDER == "gemini":
        return bool(GOOGLE_API_KEY)

    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=1)
        if response.status_code == 200:
            models = response.json().get("models", [])
            for m in models:
                if OLLAMA_MODEL in m.get("name", ""):
                    return True
    except Exception:
        pass
    return False
