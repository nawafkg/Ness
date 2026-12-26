import json
import subprocess

import ui
from harness.sandbox import sandbox_args

MAX_OUTPUT_CHARS = 4000

# Define the single tool the model is allowed to call (OpenAI JSON Schema format).
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a bash command on the user's machine and return its output.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The bash command to execute.",
                    }
                },
                "required": ["command"],
            },
        },
    }
]


# Execute a bash command safely with a timeout, optional sandbox, and capped output.
def run_bash(command: str, cwd: str | None = None, sandbox: bool = False) -> str:
    try:
        if sandbox:
            if not cwd:
                return "Error: sandbox mode requires a target directory (cwd)."
            argv, env = sandbox_args(command, cwd)
            result = subprocess.run(
                argv,
                cwd=cwd,
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
        else:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=15,
            )
        output = result.stdout + result.stderr
        if len(output) > MAX_OUTPUT_CHARS:
            output = output[:MAX_OUTPUT_CHARS] + "\n... (output truncated)"
        return f"exit_code: {result.returncode}\n{output or '(no output)'}"
    except subprocess.TimeoutExpired:
        return "Error: command timed out after 15 seconds."


# Ask the user for y/n permission (unless auto_approve is set for isolated evals), then run the tool.
def execute_tool(
    call: dict,
    *,
    cwd: str | None = None,
    auto_approve: bool = False,
    sandbox: bool = False,
    quiet: bool = False,
) -> str:
    name = call["function"]["name"]
    if name != "bash":
        return f"Error: unknown tool '{name}'."

    try:
        args = json.loads(call["function"]["arguments"])
    except json.JSONDecodeError:
        return "Error: invalid JSON arguments."

    command = args.get("command", "")
    if not auto_approve and not ui.confirm_tool(name, command):
        if not quiet:
            ui.show_tool_result("Denied by user.", denied=True)
        return "User denied running this command."

    output = run_bash(command, cwd=cwd, sandbox=sandbox)
    if not quiet:
        ui.show_tool_result(output)
    return output
