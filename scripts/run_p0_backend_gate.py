from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from check_backend_risk_coverage import check_coverage


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
COVERAGE_JSON = BACKEND / ".coverage-p0-o2.json"


def main() -> int:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--basetemp=.pytest-basetemp-p0-o2",
        "--cov=app",
        "--cov-branch",
        f"--cov-report=json:{COVERAGE_JSON}",
    ]
    completed = subprocess.run(command, cwd=BACKEND, check=False)
    if completed.returncode != 0:
        return completed.returncode
    failures = check_coverage(COVERAGE_JSON)
    if failures:
        print("P0 backend risk coverage gate failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("P0 backend tests and 10-module risk coverage gate passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
