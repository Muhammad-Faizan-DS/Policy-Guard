"""
LangGraph agent definition for the Autonomous Compliance & Audit Agent.

Implements a ReAct (Reasoning + Acting) loop using:
- Ollama for local LLM inference (free, private)
- LangGraph for stateful graph orchestration
- Custom compliance tools for search, lookup, checking, and reporting
"""

import json
import logging
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from typing_extensions import TypedDict

import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver

logger = logging.getLogger(__name__)


from config import (
    OLLAMA_MODEL,
    OLLAMA_BASE_URL,
    OLLAMA_TEMPERATURE,
    OLLAMA_NUM_CTX,
    RECURSION_LIMIT,
    SYSTEM_PROMPT,
    HITL_FLAG,
    HITL_UNCERTAINTY_PHRASES,
    HITL_MIN_RERANK_SCORE,
    CRITIC_PROMPT,
    CHECKPOINT_DB_PATH,
)
from tools import ALL_TOOLS
from llm_factory import (
    get_chat_model,
    llm_unavailable_message,
    is_llm_ready as _llm_factory_is_ready,
)


import re

# ──────────────────────────────────────────────
#  State Definition
# ──────────────────────────────────────────────
class ComplianceState(TypedDict):
    """State for the compliance audit agent.

    Attributes
    ----------
    messages : list
        Conversation history (system + human + AI + tool messages).
        Uses LangGraph's add_messages reducer for automatic merging.
    """
    messages: Annotated[list, add_messages]
    confidence_score: float
    requires_human_review: bool
    human_approved: bool
    iterations: int
    critic_feedback: str
    critic_status: str
    audit_id: str
    critic_revisions: int



def parse_self_reported_confidence(text: str) -> float:
    """Extract the model's SELF-REPORTED confidence score from its response.

    This is the number the LLM writes after ``Confidence Score:``. It is
    self-graded and uncalibrated — a small local model has no reliable sense of
    its own accuracy — so it is surfaced for display only and MUST NOT be used
    as the primary gate for human-in-the-loop review. HITL is instead driven by
    observable signals: an emitted uncertainty marker, a critic that keeps
    FAILING, or weak retrieval (see ``agent_node`` / ``critic_condition``).
    """
    if not text:
        return 0.90

    # Match "Confidence Score: 0.85" or similar
    match = re.search(r"confidence\s*score:\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass
            
    # Fallback heuristic based on uncertainty/HITL flags
    text_lower = text.lower()
    for phrase in HITL_UNCERTAINTY_PHRASES:
        if phrase.lower() in text_lower:
            return 0.70 # Low confidence!
            
    return 0.90 # High confidence by default



# ──────────────────────────────────────────────
#  LLM Initialization
# ──────────────────────────────────────────────
_cached_llm = None
_cached_llm_with_tools = None
_cached_critic_llm = None

def _create_llm(with_tools: bool = True):
    """Create and configure the chat LLM with tool bindings, caching instances for speed.

    The concrete backend (Ollama or Gemini) comes from get_chat_model(); the
    settings below are the ones this node has always used.
    """
    global _cached_llm, _cached_llm_with_tools
    if with_tools and _cached_llm_with_tools is not None:
        return _cached_llm_with_tools
    if not with_tools and _cached_llm is not None:
        return _cached_llm

    llm = get_chat_model(
        temperature=OLLAMA_TEMPERATURE,
        context_window=OLLAMA_NUM_CTX,
        max_tokens=512,  # Limit max tokens to make generation significantly faster
    )
    if with_tools:
        _cached_llm_with_tools = llm.bind_tools(ALL_TOOLS)
        return _cached_llm_with_tools
    else:
        _cached_llm = llm
        return _cached_llm

import requests
from regulations import search_knowledge_base, lookup, get_frameworks, get_sections

# ──────────────────────────────────────────────
#  LLM Readiness & Failure Handling
# ──────────────────────────────────────────────
class LLMUnavailableError(RuntimeError):
    """Raised when a graph node needs a live LLM judgement but none is available.

    A compliance tool must fail loudly rather than fabricate audit content, so
    every entry point (CLI, FastAPI, Streamlit) surfaces this error instead of
    returning a guessed result.
    """


def _llm_unavailable_message() -> str:
    """Actionable message telling the operator how to bring the LLM online.

    Provider-aware: it never tells a Gemini operator to start Ollama.
    """
    return llm_unavailable_message()


def is_llm_ready() -> bool:
    """Whether the configured provider (Ollama or Gemini) can serve a request."""
    return _llm_factory_is_ready()


# ──────────────────────────────────────────────
#  Retrieval Quality (for honest HITL)
# ──────────────────────────────────────────────
def _last_human_query(messages: list) -> str:
    """Return the text of the most recent human turn, or '' if none."""
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return msg.content if isinstance(msg.content, str) else str(msg.content)
    return ""


def _best_retrieval_score(query: str) -> float | None:
    """Return the best reranker score among regulation chunks retrieved for a query.

    Used to detect *weak retrieval*: when nothing in the knowledge base is a
    strong match, the audit rests on thin ground and should be escalated to a
    human. Prefers the cross-encoder ``rerank_score``; falls back to
    ``similarity_score``. Returns None when retrieval is unavailable or empty,
    which callers now treat as insufficient evidence requiring human review.
    """
    if not query or not query.strip():
        return None
    try:
        matches = search_knowledge_base(query)
    except Exception as e:
        logger.warning("Retrieval scoring failed: %s", e)
        return None
    if not matches:
        return None

    scores = []
    for m in matches:
        rerank = m.get("rerank_score")
        if rerank is not None:
            scores.append(float(rerank))
            continue
        similarity = m.get("similarity_score")
        if similarity is not None:
            scores.append(float(similarity))
    if not scores:
        return None
    return max(scores)


# ──────────────────────────────────────────────
#  Message Content Normalisation
# ──────────────────────────────────────────────
def _message_text(msg_or_content) -> str:
    """Normalise a message's content to plain text.

    Ollama returns ``content`` as a str, but Gemini returns a LIST of content
    blocks (dicts with a 'text' key, or bare strings). Every downstream
    consumer here — the confidence regex, critic marker parsing, HITL phrase
    scanning, the report renderer — assumes str, and passing the list through
    surfaced live as "expected string or bytes-like object, got 'list'"
    rendered where the audit report should have been.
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


# ──────────────────────────────────────────────
#  Text-Embedded Tool Call Recovery
# ──────────────────────────────────────────────
_TOOL_NAMES = {t.name for t in ALL_TOOLS}


def _last_tool_output(messages: list, tool_name: str) -> str | None:
    """Return the most recent *successful* output of ``tool_name``.

    Failed invocations are skipped: ToolNode turns an exception into an
    ordinary ToolMessage whose content is the error text, and presenting that
    to the user as the finished audit report would be worse than looping.
    """
    for msg in reversed(messages):
        if not isinstance(msg, ToolMessage) or getattr(msg, "name", None) != tool_name:
            continue
        if getattr(msg, "status", None) == "error":
            continue
        text = str(msg.content or "").strip()
        if not text or text.startswith("Error invoking tool"):
            continue
        return text
    return None


def _extract_text_tool_call(content: str) -> dict | None:
    """Recover a tool call the model printed as text instead of emitting properly.

    Small local models emit correct structured tool_calls on the opening turn,
    but once tool results come back they sometimes print the next call as a raw
    JSON blob in the message content. Ollama does not parse that, so the blob
    would otherwise be surfaced to the user *as the audit report*.

    This only re-reads a call the model actually asked for — it never invents
    one. Returns {"name": str, "args": dict} or None if the content is ordinary
    prose.
    """
    if not content or "{" not in content:
        return None

    # Scan every balanced {...} span; the blob is usually the whole message but
    # can be wrapped in prose or a ```json fence.
    for start in (i for i, ch in enumerate(content) if ch == "{"):
        depth = 0
        for end in range(start, len(content)):
            if content[end] == "{":
                depth += 1
            elif content[end] == "}":
                depth -= 1
                if depth != 0:
                    continue
                try:
                    blob = json.loads(content[start:end + 1])
                except (json.JSONDecodeError, ValueError):
                    break
                if not isinstance(blob, dict):
                    break
                name = blob.get("name")
                if name not in _TOOL_NAMES:
                    break
                args = blob.get("parameters", blob.get("arguments", {}))
                if not isinstance(args, dict):
                    break
                logger.warning(
                    "Recovered '%s' tool call that the model emitted as text.", name
                )
                return {"name": name, "args": args}
    return None


# ──────────────────────────────────────────────
#  Graph Nodes
# ──────────────────────────────────────────────
def agent_node(state: ComplianceState) -> dict:
    """The 'brain' node — calls the LLM to decide on next action.

    Requires a live Ollama LLM. If Ollama is unreachable or the model is not
    pulled, raises LLMUnavailableError rather than fabricating audit content.
    """
    messages_to_send = list(state.get("messages", []))
    critic_feedback = state.get("critic_feedback", "")
    curr_iterations = state.get("iterations", 0) or 0

    # Inject Critic Agent's feedback if we are in a self-correction iteration
    if critic_feedback and curr_iterations > 0:
        messages_to_send.append(
            SystemMessage(
                content=f"CRITIC AGENT FEEDBACK:\n{critic_feedback}\n\n"
                "Please self-correct and rewrite the compliance report, addressing all points above."
            )
        )

    if not is_llm_ready():
        raise LLMUnavailableError(_llm_unavailable_message())

    try:
        llm_with_tools = _create_llm()
        response = llm_with_tools.invoke(messages_to_send)
    except Exception as e:
        raise LLMUnavailableError(
            f"{_llm_unavailable_message()} (underlying error: {e})"
        ) from e

    content = _message_text(response)
    score = parse_self_reported_confidence(content)
    has_tool_calls = hasattr(response, "tool_calls") and len(response.tool_calls) > 0

    # The model sometimes prints a tool call as text rather than emitting it.
    # Re-issue it as a real call so the tool runs, instead of letting the raw
    # JSON blob reach the user as the finished report.
    if not has_tool_calls:
        recovered = _extract_text_tool_call(content)
        if recovered:
            response = AIMessage(
                content="",
                tool_calls=[{
                    "name": recovered["name"],
                    "args": recovered["args"],
                    "id": f"call_{uuid4().hex[:8]}",
                }],
            )
            content = ""
            has_tool_calls = True

    # generate_audit_report is terminal — its output IS the finished report.
    # The graph routes tools back to the agent, and small models respond by
    # requesting the same report again, looping until the recursion limit and
    # never producing a final answer. If it has already run, present what it
    # actually returned rather than calling it a second time.
    if has_tool_calls and any(
        tc["name"] == "generate_audit_report" for tc in response.tool_calls
    ):
        prior_report = _last_tool_output(messages_to_send, "generate_audit_report")
        if prior_report:
            logger.warning(
                "generate_audit_report already produced a report; presenting it "
                "instead of re-calling the tool."
            )
            response = AIMessage(content=prior_report)
            content = prior_report
            has_tool_calls = False

    # HITL is driven by observable signals, never the model's self-graded score.
    # Only a *final* draft (no pending tool calls) can trigger review here.
    requires_review = False
    if not has_tool_calls:
        # Signal 1: the model explicitly flagged uncertainty ([HITL_FLAG] or an
        # uncertainty phrase from config).
        marker_present = bool(detect_hitl_flags(content))
        # Signal 3: retrieval was weak — no regulation chunk cleared the reranker
        # threshold, so the report rests on thin evidence.
        best_score = _best_retrieval_score(_last_human_query(messages_to_send))
        weak_retrieval = best_score is None or best_score < HITL_MIN_RERANK_SCORE
        requires_review = marker_present or weak_retrieval

    return {
        "messages": [response],
        "confidence_score": score,
        "requires_human_review": requires_review,
        "iterations": curr_iterations + 1,
        "critic_revisions": state.get("critic_revisions", 0) + (1 if state.get("critic_status") == "FAILED" else 0),
        "critic_status": "PENDING",
    }


def human_gatekeeper_node(state: ComplianceState) -> dict:
    """Pass-through node for Human-in-the-Loop review.
    
    Once the human approves or edits the decision, they update the state to human_approved=True.
    This node then clears the requires_human_review flag.
    """
    if not state.get("human_approved"):
        raise ValueError("Explicit review authorization is required")
    return {"requires_human_review": False}


def gatekeeper_condition(state: ComplianceState):
    """Routing condition after Auditor Agent (agent node)."""
    messages = state.get("messages", [])
    if not messages:
        return END

    last_message = messages[-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"

    # Draft report ready, route to Critic Agent for review
    return "critic"


class CriticVerdict(BaseModel):
    """Structured verdict returned by the Legal Critic Agent."""

    status: Literal["PASSED", "FAILED", "NEEDS_REVIEW"]
    feedback: str = Field(default="")


def _get_critic_llm():
    """Return the cached critic LLM (temperature 0 for deterministic judgement)."""
    global _cached_critic_llm
    if _cached_critic_llm is None:
        _cached_critic_llm = get_chat_model(
            temperature=0.0,
            context_window=4096,
            max_tokens=150,  # Fast prediction limit
        )
    return _cached_critic_llm


def parse_critic_status(content: str) -> str | None:
    """Parse the critic verdict from a plain-text response.

    Only the anchored ``Critic Status: <verdict>`` marker counts — never a bare
    ``FAILED`` substring, which misfires on prose like "No controls failed".
    Contradictory or absent markers return None. Legacy verdicts cannot certify
    source support; the document audit uses strict structured judgments instead.
    """
    if not content:
        return None
    passed_idx = content.rfind("Critic Status: PASSED")
    failed_idx = content.rfind("Critic Status: FAILED")
    if passed_idx != -1 and failed_idx != -1:
        return None
    if passed_idx == -1 and failed_idx == -1:
        return None
    return "FAILED" if failed_idx > passed_idx else "PASSED"


def critic_node(state: ComplianceState) -> dict:
    """Evaluate compliance report and rate it as PASSED or FAILED.

    Requires a live Ollama LLM to actually judge the report. Never fabricates
    a verdict — if no LLM judgement can be obtained, raises LLMUnavailableError.
    Uses structured output as the primary path, falling back to anchored
    marker parsing when the small model fails to produce valid structure.
    """
    messages = state.get("messages", [])
    if not messages:
        return {"critic_status": "NEEDS_REVIEW", "critic_feedback": "No report to verify."}

    last_msg = messages[-1]
    report_content = _message_text(last_msg)

    if not is_llm_ready():
        raise LLMUnavailableError(_llm_unavailable_message())

    critic_llm = _get_critic_llm()
    prompt = CRITIC_PROMPT.format(report=report_content)

    # Primary path: structured output constrained to CriticVerdict.
    try:
        verdict = critic_llm.with_structured_output(CriticVerdict).invoke(
            [HumanMessage(content=prompt)]
        )
        if isinstance(verdict, CriticVerdict):
            feedback = (verdict.feedback or "").strip()
            return {
                "critic_status": "NEEDS_REVIEW",
                "critic_feedback": feedback or "Legacy question workflow has no immutable evidence bundle. Use the document audit workspace for source validation.",
            }
    except Exception as e:
        logger.warning(
            "Critic structured output unavailable, falling back to text parse: %s", e
        )

    # Fallback path: plain-text response parsed via the anchored status marker.
    try:
        response = critic_llm.invoke([HumanMessage(content=prompt)])
    except Exception as e:
        raise LLMUnavailableError(
            f"{_llm_unavailable_message()} (critic invocation failed: {e})"
        ) from e

    content = _message_text(response).strip()
    status = parse_critic_status(content)
    if status is None:
        # The critic responded but gave no anchored verdict. Accept the report to
        # avoid an unbounded self-correction loop; a genuine verdict was simply
        # not extractable from this response.
        logger.warning("Critic produced no unambiguous status marker; human review required.")
        status = "NEEDS_REVIEW"

    return {
        "critic_status": "NEEDS_REVIEW",
        "critic_feedback": content or "No evidence-grounded verdict was produced.",
    }


def critic_condition(state: ComplianceState):
    """Conditional edge after the Critic Agent has run."""
    status = state.get("critic_status", "NEEDS_REVIEW")
    revisions = state.get("critic_revisions", 0) or 0

    # Still failing and self-correction budget remains: loop back to fix it.
    if status == "FAILED" and revisions < 1:
        return "agent"

    # An old approval must never bypass the current verdict.
    # Signal 2: the critic STILL returned FAILED after exhausting the allowed
    # self-correction iterations — the auditor could not fix it alone, so a
    # human must review rather than shipping a report the critic rejected.
    failed_after_retries = status != "PASSED"

    if failed_after_retries or state.get("requires_human_review"):
        return "human_gatekeeper"

    return END



# ──────────────────────────────────────────────
#  Graph Construction
# ──────────────────────────────────────────────
def create_compliance_agent() -> StateGraph:
    """Build and compile the LangGraph compliance agent with memory checkpointer.
    
    Integrates the Legal Critic Agent self-correction loop.
    Pauses execution at 'human_gatekeeper' if human review is required.
    """
    graph_builder = StateGraph(ComplianceState)

    # Add nodes
    graph_builder.add_node("agent", agent_node)
    graph_builder.add_node("tools", ToolNode(ALL_TOOLS))
    graph_builder.add_node("critic", critic_node)
    graph_builder.add_node("human_gatekeeper", human_gatekeeper_node)

    # Wire START
    graph_builder.add_edge(START, "agent")

    # Routing from agent node: tools or critic
    graph_builder.add_conditional_edges(
        "agent",
        gatekeeper_condition,
        {
            "tools": "tools",
            "critic": "critic"
        }
    )

    # Routing from critic node: agent (self-correct), human_gatekeeper, or END
    graph_builder.add_conditional_edges(
        "critic",
        critic_condition,
        {
            "agent": "agent",
            "human_gatekeeper": "human_gatekeeper",
            END: END
        }
    )

    # After human gatekeeper, go to END
    graph_builder.add_edge("human_gatekeeper", END)

    # After tools execute, always loop back to the agent
    graph_builder.add_edge("tools", "agent")

    # Compile with persistent SQLite checkpointer
    # Conversation state survives process restarts
    conn = sqlite3.connect(CHECKPOINT_DB_PATH, check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    return graph_builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_gatekeeper"]
    )


# ──────────────────────────────────────────────
#  Convenience Runner
# ──────────────────────────────────────────────
def run_agent(user_input: str, history: list | None = None) -> str:
    """Run the compliance agent with a user query.
    
    Maintains memory context inside a default thread config.
    """
    result = run_agent_with_events(user_input, history)
    prefix = "[NEEDS_REVIEW] " if result["requires_human_review"] else ""
    return prefix + result["response"]


# ──────────────────────────────────────────────
#  HITL Detection
# ──────────────────────────────────────────────
def detect_hitl_flags(response_text: str) -> list[dict]:
    """Scan agent response for HITL uncertainty markers.

    ⚠️ PROVIDER-TUNING FLAG (Ollama → Gemini): the [HITL_FLAG] marker and the
    HITL_UNCERTAINTY_PHRASES list in config.py were tuned to llama's phrasing.
    Gemini may express uncertainty in wording that is not on that list, or may
    not emit the marker at all despite the SYSTEM_PROMPT instruction — which
    would silently weaken HITL signal 1. Not rewritten here — test with Gemini
    and tune SYSTEM_PROMPT / HITL_UNCERTAINTY_PHRASES if flags stop firing.
    Signals 2 (critic FAILED after retries) and 3 (weak retrieval) do not
    depend on model phrasing and keep working regardless.

    Parameters
    ----------
    response_text : str
        The agent's response text to scan.

    Returns
    -------
    list[dict]
        List of dicts with 'phrase' (matched keyword) and 'context'
        (the sentence/line containing the match).
    """
    if not response_text:
        return []

    flags = []
    response_lower = response_text.lower()
    lines = response_text.split("\n")

    for phrase in HITL_UNCERTAINTY_PHRASES:
        if phrase.lower() in response_lower:
            # Find the line(s) containing this phrase
            for line in lines:
                if phrase.lower() in line.lower() and line.strip():
                    flags.append({
                        "phrase": phrase,
                        "context": line.strip(),
                    })

    # Deduplicate by context
    seen = set()
    unique_flags = []
    for f in flags:
        if f["context"] not in seen:
            seen.add(f["context"])
            unique_flags.append(f)

    return unique_flags


_ROLE_PREFIX_RE = re.compile(r"^\s*(?:assistant|system|user)\s*[:\n]", re.IGNORECASE)


def strip_role_prefix(text: str) -> str:
    """Drop a leading chat-role token the model echoed into its own output.

    llama3.2:3b sometimes prefixes its reply with a bare ``assistant`` line,
    which otherwise appears as the first line of the rendered audit report and
    is carried into the Markdown/PDF downloads.
    """
    if not text:
        return text
    cleaned = _ROLE_PREFIX_RE.sub("", text, count=1)
    return cleaned.lstrip("\n") if cleaned != text else text


def clean_hitl_markers(text: str) -> str:
    """Remove [HITL_FLAG] markers from display text.

    Parameters
    ----------
    text : str
        Text potentially containing [HITL_FLAG] markers.

    Returns
    -------
    str
        Cleaned text with markers removed.
    """
    return text.replace(HITL_FLAG, "").replace("  ", " ").strip()


# ──────────────────────────────────────────────
#  Streaming Runner (for Streamlit)
# ──────────────────────────────────────────────
def run_agent_with_events(
    user_input: str,
    history: list | None = None,
    thread_id: str = "default_thread",
    on_event=None,
) -> dict:
    """Run the agent and collect all events for the Streamlit UI, supporting HITL interrupts.

    Parameters
    ----------
    on_event : callable, optional
        Called as ``on_event(node_name, node_output)`` as each graph node
        finishes, so a UI can report real progress while the run is still in
        flight. Exceptions raised by the callback are swallowed — a display
        problem must never abort a compliance run.
    user_input : str
        The user's compliance question or audit request.
    history : list, optional
        Previous message history.
    thread_id : str
        Thread ID for MemorySaver checkpointer.

    Returns
    -------
    dict
        Contains 'response', 'tool_calls', 'hitl_flags', 'confidence_score', and 'requires_human_review'.
    """
    agent = create_compliance_agent()

    # Every new input gets an independent run; never resume a pending review.
    audit_id = "legacy_" + uuid4().hex
    config = {"configurable": {"thread_id": audit_id}, "recursion_limit": RECURSION_LIMIT}

    tool_log = []
    final_response = ""
    workflow_error = None

    try:
        messages = [SystemMessage(content=SYSTEM_PROMPT)]
        if history:
            messages.extend(history)
        messages.append(HumanMessage(content=user_input))
        stream = agent.stream({"messages": messages, "audit_id": audit_id, "human_approved": False,
            "requires_human_review": False, "iterations": 0, "critic_revisions": 0,
            "critic_status": "NEEDS_REVIEW", "critic_feedback": ""}, config=config)

        for event in stream:
            for node_name, node_output in event.items():
                if on_event is not None:
                    try:
                        on_event(node_name, node_output)
                    except Exception as cb_err:  # a UI hiccup must not abort the audit
                        logger.warning("on_event callback failed: %s", cb_err)
                if node_name == "agent":
                    for msg in node_output.get("messages", []):
                        if hasattr(msg, "tool_calls") and msg.tool_calls:
                            for tc in msg.tool_calls:
                                tool_log.append({
                                    "name": tc["name"],
                                    "args": tc.get("args", {}),
                                })
                        elif hasattr(msg, "content") and msg.content:
                            if not (hasattr(msg, "tool_calls") and msg.tool_calls):
                                final_response = strip_role_prefix(_message_text(msg))
                elif node_name == "tools":
                    for msg in node_output.get("messages", []):
                        content = str(msg.content) if hasattr(msg, "content") else ""
                        if tool_log:
                            tool_log[-1]["result"] = (
                                content[:500] + "..." if len(content) > 500 else content
                            )
    except LLMUnavailableError:
        # Never mask an unavailable LLM as a normal response — let callers
        # (FastAPI, Streamlit) surface it as an explicit error.
        raise
    except Exception as e:
        error_msg = str(e)
        workflow_error = error_msg
        if "refused" in error_msg.lower() or "connect" in error_msg.lower():
            final_response = (
                "❌ **Cannot connect to Ollama.**\n\n"
                "Make sure Ollama is running:\n"
                "```\nollama serve\n```\n"
                f"And you have the model pulled:\n"
                f"```\nollama pull {OLLAMA_MODEL}\n```"
            )
        else:
            final_response = f"❌ **Error:** {error_msg}"

    # Extract final state values
    final_state = agent.get_state(config)
    state_values = final_state.values
    confidence_score = state_values.get("confidence_score", 1.0)
    requires_review = final_state.next and "human_gatekeeper" in final_state.next

    if not final_response and "messages" in state_values and state_values["messages"]:
        last_msg = state_values["messages"][-1]
        if isinstance(last_msg, AIMessage) and not last_msg.tool_calls:
            final_response = strip_role_prefix(_message_text(last_msg))

    # Detect HITL flags
    hitl_flags = detect_hitl_flags(final_response)

    return {
        "response": final_response,
        "tool_calls": tool_log,
        "hitl_flags": hitl_flags,
        "confidence_score": confidence_score,
        "requires_human_review": bool(requires_review) or workflow_error is not None,
        "audit_id": audit_id, "thread_id": audit_id,
        "status": "ERROR" if workflow_error else ("NEEDS_REVIEW" if requires_review else "COMPLETE"),
        "error": workflow_error,
        "iterations": state_values.get("iterations", 0),
        "critic_status": state_values.get("critic_status", "NEEDS_REVIEW"),
        "critic_feedback": state_values.get("critic_feedback", "")
    }



def review_legacy_run(thread_id: str, audit_id: str, edited_text: str):
    """Explicit, run-scoped review of the separate legacy question workflow."""
    graph = create_compliance_agent()
    config = {"configurable": {"thread_id": thread_id}}
    state = graph.get_state(config)
    if "human_gatekeeper" not in state.next or state.values.get("audit_id") != audit_id:
        raise ValueError("Review is stale or does not belong to this run")
    graph.update_state(config, {"messages": [AIMessage(content=edited_text)],
        "human_approved": True, "requires_human_review": False}, as_node="human_gatekeeper")
