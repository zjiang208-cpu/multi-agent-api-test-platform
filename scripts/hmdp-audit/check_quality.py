"""Verify paired offline replay outcomes against the frozen 2026-12-16 study."""
import sys
from collections import Counter

from summarize_multi import ROOT, index, read


def check(tag="quality"):
    for name in ("control", "blog-order", "type-cache"):
        saved = read(ROOT / f"{name}-{tag}.json")
        run, = saved["platform"]
        original, = read(ROOT / f"{name}.json")["platform"]
        if not (saved["rows_restored"] and saved["redis_empty"]
                and run["variant"] == name and run["pin"] == original["pin"]
                and run["scenario"]["cleanup"] == "passed"):
            raise ValueError(f"{name} baseline or cleanup mismatch")
        cases = index(run, "D_quality")
        if cases.keys() != index(original, "D").keys() or len(cases) != 49:
            raise ValueError(f"{name} cohort changed")
        for (_, case_id), row in cases.items():
            expected = "passed"
            if case_id == "CASE-PROFILE-007":
                expected = "blocked"
            elif name == "blog-order" and case_id in {"CASE-HOT-DEFAULT", "CASE-HOT-PAGE2"}:
                expected = "failed"
            if row["status"] != expected:
                raise ValueError(f"{name} unexpected outcome for {case_id}")
        failed_steps = [step["step"] for step in run["scenario"]["steps"] if step["status"] != "passed"]
        if failed_steps != (["list_after_create"] if name == "type-cache" else []):
            raise ValueError(f"{name} unexpected scenario outcome")
        print(name, dict(Counter(row["status"] for row in cases.values())), failed_steps)


if __name__ == "__main__":
    check(*sys.argv[1:])
