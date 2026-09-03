from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CURRENT_DOCS = (
    ROOT / "README.md",
    ROOT / "docs" / "project-overview.md",
    ROOT / "docs" / "optimization-roadmap.md",
)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_o4_frontend_coverage_claims_are_scoped_to_the_report_center():
    for path in CURRENT_DOCS:
        content = _text(path)
        for match in re.finditer(r"94\.65%", content):
            context = content[max(0, match.start() - 120) : match.end() + 120]
            assert any(
                qualifier in context
                for qualifier in ("报告中心", "有限范围", "不能解释为整个前端")
            ), f"{path.name} contains an unscoped frontend coverage claim: {context!r}"


def test_o4_current_docs_keep_run_and_report_persistence_wording():
    readme = _text(ROOT / "README.md")
    overview = _text(ROOT / "docs" / "project-overview.md")
    security = _text(ROOT / "SECURITY.md")

    assert "Run 与 Report 使用本地持久化快照保存" in readme
    assert "项目、工作流、队列、Run 和 Report 以本地 YAML 工件保存" in overview
    assert "项目、工作流、队列、Run 和 Report 均通过 `.data` 下的本地 YAML 工件持久化" in security


def test_o4_recovery_claims_preserve_the_failed_gate_and_low_run_disclosure():
    readme = _text(ROOT / "README.md")
    overview = _text(ROOT / "docs" / "project-overview.md")
    roadmap = _text(ROOT / "docs" / "optimization-roadmap.md")

    assert "单轮覆盖恢复率最低为 `87.50%`" in readme
    assert "质量门禁当前整体仍为 `fail`" in overview
    assert "`clean_control_alarm_rate` 仍是 pending" in roadmap
    assert "不表述为“每轮均达到 90%”或“质量门禁全面通过”" in readme


def test_o4_current_verification_numbers_and_scope_are_consistent():
    readme = _text(ROOT / "README.md")
    overview = _text(ROOT / "docs" / "project-overview.md")
    roadmap = _text(ROOT / "docs" / "optimization-roadmap.md")

    for content in (readme, overview, roadmap):
        assert "254 passed" in content or "254 collected / passed" in content
        assert "17 tests passed" in content
        assert "67.81%" in content
        assert "66.22%" in content
    assert "优化启动基线（实施前" in roadmap
    assert "Pytest 收集阶段零 Warning" in readme


def test_o4_legacy_architecture_docs_are_explicitly_historical():
    architecture = _text(ROOT / "docs" / "architecture" / "current-architecture.md")
    migration = _text(ROOT / "docs" / "architecture" / "migration-plan.md")

    assert "历史设计记录（Phase 0）" in architecture[:500]
    assert "历史设计记录（Phase 0）" in migration[:500]
    assert "当前状态统一见" in architecture[:500]
    assert "final Reviewer" not in migration


def test_o4_clean_control_docs_require_structured_verification_not_metadata():
    eval_readme = _text(ROOT / "evals" / "README.md")

    assert "结构化 `control_verification`" in eval_readme
    assert "至少两名不同复核者" in eval_readme
    assert "旧的 `metadata.control_kind` 不具备认证效力" in eval_readme
