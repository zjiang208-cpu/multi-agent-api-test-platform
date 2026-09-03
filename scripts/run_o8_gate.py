from __future__ import annotations

import sys

from p1_non_llm_gate import Check, ROOT, pytest_check, regression_checks, run_gate


def main() -> int:
    regressions = regression_checks(".pytest-basetemp-o8-regression")
    checks = [
        pytest_check(
            "O8 extracted boundaries and integrations",
            "tests/test_o8_queue_transitions.py",
            "tests/test_o8_queue_retry_policy.py",
            "tests/test_o8_report_finalizer.py",
            "tests/test_queue_service.py",
            "tests/test_human_gate.py",
            "tests/test_phase7.py",
            "tests/test_o5_quality_state.py",
            temp_name=".pytest-basetemp-o8-targeted",
        ),
        Check(
            "backend full regression and high-risk coverage",
            [sys.executable, str(ROOT / "scripts" / "run_p0_backend_gate.py")],
            ROOT,
        ),
        *regressions[1:],
    ]
    return run_gate("O8", checks)


if __name__ == "__main__":
    raise SystemExit(main())
