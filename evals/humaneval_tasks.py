"""Public OpenAI HumanEval tasks adapted to run through the agent harness.

Downloads a slice of `openai/openai_humaneval` once from Hugging Face and caches
it locally in `evals/.data/humaneval.json` so subsequent runs work offline.
"""

import json
from pathlib import Path
import urllib.request

DATA_FILE = Path(__file__).parent / ".data" / "humaneval.json"
HF_API_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=openai/openai_humaneval&config=openai_humaneval&split=test&offset=0&length={count}"
)


# Download and cache HumanEval rows inside this workspace if not already present.
def _load_rows(count: int) -> list[dict]:
    if DATA_FILE.exists():
        rows = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if len(rows) >= count:
            return rows[:count]

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    url = HF_API_URL.format(count=max(count, 20))
    request = urllib.request.Request(url, headers={"User-Agent": "ness-eval"})
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))

    rows = [item["row"] for item in payload["rows"]]
    DATA_FILE.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return rows[:count]


# Convert HumanEval rows into agent workspace tasks graded by the official hidden tests.
def load_humaneval_tasks(count: int = 10) -> list[dict]:
    tasks = []
    for row in _load_rows(count):
        task_id = row["task_id"].lower()  # e.g. "humaneval/0"
        entry = row["entry_point"]
        grade_code = (
            "import solution\n"
            f"{row['test']}\n"
            f"check(solution.{entry})\n"
        )
        tasks.append(
            {
                "id": task_id,
                "suite": "humaneval",
                "prompt": (
                    f"Implement `{entry}` in solution.py according to its docstring. "
                    "Use bash to read solution.py, write your solution into solution.py, "
                    "and run a quick test to verify it works."
                ),
                "files": {"solution.py": row["prompt"]},
                "grade_code": grade_code,
            }
        )
    return tasks
