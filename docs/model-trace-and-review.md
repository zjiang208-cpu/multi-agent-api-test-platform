# 模型调用追溯与契约审查

## 去哪里看

需求确认和测试用例页面底部展开“模型调用记录”。面板只显示当前项目选中工作流的调用，按阶段和阶段内序号排列。对未保存模型身份的历史工作流隐藏面板。一个阶段可能因重试或人工修订出现多次，恢复工作流后追加编号。

| 字段 | 来源与含义 |
|---|---|
| requested_model | 实际发出的请求中的 model，例如 deepseek-flash |
| response_model | 服务端响应顶层 model 原值，可能仍是别名，也可能含具体发布号 |
| model_version | 服务端明确返回的顶层 model_version，未给出时留空 |
| system_fingerprint | 服务端返回的系统指纹，不能代替版本号 |

只接收长度不超过 200 的受限标识符。缺失或不合格式的值显示“未返回”。不会用当前别名映射补写历史版本。若供应商只返回别名，记录不能证明具体底层版本。接入新供应商时需核对其返回字段。

- 工作流快照 metadata 保存 llm_<stage>_call_<n>_requested_model 等字段。离线评测将其解析到 by_stage 下的 model_calls。
- 启用观测时，项目 artifacts/observability 下的 YAML 在 model_calls 中按调用记录阶段、尝试、模式、状态和模型身份。业务场景生成通过 workflow_id 关联服务端分配的场景 ID。调用成功表示模型返回了结构化内容，草稿还需单独通过业务校验。
- 黑马点评生成脚本的新工件会把上述标识保存在 usage 中。2026-12-16 的旧三组响应仅留存 Token 信息，不能反查当次返回版本。原 SHA256 固定文件未变。不要为补版本信息重新发起付费生成。

## Reviewer 1.5 和场景草稿 v2

- Markdown 接口发现阶段会读取“成功响应数据”“响应字段”等章节中的字段表。按 data 对象生成候选路径，只作层级核对。原来已导入且缺少该元数据的 Markdown 需在重新解析后才有提示。只凭列举不完整的表格不会自动修改或删除断言。
- 对确定了 HTTP 状态码的 JSON 断言，只有同状态的所有响应模式都明确禁止该路径时，最终组装才隔离该断言。若无其余断言则隔离用例。存在性预期为 false、开放对象、未解析引用和不确定分支不会因缺少字段而被拦截。
- 对写接口，从同项目同会话的目录匹配同资源 GET、列表或详情。只提供最多三个读回候选，由 Reviewer 判断业务依据。场景生成提示要求在缓存一致性场景中预热、写入、复查记录，再清理。候选不会扩展单接口审批，也不会自动执行请求。
- 运行记录可见建议。跨资源依赖、不同路由命名、最终一致性等待策略仍需明确的业务规则。当前验证没有证明新提示词的真实模型收益。

## 黑马点评离线复核

固定 43 条模型用例与 10 份 Java API 文档。审查发现 G2-09、G2-10、G2-11 的 $.data.author.name 与文档字段提示 $.data.name 有层级差异。三条均保留待核对，使用已人工确认的修正副本后不再提示。创建、删除商铺类型均匹配到 GET /shop-type/list。该样本来自已知失败案例，不能作为独立留出集。

从仓库根目录运行，使用本机已有三份固定输出。只读文档和模型用例，输出到新文件，不会调用模型或启动 Java 服务。

```powershell
$out = Join-Path $env:TEMP ("hmdp-review-" + [guid]::NewGuid() + ".json")
backend/.venv/Scripts/python.exe scripts/hmdp-audit/review_pilot.py --project 'D:/idea/IntelliJ IDEA 2024.2.1/workspace/hm-dianping' --output $out
Get-Content -LiteralPath $out -Encoding UTF8
```

已有实验的正常版与变体结果、夹具要求见[黑马点评试验记录](hmdp-deepseek-pilot-2026-12-16.md)。
