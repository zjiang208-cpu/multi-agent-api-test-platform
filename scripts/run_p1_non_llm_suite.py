from __future__ import annotations

from p1_non_llm_gate import (
    Check,
    FRONTEND,
    frontend_test,
    npm_executable,
    pytest_check,
    run_gate,
)


def main() -> int:
    npm = npm_executable()
    checks = [
        pytest_check(
            "O5/O8/O7 and full backend regression",
            temp_name=".pytest-basetemp-p1-non-llm-final",
        ),
        frontend_test(
            "O5 frontend quality confirmation",
            "src/components/O5QualityGate.test.tsx",
        ),
        frontend_test(
            "O7 frontend aggregate panel",
            "src/components/O7ObservabilityPanel.test.tsx",
        ),
        Check(
            "frontend P0 regression",
            [npm, "exec", "--", "vitest", "run", "--config", "vitest.p0.acceptance.config.ts"],
            FRONTEND,
        ),
        Check("frontend production build", [npm, "run", "build"], FRONTEND),
    ]
    return run_gate("P1 non-LLM", checks)


if __name__ == "__main__":
    raise SystemExit(main())
