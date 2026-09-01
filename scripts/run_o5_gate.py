from __future__ import annotations

from p1_non_llm_gate import frontend_test, pytest_check, regression_checks, run_gate


def main() -> int:
    checks = [
        pytest_check(
            "O5 backend quality-state contracts",
            "tests/test_o5_quality_state.py",
            temp_name=".pytest-basetemp-o5-targeted",
        ),
        frontend_test("O5 frontend quality confirmation", "src/components/O5QualityGate.test.tsx"),
        *regression_checks(
            ".pytest-basetemp-o5-regression",
            ignore=("tests/test_o8_queue_transitions.py", "tests/test_o7_observability.py"),
        ),
    ]
    return run_gate("O5", checks)


if __name__ == "__main__":
    raise SystemExit(main())
