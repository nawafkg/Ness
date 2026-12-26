"""Mini multi-file coding tasks designed to test the harness & context engine.

Each task runs inside an isolated temp directory where the agent uses its bash
tool to inspect files, edit code, and run tests. A hidden grade_code script
verifies the final files independently.
"""


def _build_noisy_log() -> str:
    lines = []
    for i in range(1, 145):
        if i == 84:
            lines.append(
                "2026-12-01 09:14:22 ERROR pipeline: crash on record_id=4082 "
                "region=west amount='N/A' -> ValueError: could not convert string to float: 'N/A'"
            )
        elif i == 113:
            lines.append(
                "2026-12-01 09:15:09 ERROR pipeline: crash on region=north "
                "(all records had invalid/missing amounts) -> ZeroDivisionError: division by zero"
            )
        else:
            lines.append(
                f"2026-12-01 09:{10 + i // 60:02d}:{i % 60:02d} INFO pipeline: "
                f"processed batch={i:03d} records=25 status=ok latency_ms={12 + (i % 9)}"
            )
    return "\n".join(lines) + "\n"


def load_repo_tasks() -> list[dict]:
    return [
        # 1. Multi-file bug fix (pricing.py + cart.py)
        {
            "id": "repo/bugfix_discount",
            "suite": "repo",
            "prompt": (
                "The unit tests in test_cart.py are failing. Use bash to run the tests, "
                "inspect pricing.py and cart.py, fix the bug in the application code "
                "(do not modify test_cart.py), and re-run the tests to confirm they pass."
            ),
            "files": {
                "pricing.py": (
                    "def apply_discount(amount: float, percent: float) -> float:\n"
                    "    return round(amount * (1 - percent / 100.0), 2)\n\n"
                    "def apply_tax(amount: float, percent: float) -> float:\n"
                    "    return round(amount * (1 + percent / 100.0), 2)\n"
                ),
                "cart.py": (
                    "from pricing import apply_discount, apply_tax\n\n"
                    "def checkout_total(items: list[float], discount_percent: float = 0, tax_percent: float = 0) -> float:\n"
                    "    subtotal = 0.0\n"
                    "    for price in items:\n"
                    "        subtotal += apply_discount(price, discount_percent)\n"
                    "    discounted = apply_discount(subtotal, discount_percent)\n"
                    "    return apply_tax(discounted, tax_percent)\n"
                ),
                "test_cart.py": (
                    "import unittest\n"
                    "from cart import checkout_total\n\n"
                    "class TestCart(unittest.TestCase):\n"
                    "    def test_discount_and_tax(self):\n"
                    "        self.assertEqual(checkout_total([50.0, 50.0], discount_percent=10, tax_percent=10), 99.0)\n\n"
                    "    def test_no_discount(self):\n"
                    "        self.assertEqual(checkout_total([20.0, 30.0], discount_percent=0, tax_percent=10), 55.0)\n\n"
                    "if __name__ == '__main__':\n"
                    "    unittest.main()\n"
                ),
            },
            "grade_code": (
                "from cart import checkout_total\n"
                "assert checkout_total([50.0, 50.0], discount_percent=10, tax_percent=10) == 99.0\n"
                "assert checkout_total([20.0, 30.0], discount_percent=0, tax_percent=10) == 55.0\n"
                "assert checkout_total([100.0], discount_percent=25, tax_percent=0) == 75.0\n"
                "assert checkout_total([], discount_percent=10, tax_percent=10) == 0.0\n"
            ),
        },
        # 2. Add feature matching README spec
        {
            "id": "repo/add_feature_parser",
            "suite": "repo",
            "prompt": (
                "Read README.md and config_parser.py. Update parse_config in config_parser.py "
                "to implement all requirements in README.md, and verify with test_parser.py."
            ),
            "files": {
                "README.md": (
                    "# Config Parser\n\n"
                    "Implement `parse_config(text: str) -> dict[str, str]` with these rules:\n"
                    "1. Each non-empty line has the form `key = value` (strip spaces around key and value).\n"
                    "2. Ignore blank lines and full-line comments starting with `#`.\n"
                    "3. Strip inline `#` comments outside double quotes (e.g. `port = 8080 # default` -> `'8080'`).\n"
                    "4. If a value is wrapped in double quotes (e.g. `title = \"A = B #1\"`), remove the outer quotes\n"
                    "   and preserve everything inside (including `#` and `=`).\n"
                ),
                "config_parser.py": (
                    "def parse_config(text: str) -> dict[str, str]:\n"
                    "    result = {}\n"
                    "    for line in text.splitlines():\n"
                    "        if '=' in line:\n"
                    "            k, v = line.split('=', 1)\n"
                    "            result[k.strip()] = v.strip()\n"
                    "    return result\n"
                ),
                "test_parser.py": (
                    "import unittest\n"
                    "from config_parser import parse_config\n\n"
                    "class TestParser(unittest.TestCase):\n"
                    "    def test_basic_and_comments(self):\n"
                    "        cfg = parse_config('# comment\\nhost = localhost\\nport = 8080 # web\\n')\n"
                    "        self.assertEqual(cfg, {'host': 'localhost', 'port': '8080'})\n\n"
                    "if __name__ == '__main__':\n"
                    "    unittest.main()\n"
                ),
            },
            "grade_code": (
                "from config_parser import parse_config\n"
                "sample = '''\n"
                "# top comment\n"
                "\n"
                "host = 127.0.0.1\n"
                "port = 8080 # default port\n"
                "title = \"A = B #1\" # trailing comment\n"
                "empty_val = \"\"\n"
                "'''\n"
                "got = parse_config(sample)\n"
                "assert got == {\n"
                "    'host': '127.0.0.1',\n"
                "    'port': '8080',\n"
                "    'title': 'A = B #1',\n"
                "    'empty_val': '',\n"
                "}, f'Unexpected: {got}'\n"
            ),
        },
        # 3. Cross-file refactor across 4 files
        {
            "id": "repo/refactor_rename",
            "suite": "repo",
            "prompt": (
                "Rename the attribute `full_name` on `UserRecord` to `display_name` everywhere "
                "across all Python files in this repository (including tests), and run the tests to verify."
            ),
            "files": {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass\n"
                    "class UserRecord:\n"
                    "    id: int\n"
                    "    full_name: str\n"
                    "    email: str\n"
                ),
                "storage.py": (
                    "from models import UserRecord\n\n"
                    "def format_user(user: UserRecord) -> str:\n"
                    "    return f'{user.full_name} <{user.email}>'\n\n"
                    "def find_by_name(users: list[UserRecord], name: str) -> UserRecord | None:\n"
                    "    for user in users:\n"
                    "        if user.full_name == name:\n"
                    "            return user\n"
                    "    return None\n"
                ),
                "app.py": (
                    "from models import UserRecord\n"
                    "from storage import format_user\n\n"
                    "def make_sample_users() -> list[UserRecord]:\n"
                    "    return [\n"
                    "        UserRecord(id=1, full_name='Ada Lovelace', email='ada@example.com'),\n"
                    "        UserRecord(id=2, full_name='Alan Turing', email='alan@example.com'),\n"
                    "    ]\n\n"
                    "def greet_all(users: list[UserRecord]) -> list[str]:\n"
                    "    return [f'Hello, {format_user(u)}' for u in users]\n"
                ),
                "test_app.py": (
                    "import unittest\n"
                    "from app import greet_all, make_sample_users\n"
                    "from storage import find_by_name\n\n"
                    "class TestApp(unittest.TestCase):\n"
                    "    def test_users(self):\n"
                    "        users = make_sample_users()\n"
                    "        ada = find_by_name(users, 'Ada Lovelace')\n"
                    "        self.assertIsNotNone(ada)\n"
                    "        self.assertEqual(ada.full_name, 'Ada Lovelace')\n"
                    "        self.assertEqual(greet_all(users)[0], 'Hello, Ada Lovelace <ada@example.com>')\n\n"
                    "if __name__ == '__main__':\n"
                    "    unittest.main()\n"
                ),
            },
            "grade_code": (
                "import subprocess, sys\n"
                "from models import UserRecord\n"
                "from storage import format_user, find_by_name\n"
                "from app import make_sample_users, greet_all\n"
                "u = UserRecord(id=9, display_name='Grace Hopper', email='g@example.com')\n"
                "assert u.display_name == 'Grace Hopper'\n"
                "assert not hasattr(u, 'full_name')\n"
                "assert format_user(u) == 'Grace Hopper <g@example.com>'\n"
                "users = make_sample_users()\n"
                "assert find_by_name(users, 'Alan Turing').display_name == 'Alan Turing'\n"
                "assert greet_all(users)[1] == 'Hello, Alan Turing <alan@example.com>'\n"
                "res = subprocess.run([sys.executable, '-m', 'unittest', 'test_app.py'])\n"
                "assert res.returncode == 0\n"
            ),
        },
        # 4. Noisy log debugging (Context Engine stress test!)
        {
            "id": "repo/noisy_log_debug",
            "suite": "repo",
            "prompt": (
                "Production crashed while running pipeline.py. Search data/run.log to find the "
                "exact errors, then fix process_records in pipeline.py so invalid/missing amounts "
                "are skipped and regions with zero valid amounts get an average of 0.0. Verify with tests."
            ),
            "files": {
                "pipeline.py": (
                    "def process_records(records: list[dict]) -> dict[str, float]:\n"
                    "    buckets: dict[str, list[float]] = {}\n"
                    "    for rec in records:\n"
                    "        region = rec['region']\n"
                    "        buckets.setdefault(region, [])\n"
                    "        buckets[region].append(float(rec['amount']))\n"
                    "    return {region: round(sum(vals) / len(vals), 2) for region, vals in buckets.items()}\n"
                ),
                "data/run.log": _build_noisy_log(),
                "test_pipeline.py": (
                    "import unittest\n"
                    "from pipeline import process_records\n\n"
                    "class TestPipeline(unittest.TestCase):\n"
                    "    def test_valid(self):\n"
                    "        rows = [{'region': 'east', 'amount': '10'}, {'region': 'east', 'amount': '20'}]\n"
                    "        self.assertEqual(process_records(rows), {'east': 15.0})\n\n"
                    "if __name__ == '__main__':\n"
                    "    unittest.main()\n"
                ),
            },
            "grade_code": (
                "from pipeline import process_records\n"
                "rows = [\n"
                "    {'region': 'west', 'amount': '10.0'},\n"
                "    {'region': 'west', 'amount': 'N/A'},\n"
                "    {'region': 'west', 'amount': '20.0'},\n"
                "    {'region': 'north', 'amount': None},\n"
                "    {'region': 'north', 'amount': ''},\n"
                "    {'region': 'south', 'amount': 'bad'},\n"
                "    {'region': 'south', 'amount': 6},\n"
                "]\n"
                "got = process_records(rows)\n"
                "assert got == {'west': 15.0, 'north': 0.0, 'south': 6.0}, f'Unexpected: {got}'\n"
            ),
        },
        # 5. Multi-step fix with bugs in two separate files
        {
            "id": "repo/multi_step_fix",
            "suite": "repo",
            "prompt": (
                "Run test_stats.py and fix all bugs across stats.py and formatter.py "
                "(do not modify test_stats.py) until all tests pass."
            ),
            "files": {
                "stats.py": (
                    "def median(values: list[float]) -> float:\n"
                    "    mid = len(values) // 2\n"
                    "    return float(values[mid])\n"
                ),
                "formatter.py": (
                    "from stats import median\n\n"
                    "def format_summary(name: str, values: list[float]) -> str:\n"
                    "    return f'{name}: min={max(values)}, median={median(values):.1f}, max={max(values)}'\n"
                ),
                "test_stats.py": (
                    "import unittest\n"
                    "from formatter import format_summary\n"
                    "from stats import median\n\n"
                    "class TestStats(unittest.TestCase):\n"
                    "    def test_even_unsorted_median(self):\n"
                    "        self.assertEqual(median([10, 2, 8, 4]), 6.0)\n\n"
                    "    def test_odd_unsorted_median(self):\n"
                    "        self.assertEqual(median([9, 1, 5]), 5.0)\n\n"
                    "    def test_summary(self):\n"
                    "        self.assertEqual(format_summary('cpu', [10, 2, 8, 4]), 'cpu: min=2, median=6.00, max=10')\n\n"
                    "if __name__ == '__main__':\n"
                    "    unittest.main()\n"
                ),
            },
            "grade_code": (
                "from stats import median\n"
                "from formatter import format_summary\n"
                "assert median([10, 2, 8, 4]) == 6.0\n"
                "assert median([9, 1, 5]) == 5.0\n"
                "assert median([7, 3]) == 5.0\n"
                "assert format_summary('cpu', [10, 2, 8, 4]) == 'cpu: min=2, median=6.00, max=10'\n"
                "assert format_summary('mem', [1, 2, 3]) == 'mem: min=1, median=2.00, max=3'\n"
            ),
        },
        # 6. Implement from SPEC.md + sample CSV
        {
            "id": "repo/csv_aggregator",
            "suite": "repo",
            "prompt": (
                "Read SPEC.md and sales.csv, then implement summarize(csv_path) in report.py "
                "and verify it works on sales.csv using bash."
            ),
            "files": {
                "SPEC.md": (
                    "# Sales Report Spec\n\n"
                    "Implement `summarize(csv_path: str) -> list[tuple[str, float]]` in `report.py`:\n"
                    "- Read the CSV file with headers `category,amount`.\n"
                    "- Strip whitespace from category and amount.\n"
                    "- Skip rows where category is empty or amount is not a valid number > 0.\n"
                    "- Sum amounts per category, rounding each total to 2 decimal places.\n"
                    "- Return a list of `(category, total)` tuples sorted alphabetically by category.\n"
                ),
                "sales.csv": (
                    "category,amount\n"
                    "books,12.50\n"
                    "games,40.00\n"
                    "books,7.50\n"
                    ",99.00\n"
                    "games,-5.00\n"
                    "music,invalid\n"
                    "music,15.25\n"
                ),
                "report.py": (
                    "def summarize(csv_path: str) -> list[tuple[str, float]]:\n"
                    "    raise NotImplementedError\n"
                ),
            },
            "grade_code": (
                "import pathlib\n"
                "from report import summarize\n"
                "assert summarize('sales.csv') == [('books', 20.0), ('games', 40.0), ('music', 15.25)]\n"
                "p = pathlib.Path('extra.csv')\n"
                "p.write_text('category,amount\\n zebra , 1.115 \\n apple , 2 \\n apple , 0 \\n zebra , 1.115 \\n')\n"
                "assert summarize('extra.csv') == [('apple', 2.0), ('zebra', 2.23)]\n"
            ),
        },
    ]
