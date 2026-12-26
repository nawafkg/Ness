"""Aider Polyglot Benchmark (Python track) adapted for the Ness agent harness.

Uses the official 34 hard Python exercises from:
  https://github.com/Aider-AI/polyglot-benchmark

Each task gives the agent only INSTRUCTIONS.md and the starter stub file(s).
The official Exercism *_test.py suite is kept hidden until grading time, and
.meta/ (which contains the reference example.py) is never exposed to the agent.
"""

import json
from pathlib import Path

POLYGLOT_DIR = (
    Path(__file__).parent
    / ".data"
    / "polyglot-benchmark"
    / "python"
    / "exercises"
    / "practice"
)


# Combine Exercism's docs (introduction + instructions + Python-specific notes).
def _read_instructions(ex_dir: Path) -> str:
    docs_dir = ex_dir / ".docs"
    parts = []
    for name in ("introduction.md", "instructions.md", "instructions.append.md"):
        doc = docs_dir / name
        if doc.exists():
            parts.append(doc.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts) + "\n"


# Load Aider Polyglot Python exercises as isolated workspace tasks with hidden official tests.
def load_polyglot_tasks(limit: int | None = None) -> list[dict]:
    if not POLYGLOT_DIR.exists():
        raise FileNotFoundError(
            f"Aider Polyglot dataset not found at {POLYGLOT_DIR}. "
            "Clone it with: git clone --depth 1 "
            "https://github.com/Aider-AI/polyglot-benchmark.git evals/.data/polyglot-benchmark"
        )

    exercises = sorted(p for p in POLYGLOT_DIR.iterdir() if p.is_dir())
    if limit is not None:
        exercises = exercises[:limit]

    tasks: list[dict] = []
    for ex_dir in exercises:
        cfg = json.loads((ex_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
        solution_files = cfg["files"]["solution"]
        test_files = cfg["files"]["test"]

        # Workspace visible to the agent: INSTRUCTIONS.md + starter solution stub(s) only.
        files: dict[str, str] = {"INSTRUCTIONS.md": _read_instructions(ex_dir)}
        for rel in solution_files:
            files[rel] = (ex_dir / rel).read_text(encoding="utf-8")

        # Hidden official test files written only after the agent finishes.
        grade_files: dict[str, str] = {}
        for rel in test_files:
            grade_files[rel] = (ex_dir / rel).read_text(encoding="utf-8")

        # Run the official unittest suite and fail if any test fails or 0 tests were found.
        grade_code = (
            "import sys, unittest\n"
            "suite = unittest.defaultTestLoader.discover('.', pattern='*_test.py')\n"
            "assert suite.countTestCases() > 0, 'No tests discovered'\n"
            "res = unittest.TextTestRunner(verbosity=0).run(suite)\n"
            "sys.exit(0 if res.wasSuccessful() else 1)\n"
        )

        sol_list = ", ".join(solution_files)
        tasks.append(
            {
                "id": f"polyglot/{ex_dir.name}",
                "suite": "polyglot",
                "prompt": (
                    f"Read INSTRUCTIONS.md and {sol_list}. Implement the full solution in "
                    f"{sol_list} satisfying every requirement and edge case in INSTRUCTIONS.md, "
                    "and write/run your own quick verification checks with bash."
                ),
                "files": files,
                "grade_files": grade_files,
                "grade_code": grade_code,
            }
        )
    return tasks
