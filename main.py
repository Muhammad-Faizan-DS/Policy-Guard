"""
CLI entry point for the Autonomous Compliance & Audit Agent.

Provides an interactive terminal interface to query the agent
about compliance frameworks, run audits, and generate reports.
"""

import sys

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from config import SYSTEM_PROMPT, SUPPORTED_FRAMEWORKS, OLLAMA_MODEL, LLM_PROVIDER
from llm_factory import active_model_name
from agent import create_compliance_agent, RECURSION_LIMIT, LLMUnavailableError


# ──────────────────────────────────────────────
#  Banner
# ──────────────────────────────────────────────
BANNER = r"""
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║     🛡️  AUTONOMOUS COMPLIANCE & AUDIT AGENT  🛡️                ║
║                                                                  ║
║     Powered by LangGraph + Ollama + DuckDuckGo                  ║
║     100% Local  •  100% Free  •  100% Private                   ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝
"""

HELP_TEXT = """
📋 Supported Frameworks: {frameworks}

💡 Example Queries:
  • "What are the key GDPR requirements for data breach notification?"
  • "Is our password policy of 8-char minimum compliant with PCI-DSS?"
  • "Generate a SOC 2 audit report for our access control system"
  • "Search for the latest HIPAA enforcement actions"
  • "Check if storing unencrypted PHI on laptops is HIPAA compliant"

⌨️  Commands:
  • Type your compliance query and press Enter
  • Type 'help' to see this message again
  • Type 'quit' or 'exit' to leave

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
""".format(frameworks=" | ".join(SUPPORTED_FRAMEWORKS))


# ──────────────────────────────────────────────
#  Streaming Runner
# ──────────────────────────────────────────────
def stream_agent_response(agent, messages: list) -> str:
    """Stream the agent's response, printing tool usage and final answer.

    Returns the final AI response text.
    """
    # thread_id is required by the SqliteSaver checkpointer used by the compiled graph.
    from uuid import uuid4
    audit_id = "cli_" + uuid4().hex
    config = {
        "configurable": {"thread_id": audit_id},
        "recursion_limit": RECURSION_LIMIT,
    }
    final_response = ""

    print("\n🤖 Agent: ", end="", flush=True)

    try:
        for event in agent.stream({"messages": messages, "audit_id": audit_id, "human_approved": False,
                                   "iterations": 0, "critic_revisions": 0}, config=config):
            # The event is a dict with node names as keys
            for node_name, node_output in event.items():
                if node_name == "agent":
                    # Agent node output
                    msgs = node_output.get("messages", [])
                    for msg in msgs:
                        if hasattr(msg, "tool_calls") and msg.tool_calls:
                            # Agent decided to use a tool
                            for tc in msg.tool_calls:
                                print(
                                    f"\n   🔧 Using tool: {tc['name']}",
                                    flush=True,
                                )
                                args_preview = str(tc.get("args", {}))
                                if len(args_preview) > 120:
                                    args_preview = args_preview[:120] + "..."
                                print(
                                    f"      Args: {args_preview}",
                                    flush=True,
                                )
                        elif hasattr(msg, "content") and msg.content:
                            # Final response
                            final_response = msg.content

                elif node_name == "tools":
                    # Tool execution output
                    msgs = node_output.get("messages", [])
                    for msg in msgs:
                        content_preview = str(msg.content) if hasattr(msg, "content") else ""
                        if len(content_preview) > 200:
                            content_preview = content_preview[:200] + "..."
                        print(
                            f"   ✅ Tool result: {content_preview}",
                            flush=True,
                        )

    except LLMUnavailableError as e:
        # A compliance tool must fail loudly, never guess quietly.
        # Plain ASCII prefix so the message survives non-UTF-8 consoles (e.g. Windows cp1252).
        print(f"\n\nERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        error_msg = str(e)
        if "refused" in error_msg.lower() or "connect" in error_msg.lower():
            print(
                f"\n\nERROR: Cannot connect to Ollama at localhost:11434.\n"
                f"   Make sure Ollama is running: ollama serve\n"
                f"   And you have the model pulled: ollama pull {OLLAMA_MODEL}",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"\n\nERROR: {error_msg}", file=sys.stderr)
        return ""

    # Print the final response
    if "human_gatekeeper" in agent.get_state(config).next:
        print(f"\n[NEEDS_REVIEW] Legacy question draft; run ID: {audit_id}")
    if final_response:
        print(f"\n\n{final_response}")
    else:
        print("\n(No response generated)")

    return final_response


# ──────────────────────────────────────────────
#  Main Loop
# ──────────────────────────────────────────────
def _force_utf8_stdout() -> None:
    """Make stdout/stderr UTF-8 so the emoji banner survives redirection.

    On Windows a piped/redirected stream defaults to cp1252, which cannot encode
    the banner's box-drawing and emoji glyphs and would crash at startup.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def main():
    """Interactive CLI loop for the compliance agent."""
    _force_utf8_stdout()
    print(BANNER)
    print(f"🤖 Provider: {LLM_PROVIDER}  |  Model: {active_model_name()}")
    print(HELP_TEXT)

    # Create the agent graph
    try:
        agent = create_compliance_agent()
        print("✅ Agent initialized successfully!\n")
    except Exception as e:
        print(f"❌ Failed to initialize agent: {e}")
        sys.exit(1)

    # Maintain conversation history
    conversation_history: list = [SystemMessage(content=SYSTEM_PROMPT)]

    while True:
        try:
            user_input = input("👤 You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\n👋 Goodbye! Stay compliant! 🛡️")
            break

        if not user_input:
            continue

        if user_input.lower() in ("quit", "exit", "q"):
            print("\n👋 Goodbye! Stay compliant! 🛡️")
            break

        if user_input.lower() == "help":
            print(HELP_TEXT)
            continue

        if user_input.lower() == "clear":
            conversation_history = [SystemMessage(content=SYSTEM_PROMPT)]
            print("🧹 Conversation history cleared.\n")
            continue

        # Add user message to history
        conversation_history.append(HumanMessage(content=user_input))

        # Run the agent
        response = stream_agent_response(agent, conversation_history)

        # Add AI response to history
        if response:
            conversation_history.append(AIMessage(content=response))

        print("\n" + "━" * 65 + "\n")


if __name__ == "__main__":
    main()
