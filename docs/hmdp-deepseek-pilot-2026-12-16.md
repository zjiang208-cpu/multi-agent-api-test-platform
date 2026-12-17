# 黑马点评 · DeepSeek 单轮生成与缺陷对照实验

2026-12-16。10 个接口、3 次模型请求、43 条固定用例、每轮 161 个断言。正常版原始结果为 **40/43**。三处失败源自同一字段层级错误。单接口断言能检出热门笔记排序变化，未检出创建后缓存仍旧。补充的三步用例能检出缓存问题。

## 实验口径

[模型适配器调用脚本](../scripts/hmdp-audit/generate_pilot.py)用平台 OpenAICompatibleProvider 调用 deepseek-flash，关闭思考，温度 0，每次最多 4800 输出 Token。只发了三组手工整理的脱敏接口描述与合成夹具说明。每组仅生成一次，分别得到 14、13、16 条。第三组超过提示的 14 条，全部保留，未挑选成功样本。供应商返回输入 1401、输出 4132 Token。按[官方价格表](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)的高峰未命中价估算，(1401×2 + 4132×8) / 1000000 = 0.035858 元，实际以账单为准。

[回放适配器](../scripts/hmdp-audit/platform_pilot.py)按 SHA256 锁定本次审核过的三份输出，限制请求方法和路径，转换为平台 TestCase，在独立本机服务中调用 HttpExecutor 与 ReportService。脚本处理合成会话、逐例写入恢复及 JSON null 的四字节传输。这个传输适配仅适用于本次 PUT 测试，未改变通用执行器。测试未经过 UI、完整 NLU/Designer/Reviewer 工作流或在线审批队列。结果仅适用于给定输入与夹具。

## 正常版结果

| 项目 | 每轮观察 |
|---|---|
| 人工脚本 | 38 次 HTTP 请求，另核对数据库、缓存、会话和清理 |
| 模型原始集合 | 40/43 条通过，158/161 个断言通过，0 个执行错误 |
| 按契约修正后 | 43/43 条通过，复用 40 条未改结果，仅重新执行 3 条受影响用例 |
| 独立补充用例 | 查类型列表预热 → 创建 sort=0 的类型 → 再查首项，三步通过 |

正常版三轮复用同一份生成结果，证明执行可重复，不能推断三次独立生成的稳定性。人工请求为连续场景，不能按请求条数与模型做覆盖率比较。G2-09、10、11 将作者昵称写为 $.data.author.name。提示只提到作者 name，未写明确切 JSON 路径。根据 [BLOG-003-POSITIVE-AUTHOR](../evals/datasets/baseline_v1/manifest-v1.2.yaml#L1462) 和正常服务行为，仅对笔记详情改为 $.data.name。原始用例、失败和二次结果分别保留。

## 临时源码单缺陷对照

[变异脚本](../scripts/hmdp-audit/fault_probe.py)每次只替换临时目录中一个 Java 文件的一个表达式，Java 工程保持原样。每个变体分别跑一次完整模型集合及独立人工探针。以正常版通过且变体新增目标失败为检出条件。

| 变体 | 模型原始 | 对齐路径后 | 人工探针 | 补充缓存用例 |
|---|---:|---:|---|---|
| 正常版 | 40/43 | 43/43 | 基线通过 | 三步通过 |
| 同赞笔记 ID 从降序改成升序 | 38/43 | 41/43 | 观察到首条 ID 从 12 变为 5 | 三步通过 |
| 创建类型后跳过缓存失效 | 40/43 | 43/43 | 数据库已有新行，旧缓存仍存在，列表无新行 | 第三步准确失败 |

排序变体新增失败 G2-04、G2-05。缓存变体中创建响应仍然正确，模型独立请求之间又恢复了数据，无法判断后续可见性。人工补充场景在三步之间保留状态。两个变体都是人为注入，不能外推真实缺陷发现率。下一轮建议让 Reviewer 对写操作明确列出后续可观察的读取接口和前置缓存状态，再在未参与调试的其他规则上验证。

## 评测基线

[1.3 候选](../evals/datasets/baseline_v1/manifest-v1.3-candidate.yaml)由[迁移脚本](../evals/migrate_hmdp_v1_3.py)从 1.2 创建。保留原完整字段类型检查，新增三个可空列同时为空时的字段省略检查，JSON null 预期改为 HTTP 400。两处均采用已观察行为作为候选，状态 pending，等待独立业务复核。旧版标注和 Java 契约未改。本次 161 个断言为模型生成结果，未使用候选清单做正式评分。

## 本机离线复跑

依赖见[隔离环境说明](hmdp-audit-2026-12-16.md)。从仓库根目录运行。必须保留 output/hmdp-deepseek-20261216 下的三份 group JSON。它们和逐轮报告保存在 Git 忽略目录，单独克隆代码不会携带。以下命令不访问模型，使用新文件名防止覆盖。

```powershell
$project = 'D:/idea/IntelliJ IDEA 2024.2.1/workspace/hm-dianping'
$tag = [guid]::NewGuid()
$dir = 'output/hmdp-deepseek-20261216'
backend/.venv/Scripts/python.exe scripts/hmdp-audit/isolated_http.py --project $project --platform-pilot --output "$dir/control-$tag.json"
if ($LASTEXITCODE) { throw '正常版执行失败' }
foreach ($fault in 'blog-order','type-cache') {
    backend/.venv/Scripts/python.exe scripts/hmdp-audit/isolated_http.py --project $project --fault $fault --output "$dir/$fault-$tag.json"
    if ($LASTEXITCODE) { throw '变体执行失败' }
}
```

每份报告的 platform 数组中，summary 为原始结果，non_passing 给出失败用例和断言编号，aligned 为路径对齐后的结果，cache_scenario 为人工补充的三步状态，变体另有 probe。脚本成功退出表示实验完成，缺陷是否被检出要比较报告。最终报告分别为 control-final.json、blog-order-final.json、type-cache-final.json。所有轮次的 11 张表记录和 Redis 键数均已恢复。
