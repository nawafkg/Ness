import os
from pathlib import Path
import platform
import sys

IGNORED_DIRS = {".git", ".venv", ".models", "__pycache__", "node_modules"}
MAX_WORKSPACE_FILES = 30

# Base instructions telling the model how to behave as an autonomous coding agent.
BASE_PROMPT = """<role>
You are Ness, an autonomous coding agent with a `bash` tool.
Your job is to inspect the workspace, edit files on disk, run tests, and verify your work—not just explain fixes in chat.
</role>

<workflow>
1. Inspect the relevant files and run existing tests first using `bash`.
2. Make changes directly to files on disk using `bash`.
3. Re-run tests via `bash` and confirm exit_code: 0. If a command fails, read stderr, fix the issue, and retry.
4. Only give your final text reply AFTER all file edits are saved and verified.
</workflow>

<rules>
- Never just print fixed code in chat—always write it to the file using `bash`.
- Never ask the user for file contents you can read yourself with `bash`.
- Never say "I will now fix it" without actually calling `bash` in that turn.
- To write a file cleanly without escaping issues, use a quoted heredoc:
  cat << 'EOF' > path/to/file.py
  ...code...
  EOF
- Always run Python with `python3` (e.g. `python3 -m unittest test_file.py`). Do NOT use `pytest`, `python`, or GNU `sed -i`.
- Use only the Python standard library unless a package is already installed.
</rules>"""


# Collect a short, clean list of files in the workspace so the agent doesn't guess paths.
def list_workspace_files(cwd: str, limit: int = MAX_WORKSPACE_FILES) -> list[str]:
    root = Path(cwd)
    if not root.exists():
        return []

    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            rel = Path(dirpath, name).relative_to(root).as_posix()
            found.append(rel)
            if len(found) >= limit:
                return found
    return found


# Build a concise runtime + workspace context block injected into the system prompt.
def build_environment_block(cwd: str) -> str:
    os_name = "macOS (BSD shell tools)" if platform.system() == "Darwin" else platform.system()
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    files = list_workspace_files(cwd)
    file_lines = "\n".join(f"- {f}" for f in files) if files else "- (empty)"

    return (
        "<environment>\n"
        f"OS: {os_name}\n"
        f"Python: python3 ({py_ver})\n"
        f"Working directory: {cwd}\n"
        "</environment>\n\n"
        "<workspace_files>\n"
        f"{file_lines}\n"
        "</workspace_files>"
    )


# Owns the conversation history and assembles the context sent to the model.
class ContextEngine:
    def __init__(self, cwd: str | None = None, base_prompt: str = BASE_PROMPT) -> None:
        self.cwd = cwd or os.getcwd()
        self.base_prompt = base_prompt
        self.messages: list[dict] = []
        self.reset()

    # Combine the static rules with live environment and workspace context.
    def _assemble_system_prompt(self) -> str:
        return f"{self.base_prompt}\n\n{build_environment_block(self.cwd)}"

    # Start fresh with a newly assembled system prompt.
    def reset(self) -> None:
        self.messages = [{"role": "system", "content": self._assemble_system_prompt()}]

    # Record a message from the user.
    def add_user(self, content: str) -> None:
        self.messages.append({"role": "user", "content": content})

    # Record the assistant's reply (text and/or tool_calls).
    def add_assistant(self, message: dict) -> None:
        self.messages.append(message)

    # Record the output of a tool call so the model can read it next.
    def add_tool_result(self, tool_call_id: str, content: str) -> None:
        self.messages.append(
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "content": content,
            }
        )

    # Mark the current position so a failed turn can be rolled back cleanly.
    def checkpoint(self) -> int:
        return len(self.messages)

    # Undo messages added after a checkpoint (e.g. if the server is offline).
    def rollback(self, index: int) -> None:
        del self.messages[index:]

    # Return the messages list to send to the model (next: token budget, pruning, compaction).
    def build(self) -> list[dict]:
        return self.messages
