from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


@dataclass(frozen=True)
class Check:
    name: str
    command: list[str]
    cwd: Path


def pytest_check(name: str, *test_files: str, temp_name: str) -> Check:
    return Check(
        name,
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            temp_name,
            *test_files,
        ],
        BACKEND,
    )


def npm_executable() -> str:
    executable = shutil.which("npm.cmd") or shutil.which("npm")
    if executable is None:
        raise RuntimeError("npm was not found on PATH")
    return executable


def frontend_test(name: str, test_file: str) -> Check:
    return Check(
        name,
        [
            npm_executable(),
            "exec",
            "--",
            "vitest",
            "run",
            "--config",
            "vitest.p1.non-llm.config.ts",
            test_file,
        ],
        FRONTEND,
    )


def regression_checks(temp_name: str, *, ignore: tuple[str, ...] = ()) -> list[Check]:
    pytest_ignores = tuple(f"--ignore={test_file}" for test_file in ignore)
    return [
        pytest_check("full backend regression", *pytest_ignores, temp_name=temp_name),
        Check(
            "frontend P0 regression",
            [npm_executable(), "exec", "--", "vitest", "run", "--config", "vitest.p0.acceptance.config.ts"],
            FRONTEND,
        ),
        Check("frontend production build", [npm_executable(), "run", "build"], FRONTEND),
    ]


def run_gate(label: str, checks: list[Check]) -> int:
    for check in checks:
        print(f"\n[{label}] {check.name}", flush=True)
        try:
            completed = subprocess.run(check.command, cwd=check.cwd, check=False)
        except OSError as exc:
            print(f"Could not start check: {exc}", flush=True)
            return 2
        if completed.returncode != 0:
            print(f"\n{label} stopped at failed check: {check.name}", flush=True)
            return completed.returncode
    print(f"\n{label} gate passed.", flush=True)
    return 0
