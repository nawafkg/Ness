"""macOS kernel sandbox (sandbox-exec) for isolating bash tool commands.

Blocks all file writes/deletes outside `writable_dir`, blocks all network access,
and blocks reading your entire home directory (iCloud Drive, Desktop, Documents,
Downloads, ~/.ssh, .env, etc.) and external /Volumes so runaway commands like
`find /` can never touch personal files or trigger macOS privacy popups.
"""

import os
from pathlib import Path
import sys

SANDBOX_BIN = "/usr/bin/sandbox-exec"


def _escape(path: str) -> str:
    return path.replace("\\", "\\\\").replace('"', '\\"')


# Build a macOS Seatbelt policy isolating both writes and personal-folder reads.
def build_policy(writable_dir: str) -> str:
    # Resolve symlinks (/var -> /private/var, /tmp -> /private/tmp) for macOS kernel matching.
    real_dir = _escape(os.path.realpath(writable_dir))
    real_home = _escape(os.path.realpath(os.path.expanduser("~")))
    rules = [
        "(version 1)",
        "(allow default)",
        # Block all writes/deletes everywhere except inside the task directory and /dev/null.
        "(deny file-write*)",
        f'(allow file-write* (subpath "{real_dir}"))',
        '(allow file-write* (literal "/dev/null"))',
        # Block all reads inside the user's home folder (iCloud, Desktop, Documents, ~/.ssh, etc.)
        # and mounted volumes, while allowing reads inside the task directory itself.
        f'(deny file-read* (subpath "{real_home}"))',
        '(deny file-read* (subpath "/Volumes"))',
        f'(allow file-read* (subpath "{real_dir}"))',
        # Block all outbound/inbound network access.
        "(deny network*)",
    ]
    return "\n".join(rules)


# Wrap a bash command with sandbox-exec on macOS and keep HOME/TMPDIR inside the sandbox.
def sandbox_args(command: str, writable_dir: str) -> tuple[list[str], dict[str, str]]:
    if sys.platform != "darwin" or not Path(SANDBOX_BIN).exists():
        raise RuntimeError("macOS sandbox-exec is not available on this system.")

    real_dir = os.path.realpath(writable_dir)
    policy = build_policy(real_dir)
    argv = [SANDBOX_BIN, "-p", policy, "/bin/bash", "-c", command]
    env = {
        **os.environ,
        "HOME": real_dir,
        "TMPDIR": real_dir,
        "PYTHONNOUSERSITE": "1",
    }
    return argv, env
