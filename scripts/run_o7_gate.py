from __future__ import annotations

from p1_non_llm_gate import frontend_test, pytest_check, regression_checks, run_gate


def main() -> int:
    checks = [
        pytest_check(
            "O7 structured and failure-isolated observability",
            "tests/test_o7_observability.py",
            temp_name=".pytest-basetemp-o7-targeted",
        ),
        frontend_test("O7 frontend aggregate panel", "src/components/O7ObservabilityPanel.test.tsx"),
        *regression_checks(".pytest-basetemp-o7-regression"),
    ]
    return run_gate("O7", checks)


if __name__ == "__main__":
    raise SystemExit(main())
