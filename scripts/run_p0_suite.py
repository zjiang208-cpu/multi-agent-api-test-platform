from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Check:
    name: str
    command: list[str]
    cwd: Path


def _pytest(test_file: str, temp_name: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--basetemp",
        temp_name,
        test_file,
    ]


def _npm() -> str:
    executable = shutil.which("npm.cmd") or shutil.which("npm")
    if executable is None:
        raise RuntimeError("npm was not found on PATH")
    return executable


def _checks(*, include_warning_gate: bool) -> list[Check]:
    checks = [
        Check(
            "O1 verified clean control and quality gate",
            _pytest("tests/test_p0_quality_trust.py", ".pytest-basetemp-p0-o1"),
            ROOT / "backend",
        ),
        Check(
            "O2 high-risk backend regressions and per-module coverage",
            [sys.executable, str(ROOT / "scripts" / "run_p0_backend_gate.py")],
            ROOT,
        ),
        Check(
            "O3 frontend core flows and scoped coverage",
            [
                _npm(),
                "exec",
                "--",
                "vitest",
                "run",
                "--config",
                "vitest.p0.acceptance.config.ts",
                "--coverage",
            ],
            ROOT / "frontend",
        ),
        Check(
            "O4 documentation consistency",
            _pytest("tests/test_p0_repository_hygiene.py", ".pytest-basetemp-p0-o4"),
            ROOT / "backend",
        ),
    ]
    if include_warning_gate:
        checks.append(
            Check(
                "O4 warning-free Pytest collection",
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "--collect-only",
                    "-q",
                    "--basetemp",
                    ".pytest-basetemp-p0-warning",
                    "-W",
                    "error",
                ],
                ROOT / "backend",
            )
        )
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the four P0 optimization checks")
    parser.add_argument(
        "--skip-warning-gate",
        action="store_true",
        help="Skip the O4 full-suite warning gate while warnings are being remediated.",
    )
    args = parser.parse_args()

    failed: list[str] = []
    try:
        checks = _checks(include_warning_gate=not args.skip_warning_gate)
    except RuntimeError as exc:
        print(f"Unable to prepare P0 checks: {exc}", flush=True)
        return 2

    for check in checks:
        print(f"\n[P0] {check.name}", flush=True)
        try:
            completed = subprocess.run(check.command, cwd=check.cwd, check=False)
        except OSError as exc:
            print(f"Could not start check: {exc}", flush=True)
            failed.append(check.name)
            continue
        if completed.returncode != 0:
            failed.append(check.name)

    if failed:
        print("\nP0 checks failed:", flush=True)
        for name in failed:
            print(f"- {name}", flush=True)
        return 1
    print("\nAll selected P0 checks passed.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
