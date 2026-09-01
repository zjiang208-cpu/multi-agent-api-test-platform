from __future__ import annotations

from p1_non_llm_gate import pytest_check, regression_checks, run_gate


def main() -> int:
    checks = [
        pytest_check(
            "O8 pure queue transitions and integration",
            "tests/test_o8_queue_transitions.py",
            "tests/test_queue_service.py",
            temp_name=".pytest-basetemp-o8-targeted",
        ),
        *regression_checks(
            ".pytest-basetemp-o8-regression",
            ignore=("tests/test_o7_observability.py",),
        ),
    ]
    return run_gate("O8", checks)


if __name__ == "__main__":
    raise SystemExit(main())
