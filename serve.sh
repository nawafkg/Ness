#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/.venv/bin/mlx_lm.server" \
  --model "$DIR/.models/Qwen3-4B-Instruct-2507-4bit" \
  --host 127.0.0.1 \
  --port 8080
