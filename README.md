# Ness

A minimal, from-scratch coding agent harness written in pure Python (standard library only) to learn agentic engineering—tool calling, agent loops, OS sandboxing, evals, and context engineering.

## Structure

```text
Ness/
├── cli.py                 # Interactive CLI entry point
├── ui.py                  # Terminal UI (banner, spinner, markdown, footer)
├── eval.py                # Benchmark runner, scorecards, --compare & --inspect
├── serve.sh               # Optional local MLX model server (Apple Silicon)
├── harness/
│   ├── gateway.py         # OpenAI-compatible HTTP client (.env or local)
│   ├── context.py         # Context Engine (system prompt, workspace, history)
│   ├── tools.py           # Single `bash` tool with [y/N] confirmation & limits
│   ├── sandbox.py         # macOS Seatbelt (sandbox-exec) isolation for evals
│   └── loop.py            # Multi-step agent loop (observe → think → act)
└── evals/
    ├── repo_tasks.py      # Multi-file Python coding tasks
    ├── humaneval_tasks.py # OpenAI HumanEval slice
    └── polyglot_tasks.py  # Aider Polyglot Benchmark (34 hard Python tasks)
```

## Quick Start

### 1. Configure a model
Copy `.env.example` to `.env` and add an OpenAI-compatible API key (OpenRouter, DeepSeek, Groq, Gemini, etc.):

```bash
cp .env.example .env
```

Or leave `.env` unset and run a local model on Apple Silicon via `./serve.sh`.

### 2. Run the interactive agent
```bash
python3 cli.py
```

### 3. Run coding benchmarks
```bash
# Run Aider Polyglot Python exercises (sandboxed via macOS sandbox-exec)
python3 eval.py --suite polyglot --limit 10 --name baseline

# Compare a new run against your baseline
python3 eval.py --suite polyglot --limit 10 --name v2 --compare baseline

# Inspect failed task traces
python3 eval.py --inspect baseline
```
