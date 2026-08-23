# Eval 质量门禁

`evals.quality_gate` 用于检查多轮 Recovery Eval 汇总是否具备可合并、可复核的最低质量条件。

默认策略如下：

- 至少 5 轮实验；
- `coverage_recovery_rate` 均值不低于 90%；
- 每轮报告必须只保存文件名，不能携带绝对路径；
- 数据集 ID、版本、接口集合和核心指标必须完整；
- `exact_defect_recovery_rate` 不允许使用旧指标回退；
- 必须报告 `baseline_supplement_trigger_rate`，但它只表示未变异草稿触发补例，不能当作误报率；
- 必须提供经独立验证的 Clean Control，不能把 Designer 草稿直接标记为干净样本；
- 有效 `clean_control_alarm_rate` 默认必须为 0；
- 如果只有均值达到 90%，但存在单轮低于 90%，结果为 `warn`，不会冒充“每轮稳定”。

本地检查已有实验汇总：

```powershell
python -m evals.quality_gate `
  --summary <recovery-experiment-summary.json> `
  --output evals/reports/quality-gate-result.json
```

旧实验中的 `recovery_control` 使用未变异 Designer 草稿。离线重算时它会归入 baseline，原先显示的 28% 应解释为“baseline 补例触发率”，不能称为 Clean Control 误报率。由于旧实验没有独立验证的干净对照样本，`clean_control_alarm_rate` 会保持 pending。

如果需要把“每一轮都达到阈值”升级为硬失败，可增加 `--require-all-runs`。CI 使用完全虚构的脱敏样例验证门禁链路，不读取本地私有报告、业务需求、模型输出或密钥。
