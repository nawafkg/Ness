from contextlib import nullcontext

import ui
from harness.context import ContextEngine
from harness.gateway import ask
from harness.tools import TOOLS, execute_tool

MAX_STEPS = 8
MAX_EMPTY_RETRIES = 2


# Strip provider-specific null fields so every model accepts the saved history cleanly.
def _clean_assistant(reply: dict) -> dict:
    msg: dict = {
        "role": "assistant",
        "content": reply.get("content") or "",
    }
    if reply.get("tool_calls"):
        msg["tool_calls"] = reply["tool_calls"]
    return msg


# Run the agent loop: call the model, execute any tool calls, repeat until done.
def run_agent(
    context: ContextEngine,
    *,
    cwd: str | None = None,
    auto_approve: bool = False,
    sandbox: bool = False,
    quiet: bool = False,
    max_steps: int = MAX_STEPS,
) -> dict:
    steps = 0
    tool_calls = 0
    empty_retries = 0
    peak_prompt_tokens = 0
    total_tokens = 0

    def _call_model(label: str, tools: list[dict] | None) -> dict:
        nonlocal steps, peak_prompt_tokens, total_tokens
        spinner = nullcontext() if quiet else ui.thinking(label)
        with spinner:
            raw_reply, usage = ask(context.build(), tools=tools)
        steps += 1
        peak_prompt_tokens = max(peak_prompt_tokens, usage.get("prompt_tokens", 0))
        total_tokens += usage.get("total_tokens", 0)
        return _clean_assistant(raw_reply)

    for step in range(max_steps):
        label = f"Thinking (step {step + 1})" if step else "Thinking"
        reply = _call_model(label, tools=TOOLS)

        # Recover when a provider drops a tool call and returns a completely empty reply.
        if not reply.get("tool_calls") and not reply["content"].strip():
            if empty_retries < MAX_EMPTY_RETRIES:
                empty_retries += 1
                context.add_assistant({"role": "assistant", "content": "(empty response)"})
                context.add_user(
                    "Your last response was empty. Use the bash tool to continue and verify the task."
                )
                continue
            context.add_assistant(reply)
            answer = ""
            break

        context.add_assistant(reply)

        # No tool calls means the model is finished and ready to answer.
        if not reply.get("tool_calls"):
            answer = reply["content"]
            break

        # Show any brief note the model wrote before calling a tool.
        if not quiet and reply["content"]:
            ui.show_note(reply["content"])

        # Run each requested tool and feed its result back into context.
        for call in reply["tool_calls"]:
            tool_calls += 1
            output = execute_tool(
                call,
                cwd=cwd,
                auto_approve=auto_approve,
                sandbox=sandbox,
                quiet=quiet,
            )
            context.add_tool_result(call["id"], output)
    else:
        # Step limit reached: ask the model once without tools to wrap up.
        reply = _call_model("Wrapping up", tools=None)
        context.add_assistant(reply)
        answer = reply["content"]

    return {
        "answer": answer,
        "steps": steps,
        "tool_calls": tool_calls,
        "peak_prompt_tokens": peak_prompt_tokens,
        "total_tokens": total_tokens,
    }
