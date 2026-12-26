"""Terminal UI helpers for Ness.

Pure Python standard library (no external dependencies) so cli.py stays
short, readable, and focused on learning agentic engineering.
"""

from contextlib import contextmanager
import os
import re
import shutil
import socket
import sys
import textwrap
import threading
import time
from urllib.parse import urlparse

try:
    import readline  # noqa: F401 - enables arrow keys & line editing in input()
except ImportError:
    pass


# --- ANSI 256-color palette (works on macOS Terminal, iTerm2, VS Code, etc.) ---

USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
IS_TTY = sys.stdout.isatty()

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"

CYAN = "\033[38;5;81m"
BRIGHT_CYAN = "\033[38;5;51m"
VIOLET = "\033[38;5;141m"
LAVENDER = "\033[38;5;147m"
PINK = "\033[38;5;177m"
GREEN = "\033[38;5;84m"
AMBER = "\033[38;5;221m"
CORAL = "\033[38;5;203m"
GRAY = "\033[38;5;244m"
DARK_GRAY = "\033[38;5;239m"
WHITE = "\033[38;5;255m"

ANSI_RE = re.compile(r"\033\[[0-9;]*m")
SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

_state = {
    "url": "",
    "model": "Qwen3-4B-Instruct",
    "mode": "",
    "online": False,
    "turns": 0,
    "last_elapsed": 0.0,
}


def _c(code: str, text: str) -> str:
    return f"{code}{text}{RESET}" if USE_COLOR else text


def _visible_len(text: str) -> int:
    return len(ANSI_RE.sub("", text))


def _width() -> int:
    cols = shutil.get_terminal_size(fallback=(80, 24)).columns
    return max(52, min(cols - 2, 88))


def _check_server(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=0.3):
            return True
    except OSError:
        return False


def _gradient_title(text: str) -> str:
    if not USE_COLOR:
        return text
    colors = [BRIGHT_CYAN, CYAN, LAVENDER, VIOLET, PINK]
    out = []
    for i, ch in enumerate(text):
        color = colors[int(i * len(colors) / max(len(text), 1))]
        out.append(f"{BOLD}{color}{ch}")
    return "".join(out) + RESET


def _box(lines: list[str], border_color: str = DARK_GRAY, width: int | None = None) -> str:
    w = width or _width()
    inner = w - 4
    top = _c(border_color, "╭" + "─" * (w - 2) + "╮")
    bot = _c(border_color, "╰" + "─" * (w - 2) + "╯")
    body = []
    for line in lines:
        pad = max(0, inner - _visible_len(line))
        body.append(
            f"{_c(border_color, '│')} {line}{' ' * pad} {_c(border_color, '│')}"
        )
    return "\n".join([top, *body, bot])


def _rule(label: str = "", color: str = DARK_GRAY) -> str:
    w = _width()
    if not label:
        return _c(color, "─" * w)
    plain = _visible_len(label)
    rest = max(4, w - plain - 4)
    return f"{_c(color, '──')} {label} {_c(color, '─' * rest)}"


# --- Public UI API ---


def show_banner(url: str, mode: str = "no history", model: str = "") -> None:
    _state["url"] = url
    _state["mode"] = mode
    _state["model"] = model or "Qwen3-4B-Instruct"

    host = urlparse(url).netloc or url
    is_local = host.startswith(("127.0.0.1", "localhost"))
    online = _check_server(url) if is_local else True
    _state["online"] = online
    status = (
        _c(GREEN, "● online")
        if is_local and online
        else _c(GREEN, "● remote")
        if not is_local
        else _c(AMBER, "○ offline") + _c(GRAY, "  (run ./serve.sh)")
    )

    title = _gradient_title("✦ NESS") + _c(GRAY, "  ·  Agentic Harness Lab")
    info = (
        f"{_c(GRAY, 'model')} {_c(WHITE, _state['model'])}"
        f"  {_c(DARK_GRAY, '│')}  "
        f"{_c(GRAY, 'mode')} {_c(LAVENDER, mode)}"
    )
    server_line = (
        f"{_c(GRAY, 'server')} {_c(CYAN, host)}  {status}"
    )
    hint = _c(GRAY, "Type a message to chat  ·  /help for commands  ·  exit to quit")

    print()
    print(_box([title, "", info, server_line, "", hint], border_color=VIOLET))
    print()


def show_help() -> None:
    lines = [
        _c(BOLD + CYAN, "Commands"),
        f"  {_c(WHITE, '/clear')}        {_c(GRAY, 'Clear conversation history and screen')}",
        f"  {_c(WHITE, '/help')}         {_c(GRAY, 'Show this help card')}",
        f"  {_c(WHITE, 'exit / quit')}   {_c(GRAY, 'Leave the CLI (or press Ctrl+C / Ctrl+D)')}",
    ]
    print()
    print(_box(lines, border_color=DARK_GRAY))
    print()


def clear() -> None:
    """Clear the screen, reset turn counter, and redraw the banner."""
    _state["turns"] = 0
    if IS_TTY:
        print("\033[2J\033[H", end="")
    show_banner(_state["url"], _state["mode"], _state["model"])


def _footer_lines() -> tuple[str, str]:
    w = _width()
    dot = _c(GREEN, "●") if _state["online"] else _c(AMBER, "○")
    turns = _state["turns"]
    turn_label = f"{turns} {'turn' if turns == 1 else 'turns'}"
    short_model = _state["model"].split("/")[-1][:20]
    left = (
        f"  {dot} {_c(WHITE, short_model)}"
        f" {_c(DARK_GRAY, '·')} {_c(LAVENDER, _state['mode'] or 'chat')}"
        f" {_c(DARK_GRAY, '·')} {_c(GRAY, turn_label)}"
    )
    right = _c(GRAY, "/help · /clear · exit  ")
    gap = w - _visible_len(left) - _visible_len(right)
    status_line = left + (" " * gap) + right if gap >= 2 else left
    return _rule(color=DARK_GRAY), status_line


def ask_user() -> str | None:
    """Prompt the user for a message. Returns None when the user wants to quit."""
    while True:
        print(_rule(_c(BOLD + CYAN, "you")))
        if IS_TTY:
            divider, status = _footer_lines()
            sys.stdout.write(f"\n{divider}\n{status}\033[2A\r")
            sys.stdout.flush()
        try:
            prompt = input("❯ ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        finally:
            if IS_TTY:
                sys.stdout.write("\r\033[J")
                sys.stdout.flush()

        if not prompt:
            if IS_TTY:
                sys.stdout.write("\033[2A\r\033[J")
                sys.stdout.flush()
            continue
        if prompt.lower() in {"exit", "quit", "/exit", "/quit"}:
            return None
        if prompt.lower() == "/help":
            show_help()
            continue

        return prompt


@contextmanager
def thinking(label: str = "Thinking"):
    """Display an animated spinner while waiting for the model, tracking elapsed time."""
    start = time.perf_counter()
    stop = threading.Event()

    def _spin() -> None:
        i = 0
        while not stop.is_set():
            elapsed = time.perf_counter() - start
            frame = SPINNER_FRAMES[i % len(SPINNER_FRAMES)]
            msg = f"  {_c(VIOLET, frame)} {_c(GRAY, f'{label}...')} {_c(DARK_GRAY, f'{elapsed:.1f}s')}"
            sys.stdout.write(f"\r\033[2K{msg}")
            sys.stdout.flush()
            i += 1
            stop.wait(0.08)

    thread = None
    if IS_TTY:
        print()
        thread = threading.Thread(target=_spin, daemon=True)
        thread.start()

    try:
        yield
    finally:
        stop.set()
        if thread is not None:
            thread.join()
            sys.stdout.write("\r\033[2K")
            sys.stdout.flush()
        _state["last_elapsed"] = time.perf_counter() - start


def _style_inline(text: str) -> str:
    """Apply lightweight inline Markdown styling (`code`, **bold**, *italic*)."""
    if not USE_COLOR:
        return text

    # Split on inline code first so we don't style inside backticks.
    parts = re.split(r"(`[^`]+`)", text)
    styled = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) >= 2:
            styled.append(f"{AMBER}{part[1:-1]}{RESET}")
        else:
            part = re.sub(r"\*\*(.+?)\*\*", rf"{BOLD}{WHITE}\1{RESET}", part)
            part = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", rf"{ITALIC}\1{RESET}", part)
            styled.append(part)
    return "".join(styled)


def _render_code_block(code_lines: list[str], lang: str, max_width: int) -> list[str]:
    box_w = max_width - 2
    tag = f" {lang} " if lang else ""
    top_fill = max(2, box_w - 3 - len(tag))
    header = _c(DARK_GRAY, "╭─") + _c(CYAN, tag) + _c(DARK_GRAY, "─" * top_fill + "╮")
    footer = _c(DARK_GRAY, "╰" + "─" * (box_w - 2) + "╯")

    out = [header]
    inner_w = box_w - 4
    for raw in code_lines:
        # Wrap very long code lines so they stay neatly inside the box.
        chunks = [raw[i : i + inner_w] for i in range(0, len(raw), inner_w)] or [""]
        for chunk in chunks:
            pad = max(0, inner_w - len(chunk))
            out.append(
                f"{_c(DARK_GRAY, '│')} {_c(AMBER, chunk)}{' ' * pad} {_c(DARK_GRAY, '│')}"
            )
    out.append(footer)
    return out


def _format_markdown(text: str, max_width: int) -> list[str]:
    out: list[str] = []
    in_code = False
    code_lang = ""
    code_lines: list[str] = []

    for line in text.splitlines():
        stripped = line.strip()

        if stripped.startswith("```"):
            if not in_code:
                in_code = True
                code_lang = stripped[3:].strip()
                code_lines = []
            else:
                out.extend(_render_code_block(code_lines, code_lang, max_width))
                in_code = False
                code_lang = ""
                code_lines = []
            continue

        if in_code:
            code_lines.append(line)
            continue

        if not stripped:
            out.append("")
            continue

        # Headings
        heading = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if heading:
            out.append(_c(BOLD + BRIGHT_CYAN, heading.group(2)))
            continue

        # Bullet list items
        bullet = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if bullet:
            indent = " " * len(bullet.group(1))
            wrapped = textwrap.wrap(
                bullet.group(2),
                width=max(20, max_width - len(indent) - 4),
            ) or [""]
            for idx, chunk in enumerate(wrapped):
                prefix = f"{indent}{_c(VIOLET, '•')} " if idx == 0 else f"{indent}  "
                out.append(prefix + _style_inline(chunk))
            continue

        # Numbered list items
        numbered = re.match(r"^(\s*)(\d+\.)\s+(.*)$", line)
        if numbered:
            indent, num, body = numbered.groups()
            wrapped = textwrap.wrap(
                body,
                width=max(20, max_width - len(indent) - len(num) - 3),
            ) or [""]
            for idx, chunk in enumerate(wrapped):
                prefix = (
                    f"{indent}{_c(VIOLET, num)} "
                    if idx == 0
                    else f"{indent}{' ' * (len(num) + 1)}"
                )
                out.append(prefix + _style_inline(chunk))
            continue

        # Regular paragraph line
        for chunk in textwrap.wrap(stripped, width=max_width - 2) or [""]:
            out.append(_style_inline(chunk))

    if in_code and code_lines:
        out.extend(_render_code_block(code_lines, code_lang, max_width))

    return out


def confirm_tool(name: str, command: str) -> bool:
    """Display a requested tool call and ask the user to allow [y/N]."""
    w = _width()
    inner = w - 4
    tag = f" tool: {name} "
    top_fill = max(2, w - 3 - len(tag))
    top = _c(AMBER, "╭─") + _c(BOLD + AMBER, tag) + _c(AMBER, "─" * top_fill + "╮")
    bot = _c(AMBER, "╰" + "─" * (w - 2) + "╯")

    cmd_lines = []
    raw_lines = command.splitlines() or [""]
    for idx, raw in enumerate(raw_lines):
        prefix = "$ " if idx == 0 else "  "
        chunk_w = max(16, inner - len(prefix))
        chunks = [raw[i : i + chunk_w] for i in range(0, len(raw), chunk_w)] or [""]
        for c_idx, chunk in enumerate(chunks):
            lead = prefix if c_idx == 0 else "  "
            pad = max(0, inner - len(lead) - len(chunk))
            cmd_lines.append(
                f"{_c(AMBER, '│')} {_c(GRAY, lead)}{_c(WHITE, chunk)}{' ' * pad} {_c(AMBER, '│')}"
            )

    print("\n".join([top, *cmd_lines, bot]))
    try:
        answer = input("  Allow this command? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer in {"y", "yes"}


def show_tool_result(output: str, denied: bool = False) -> None:
    """Show a compact preview of a tool's output."""
    w = _width()
    max_lines = 10
    color = AMBER if denied else DARK_GRAY
    label = _c(AMBER, "✗ denied") if denied else _c(GREEN, "✓ output")

    raw_lines = output.strip().splitlines() or ["(no output)"]
    shown = raw_lines[:max_lines]
    extra = len(raw_lines) - len(shown)

    print(_rule(label, color=color))
    bar = _c(color, "│")
    for line in shown:
        if len(line) > w - 4:
            line = line[: w - 7] + "..."
        print(f"{bar} {_c(GRAY, line)}")
    if extra > 0:
        print(f"{bar} {_c(DARK_GRAY, f'... (+{extra} more lines)')}")
    print()


def show_note(text: str) -> None:
    """Show brief intermediate text the model wrote before invoking a tool."""
    w = _width()
    bar = _c(DARK_GRAY, "│")
    for line in textwrap.wrap(text.strip(), width=max(20, w - 4)):
        print(f"{bar} {_c(GRAY, line)}")
    print()


def show_reply(text: str) -> None:
    """Render the model's response with Markdown styling, accent bar, and timing."""
    _state["online"] = True
    _state["turns"] += 1
    w = _width()
    elapsed = _state["last_elapsed"]
    words = len(text.split())
    meta = f"{elapsed:.1f}s · {words} {'word' if words == 1 else 'words'}"

    header = f"{_c(BOLD + VIOLET, '✦ ness')}  {_c(GRAY, meta)}"
    print(_rule(header, color=DARK_GRAY))

    bar = _c(VIOLET, "│")
    for line in _format_markdown(text.strip(), max_width=w - 2):
        print(f"{bar} {line}" if line else bar)
    print()


def show_error(message: str, hint: str = "") -> None:
    _state["online"] = False
    lines = [_c(BOLD + CORAL, f"✗ {message}")]
    if hint:
        lines.append(_c(GRAY, f"  {hint}"))
    print()
    print(_box(lines, border_color=CORAL))
    print()


def show_goodbye() -> None:
    print(_c(GRAY, "\n  ✦ See you next time.\n"))
