# 项目概况与当前状态

> 项目：基于 Multi-Agent 的接口自动化测试平台
> 当前版本：`0.1.0`
> 状态快照：2026-08-30，基于提交 `c02fe75`
> 当前定位：已完成本地端到端闭环的个人测开项目，工程验证较完整，但不等同于生产级多租户测试平台。

## 1. 一句话概括

本项目将需求文档、OpenAPI 或接口 YAML 契约转换为可追溯的需求、测试点和测试用例，通过 NLU、Designer、Reviewer 三类 AI 角色辅助理解与设计，再由确定性代码完成 HTTP 请求、鉴权、断言、重试和报告生成，并在需求确认与真实执行前设置两个人工闸门。

## 2. 项目要解决的问题

传统接口测试中，需求理解、测试点拆分、用例编写和回归执行通常分散在不同工具或文档中。本项目尝试解决以下问题：

1. **需求转测试资产的手工成本较高**：测试人员需要反复从需求文档和接口契约中提取参数、业务规则、边界条件与预期结果。
2. **LLM 输出不稳定**：模型可能遗漏测试点、生成重复用例、引用没有证据支持的预期，或者输出无法真正执行的请求与断言。
3. **AI 结果缺少可验证性**：仅凭“模型生成了多少条用例”无法说明质量，需要 Ground Truth、覆盖率、缺陷注入和多轮实验来验证效果。
4. **自动执行存在安全风险**：未经确认的目标地址、鉴权信息和带副作用请求不应被模型直接发送。
5. **测试过程缺少统一追溯链路**：需求、证据、测试点、用例、执行结果和报告之间容易失去关联。

项目的核心思路不是让 AI 完全代替测试人员，而是让 AI 负责擅长的语义理解和测试设计，让程序负责可重复验证的执行与判定，让人工负责关键决策与风险授权。

## 3. 当前完成度与成熟度判断

### 3.1 总体结论

当前版本已经形成以下完整闭环：

```text
需求输入 → 接口识别 → 需求与测试点提取 → 人工确认
→ 用例设计与语义审查 → 用例选择 → 执行确认
→ HTTP 执行与断言 → 报告归档与基线对比
```

从个人项目和面试作品角度，项目已经具备可演示、可运行、可测试、可解释的完整度；从生产平台角度，用户体系、多租户隔离、数据库持久化、分布式任务、统一模型配置和完整审计仍未完成。

### 3.2 成熟度矩阵

| 维度 | 当前状态 | 说明 |
| --- | --- | --- |
| 产品闭环 | 已完成 | 已覆盖需求输入、分析、用例生成、人工确认、执行、报告和回归对比 |
| AI 工作流 | 已完成 V1 | NLU、Designer、Reviewer、一次有界补例和本地校验已落地 |
| 确定性执行 | 已完成 V1 | 支持 HTTP、自动鉴权、9 类断言、有限重试、脱敏和错误分类 |
| 前端工作台 | 已完成 V1 | React 页面覆盖项目、文档、接口、需求、用例、执行和报告流程 |
| 本地持久化 | 已完成 | 项目、工作流、队列、Run 和 Report 以本地 YAML 工件保存 |
| 工程质量 | 较完整 | 有单元测试、黑盒 E2E、浏览器 E2E、覆盖率门禁、构建和契约漂移检查 |
| LLM 离线评测 | 已形成体系 | 有人工 Ground Truth、Mutation、Recovery、多轮汇总和质量门禁 |
| 多模型支持 | 部分完成 | 已抽象 OpenAI-compatible Provider，但当前配置固定为 DeepSeek |
| 生产化能力 | 未完成 | 暂无平台账号、RBAC、多租户、多实例一致性、Secret Manager 和完整审计 |
| 真实业务投产 | 未进行 | 当前没有线上采纳率、业务节省工时或生产缺陷发现率数据 |

## 4. 当前功能范围

### 4.1 项目与配置管理

- 创建、查询、编辑和删除测试项目；
- 配置被测服务 Base URL、超时、TLS、重定向和远程目标策略；
- 配置 OpenAPI 来源、可选源码工作区和只读数据库证据；
- 配置通用 HTTP 登录或短信验证码鉴权流程；
- 凭证仅保存 `env:NAME` 引用，真实值在执行时从进程环境读取；
- 支持显式鉴权预检和 Token 缓存。

### 4.2 需求文档与接口发现

- 支持 TXT、Markdown、RST、HTML、JSON、YAML、DOCX 和 PDF 文档；
- 单文件限制 10 MB，规范化文本限制 500,000 字符；
- 支持上传文件和粘贴文本；
- 支持从需求文档识别接口，也可从 OpenAPI 或单接口 YAML 契约导入；
- 接口保留 Method、Path、参数位置、请求体、响应契约、来源章节和置信度；
- PDF 当前基于文本层提取，不包含 OCR，因此扫描版 PDF 需要先进行文字识别。

### 4.3 Evidence 证据层

当前证据来源包括：

- 需求文档原文及接口相关片段；
- OpenAPI 接口参数、请求体、响应状态码和 Schema；
- Operation YAML 契约；
- 鉴权 Fixture 与鉴权协议信息；
- Java/Spring 源码中的接口与约束信息；
- 白名单范围内的只读数据库 Schema 和 Fixture 信息。

Evidence 层负责保存事实来源和安全摘要，不直接决定业务语义。源码和数据库证据均为可选增强项，缺少它们时仍可基于需求文档和 OpenAPI 运行主流程。

### 4.4 AI 需求理解与测试设计

- NLU Agent：针对单个接口生成结构化 Requirement 和 Test Points；
- Designer Agent：根据已确认需求、测试点和证据生成结构化测试用例；
- Reviewer Agent：识别漏测点、语义缺口、无依据断言、无效用例和重复用例；
- Supplement Designer：仅在 Reviewer 给出明确补例规格时执行一次有界补充；
- Local Final Validator：用确定性规则检查请求、参数、断言、覆盖关系和可执行性；
- Final Case Assembler：去除无法保留的内容并固化最终用例，同时保留未解决问题和剩余缺口。

Final Case Set 现在使用两个正交维度：`execution_readiness` 表示是否存在可执行用例，`quality_state` 表示覆盖完整、仍有缺口或需要复核。历史 `READY` / `NEEDS_CLARIFICATION` 状态继续保留并自动映射，旧 YAML 无需迁移。Human Gate #2 对非 `COMPLETE` 状态要求独立确认，缺口数量和内容会进入审批快照与报告。

### 4.5 多接口顺序处理与恢复

- 用户可选择多个接口创建顺序处理队列；
- 每个接口独立完成 NLU、需求确认、设计和审查；
- 队列采用单 Worker 严格顺序运行，避免并行模型调用导致状态混乱；
- 失败或阻塞时可重试、复用已经保存的 NLU 结果，或跳过当前接口；
- 跳过转换和缓存 NLU 重试资格/状态构造已提取为无存储、无网络依赖的纯策略，队列服务继续负责锁和持久化；
- 后端重启会把执行中的队列标记为 `INTERRUPTED`，保留现场并允许安全重试；
- 单接口与批量执行统一通过 Report Finalizer 保存 Run、构建质量报告并保存 Report，审批重放仍由执行服务读取历史工件；
- 已完成接口的最终用例会累计到项目级用例库。

### 4.6 Human Gate 人工闸门

平台包含两个强制确认点：

| 闸门 | 确认内容 | 主要风险 |
| --- | --- | --- |
| Human Gate #1 | Requirement 版本、指纹、测试点和待确认问题 | 防止未经审核的模型理解直接进入用例设计 |
| Human Gate #2 | 目标环境、Base URL、用例范围、数量、副作用及部分覆盖确认 | 防止错误目标、危险请求或未确认质量缺口被直接执行 |

需求确认后会记录版本和指纹。自动回归只能复用指纹未变化且已经获得执行授权的最终用例。

### 4.7 确定性执行与断言

AI 不直接发送 HTTP 请求，也不判断 PASS/FAIL。当前执行层支持：

- Path、Query、Header 和 JSON Body 渲染；
- HTTP 登录、短信验证码登录、Header/Cookie Token 注入；
- 状态码、JSON 值、JSON 类型、包含关系、字段存在性、数组排序、Header、响应 Schema 和响应时间断言；
- 对 GET、HEAD、OPTIONS 的超时、网络错误、协议错误及非预期 502/503/504 进行有限重试；
- 默认最多 2 次尝试，副作用请求和非幂等方法不自动重试；
- 记录每次 Attempt 的触发原因、耗时、结果和可重试性；
- 对响应 Header 和常见敏感 JSON 字段进行脱敏；
- 将策略错误、超时、网络错误、协议错误和请求配置错误分类记录。

当前数据库能力主要用于证据和 Fixture 解析，尚未把运行时数据库断言纳入公开的 `AssertionType`。

### 4.8 报告、历史与回归对比

- Run 和 Report 均持久化到本地工件，后端重启后仍可读取；
- 报告汇总用例通过、失败、错误、断言失败、尝试次数和错误类型；
- 支持按接口聚合结果；
- 支持选择历史报告作为基线；
- 对比新增非通过用例、已恢复用例、持续非通过用例和各接口数量变化；
- 前端可查看请求尝试时间线、断言明细和失败原因；
- 报告保留执行时的质量状态、覆盖摘要、剩余缺口和待确认问题。

### 4.9 非 LLM 可观测性基础设施

- Queue、Workflow 和 Agent 指标通过统一关联上下文连接；
- 聚合各 Agent 的调用、成功、失败、Repair、平均延迟和 Provider Token；
- 仅保存字段白名单与阶段节点，不保存原始 Prompt、模型 Response 或验证错误正文；
- `AI_TEST_OBSERVABILITY_ENABLED=false` 可关闭写入，写入失败也不会阻断工作流；
- 报告中心展示项目级汇总；当前没有进行真实 LLM 调用，因此不宣称已有真实成本或趋势基线。

## 5. 端到端业务流程

```mermaid
flowchart TB
    A[创建项目并配置被测服务] --> B[上传或粘贴需求文档]
    B --> C[解析文档并发现接口]
    C --> D[选择一个或多个接口]
    D --> E[文档解析与 Evidence 收集]
    E --> F[NLU 生成 Requirement 与 Test Points]
    F --> G{Human Gate #1<br/>需求确认}
    G -->|确认| H[Designer 生成 Draft Cases]
    H --> I[Reviewer 语义审查]
    I --> J{是否需要有界补例}
    J -->|是| K[Supplement Designer]
    K --> L[Local Final Validator]
    J -->|否| M[Final Case Assembler]
    L --> M
    M --> N[项目级 Final Cases]
    N --> O{Human Gate #2<br/>执行确认}
    O -->|确认| P[确定性 HTTP 执行]
    P --> Q[Assertion Engine]
    Q --> R[Run 与 Report 持久化]
    R --> S[历史查看与基线对比]
```

如果 NLU、Designer 或 Reviewer 失败，工作流不会静默跳过问题。队列会保留失败阶段和安全化错误信息，由用户决定重试、复用已有结果或跳过。

## 6. 整体架构设计

### 6.1 分层架构

```mermaid
flowchart TB
    U[用户] --> FE[React 19 + TypeScript 工作台]
    FE --> API[FastAPI Routes / OpenAPI Contract]

    API --> APP[Application Services]
    APP --> WF[LangGraph Workflow]
    APP --> EXEC[Deterministic Execution]
    APP --> STORE[Project-scoped Artifact Stores]

    WF --> NLU[NLU Agent]
    WF --> DES[Designer Agent]
    WF --> REV[Reviewer Agent]
    WF --> RULES[Local Rules & Validator]

    NLU --> LLM[OpenAI-compatible LLM Provider]
    DES --> LLM
    REV --> LLM

    WF --> EVI[Evidence Provider Registry]
    EVI --> DOC[Requirement Document]
    EVI --> OAS[OpenAPI / Operation YAML]
    EVI --> SRC[Optional Java/Spring Source]
    EVI --> DB[Optional Read-only DB Schema]

    EXEC --> AUTH[Auth Provider]
    EXEC --> HTTP[HTTPX]
    EXEC --> ASSERT[Assertion Engine]
    HTTP --> SUT[External System Under Test]

    STORE --> YAML[(Local YAML Artifacts)]
    ASSERT --> REPORT[Report Service]
    REPORT --> YAML
```

### 6.2 核心职责边界

| 区域 | 负责内容 | 明确不负责 |
| --- | --- | --- |
| AI Agents | 语义理解、测试点提取、用例设计、语义缺口识别 | 不发送真实请求，不直接判定 PASS/FAIL |
| Evidence | 收集、脱敏、引用和保存事实 | 不把缺失信息伪装成确定事实 |
| Local Rules | 参数归一化、边界补全、去重、合法性和可执行性校验 | 不替代复杂业务语义判断 |
| Human Gate | 审核需求快照并授权执行范围 | 不承担逐条手工执行 |
| Executor | 鉴权、请求、重试、脱敏和错误分类 | 不让模型动态控制网络请求 |
| Assertion Engine | 按固定规则计算断言结果 | 不使用 LLM 猜测结果是否正确 |
| Artifact Store | 保存可复核的项目与运行状态 | 不提供多实例事务一致性 |

这种“AI 理解 + 程序执行 + 人工决策”的三段式边界，是项目最重要的架构取舍。

## 7. Multi-Agent 工作流设计

### 7.1 NLU Graph

```text
Document Parser → Evidence Retriever → NLU Agent → Human Gate #1
```

NLU 将 Requirement 与 Test Points 作为一个原子结构输出，避免需求版本和测试点版本不一致。Requirement Approval 会记录需求 ID、版本、指纹和测试点数量。

### 7.2 Design Graph

```text
Designer → Reviewer
             ├─ 无补例规格 → Final Case Assembler
             └─ 有补例规格 → Supplement Designer
                              → Local Final Validator
                              → Final Case Assembler
```

Reviewer 只输出结构化审查结论和最多 5 条补例规格，不直接重写完整用例。补例最多执行一次，不设置无界循环，也不通过 Reviewer 自评分数决定是否通过。

### 7.3 结构化输出与稳定性控制

- Agent 输出必须通过 Pydantic 模型校验；
- OpenAI-compatible 请求使用 JSON Object 输出模式和低随机性设置；
- 非 JSON、字段缺失、截断和 Provider 异常会被分类；
- Schema 修复与重试有次数边界；
- 每次工作流有 LLM Call Budget；
- 提示词以版本化 YAML 管理；
- 工作流快照记录提示词版本、SHA-256、模型、调用次数、耗时和 Token 信息；
- 原始错误 Payload 只允许用于内存中的有限修复，不写入持久化元数据。

## 8. 核心数据模型与追溯链路

### 8.1 数据链路

```text
Source Document
  └─ Operation Contract
      ├─ Evidence Bundle
      └─ Requirement Document
          └─ Test Point Collection
              └─ Draft Case Set
                  └─ Reviewer Output
                      └─ Final Case Set
                          └─ Execution Approval
                              └─ Run Result
                                  └─ Report Snapshot / Comparison
```

### 8.2 关键追溯字段

- Operation 保留 `source_document_id` 和结构化 `source_refs`；
- Requirement、Test Point、Case 和 Assertion 均可保存 `evidence_refs`；
- Test Case 保存对应的 `test_point_ids`；
- Final Case Set 保存 Requirement 指纹和接口 ID；
- Execution Approval 固化最终用例集合、环境、Base URL 和副作用确认；
- Run 与 Report 关联 Project、Requirement、Queue 和 Approval；
- Prompt Version 与 Hash 用于解释生成条件变化。

### 8.3 状态模型

主要工作流状态包括：

```text
DOCUMENT_PARSED
→ EVIDENCE_RETRIEVED
→ WAITING_REQUIREMENT_APPROVAL
→ DESIGNING / REVIEWING
→ FINAL_CASES_READY 或 NEEDS_CLARIFICATION
→ APPROVED / RUNNING / CONSUMED / FAILED
```

队列额外保存每个接口的顺序、当前阶段、失败原因、跳过状态和运行周期 ID，用于后端重启后的状态恢复。

## 9. 技术选型与原因

| 层次 | 当前选型 | 选择原因 |
| --- | --- | --- |
| 前端 | React 19、TypeScript、Vite | 组件化工作台、类型约束、构建速度快 |
| 后端 API | FastAPI | 与 Pydantic/OpenAPI 集成自然，适合接口平台和异步 HTTP 场景 |
| 领域模型 | Pydantic v2 | 统一 API、Agent 输出和持久化工件的结构校验 |
| AI 编排 | LangGraph | 明确表达阶段、分支和有界流程，不使用自由对话式 Agent 循环 |
| 模型接入 | OpenAI-compatible HTTP Adapter | 减少对单一 SDK 的业务耦合，为后续多模型比较保留协议层 |
| HTTP 执行 | HTTPX | 支持异步请求、超时、重定向控制、Transport 测试和事件钩子 |
| 数据库证据 | SQLAlchemy、PyMySQL | 提供跨数据库元数据访问和只读约束基础 |
| 本地持久化 | YAML + 原子替换 | 工件可读、可审计，适合个人项目和单机演示 |
| 后端测试 | Pytest、pytest-asyncio、Coverage.py | 覆盖领域规则、异步执行、API 和黑盒流程 |
| 前端测试 | Vitest、Testing Library、Playwright | 覆盖组件行为、构建和真实浏览器流程 |
| 契约治理 | FastAPI OpenAPI + openapi-typescript | 以后端契约为单一事实来源，阻断前后端字段漂移 |

## 10. 存储与运行模型

### 10.1 当前存储方式

默认数据目录为 `.data/`，按项目保存以下工件：

- 项目配置；
- 需求文档与接口契约；
- Requirement、Test Points 和 Final Cases；
- Workflow Snapshot 与 Human Gate Approval；
- Processing Queue；
- Run Result 与 Report Snapshot。

YAML 工件在读取时重新经过 Pydantic 校验，写入时采用“同目录临时文件 + `os.replace`”的原子替换方式，降低进程中断导致半写文件的风险。

### 10.2 当前运行边界

- 工作流后台线程池 `max_workers=1`，适合单机顺序处理；
- 进程内使用锁避免同一实例内的部分并发写冲突；
- LangGraph Checkpointer 当前为内存实现，跨重启恢复依赖平台自己的 Workflow/Queue YAML 快照；
- 本地文件存储不提供跨进程事务和多实例一致性；
- 因此当前适合本地开发、隔离测试和作品演示，不适合直接扩展为多用户在线 SaaS。

## 11. 安全设计

当前已经实现的主要安全控制包括：

- LLM、登录、数据库和测试 Token 只保存环境变量引用；
- 默认只允许访问 `localhost`、`127.0.0.1` 和 `::1`；
- 默认关闭远程 OpenAPI 来源和远程执行目标；
- Base URL 禁止内嵌用户名、密码、Query 和 Fragment；
- 重定向过程中会重新验证每个目标；
- 副作用用例必须显式确认；
- 数据库证据固定为只读，并要求表白名单；
- 响应 Header、JSON 敏感字段、Provider 诊断和持久化错误信息均进行脱敏或长度限制；
- YAML 使用安全加载，文件路径限制在配置的数据根目录内；
- 平台不会导入、编译或执行被测项目源码；
- LLM 不能直接调用 Executor。

仍未完成的平台级安全能力包括用户登录、RBAC、租户隔离、外部 Secret Manager、静态数据加密、不可抵赖审计和生产级网络隔离。

详细规则见 [`../SECURITY.md`](../SECURITY.md)。

## 12. LLM 离线评测体系

### 12.1 为什么不使用“采纳率”作为当前指标

本项目尚未在真实业务团队投产，因此没有测试人员实际采用、修改和拒绝用例的数据。当前不能声称具有真实采纳率，也不能用模拟点击或主观评分替代它。

当前采用离线评测回答两个更可验证的问题：

1. 模型是否覆盖了人工确认的测试点和必要断言；
2. 当用例被注入明确缺陷后，Reviewer 与 Supplement 能否识别并恢复这些缺陷。

### 12.2 Ground Truth 与数据集

`baseline_v1` 版本为 `1.1.0`，当前包含：

- 10 个接口；
- 83 个经人工证据审阅的 Ground Truth Test Points，其中 54 个为响应可验证点，29 个为需要缓存、数据库、用户状态或多次请求观察的 Observation Points；
- 155 个必要断言映射。

Ground Truth 和生成结果映射需要人工确认。框架不把语义相似自动视为正确，也不使用 LLM-as-a-Judge 作为第一版核心质量指标。

### 12.3 主要指标

| 阶段 | 指标 |
| --- | --- |
| NLU | Test Point Recall、Precision、Hallucination Rate |
| Designer | Test Point Coverage、Assertion Coverage、Executable Case Rate、Duplicate Rate、Observation Coverage |
| Reviewer | Gap Recall/Precision、Mutation Detection、Supplement Trigger |
| Recovery | Coverage Recovery、Defect Detection、Semantic Defect Recovery、Exact Defect Recovery |
| Telemetry | 首轮成功率、Repair/Retry、阶段耗时、Token 和调用次数 |
| Ablation | Designer、Reviewer、Supplement、Local Rules 变体对比 |

### 12.4 当前 Recovery 实验结果

五轮实验共包含 120 个 Mutation 样本：

| 指标 | 合并结果 |
| --- | ---: |
| 测试点覆盖恢复率 | 94.17%（113/120） |
| 缺陷检测率 | 90.00%（108/120） |
| 语义缺陷恢复率 | 81.67%（98/120） |
| 精确 Case ID 缺陷恢复率 | 38.33%（46/120） |
| 补例目标召回率 | 85.83%（103/120） |
| Final Validator 通过率 | 100.00%（120/120） |

需要同时保留以下限制：

- Run 1 的覆盖恢复率为 87.50%，因此只能说“五轮平均/合并达到 90%+”，不能说“每轮均达到 90%+”；
- 当前缺少独立验证的 `verified_clean` Clean Control；
- baseline 补例触发率 28% 不能解释为 Clean Control 假阳性率；
- 质量门禁当前整体仍为 `fail`，不能描述为全面通过；
- 精确 Case ID 恢复率较低，说明补例更偏向语义恢复，而不是严格复原原用例结构。

详细口径见 [`evaluation.md`](evaluation.md)、[`recovery_experiments.md`](recovery_experiments.md) 和 [`evaluation-quality-gate.md`](evaluation-quality-gate.md)。

## 13. 测试、CI 与工程质量

### 13.1 最近一次本地验证

- Backend：`254 passed`，默认通过 marker 排除独立 E2E，Pytest 收集阶段零 Warning；
- Backend 综合覆盖率通过 `75%` CI 门槛，10 个高风险模块另有独立行/分支覆盖率下限；
- Frontend P0：`17 tests passed`；P1 非 LLM 新增 `3 tests passed`；
- 核心工作台统计范围（App、页面路由、主要 Actions/Hooks、报告中心）行覆盖率 `67.81%`、分支覆盖率 `66.22%`、函数覆盖率 `51.04%`；
- Frontend production build：通过；
- Backend E2E：覆盖 Human Gate、真实 HTTP、断言、自动回归、报告对比和后端重启恢复；
- Browser E2E：真实串联前端、后端、报告、基线对比和重试明细；
- E2E 默认禁用 LLM，确保验收不依赖外部模型波动和付费 API。

### 13.2 CI 质量门禁

GitHub Actions 当前覆盖：

- 后端单元与集成测试；
- 后端覆盖率门禁；
- 无 LLM 黑盒验收；
- FastAPI OpenAPI 导出；
- TypeScript 契约生成与漂移检查；
- 前端组件测试和覆盖率；
- 前端生产构建；
- Chromium 浏览器 E2E；
- 失败时上传截图和 Trace。

## 14. 当前项目亮点

1. **边界明确**：AI 不执行请求、不判定结果，降低不可控行为进入核心测试链路的风险。
2. **证据驱动**：需求、规则、测试点、用例和断言具有来源关系，避免只展示“AI 生成了若干用例”。
3. **两个人工闸门**：分别控制语义确认和真实执行授权。
4. **有界 Agent 流程**：Reviewer 不打分、不无限自我修复，只允许一次规格化补例。
5. **离线质量评测**：通过人工 Ground Truth、Mutation 和多轮 Recovery 验证生成与修复能力。
6. **失败可解释**：保存阶段状态、Provider 错误分类、HTTP Attempt、断言明细和回归差异。
7. **工程闭环完整**：前后端契约、自动化测试、覆盖率、构建、浏览器 E2E 和状态恢复均纳入验证。

## 15. 当前限制与技术债务

| 限制 | 影响 | 当前处理方式 |
| --- | --- | --- |
| LLM 配置固定为 DeepSeek | 无法直接在界面切换和比较多个模型 | 已保留 Provider Protocol，后续扩展配置层 |
| 缺少 verified clean control | 无法可靠计算 Reviewer 假阳性率 | 质量门禁保持失败，不伪造通过结果 |
| 单轮 Recovery 低于 90% | 稳定性仍有波动 | 保留逐轮结果，不只展示平均值 |
| 精确缺陷恢复率较低 | 补例不能稳定复原原始 Case ID/结构 | 同时报告语义恢复和精确恢复两种口径 |
| 本地 YAML 存储 | 不支持多实例并发和复杂查询 | 当前限定为单机演示和隔离测试 |
| 单 Worker 队列 | 多项目并发吞吐有限 | 优先保证状态简单、可复现和可恢复 |
| 源码证据主要面向 Java/Spring | 对 Python、Go、Node 等源码理解有限 | OpenAPI-first 主流程不依赖源码；后续增加适配器 |
| PDF 不支持 OCR | 扫描文档无法直接提取文本 | 要求预先 OCR 或使用可复制文本版本 |
| 无平台用户与权限系统 | 不适合公网多人共享 | 默认本机目标，不建议公开暴露 API |
| 无真实业务投产数据 | 无法证明采纳率或实际节省工时 | 只陈述离线覆盖、恢复和工程验证指标 |
| 运行时 DB 断言未公开 | 复杂状态变化需要人工观察或外部验证 | 评测中单列 Observation Points 与 Fixture 计划 |

## 16. 后续演进建议

### P0：补齐评测可信度

1. 构建经过独立人工确认的 `verified_clean` 对照集；
2. 补齐 Clean Control Alarm Rate，重新运行质量门禁；
3. 对低覆盖轮次和低精确恢复样本进行错误分类；
4. 在同一 Ground Truth、Prompt 和预算下比较多个模型的 NLU、Designer、Recovery 和成本表现。

### P1：提升平台工程能力

1. 把 LLM Provider、模型、Base URL、推理模式和预算做成可配置 Profile；
2. 将项目、任务、Run 和 Report 迁移到数据库，增加事务和索引；
3. 将后台线程池替换为可持久化任务队列，支持取消、超时和多 Worker；
4. 增加结构化日志、Trace ID、模型调用链和运行指标；
5. 增加平台登录、RBAC、租户隔离和 Secret Manager。

### P2：扩展测试与证据能力

1. 增加 Python/FastAPI、Node/NestJS 等源码证据适配器；
2. 增加运行时只读数据库断言、缓存观察和状态迁移验证；
3. 扩充包含鉴权、分页、幂等、并发和状态机的基准接口；
4. 增加 Prompt/Ablation 可视化和多模型对比报告；
5. 部署一个不依赖真实业务密钥的在线 Demo。

## 17. 仓库结构

```text
ai-api-test-platform-python/
├── backend/
│   ├── app/
│   │   ├── api/             # FastAPI 路由
│   │   ├── models/          # Pydantic 领域模型
│   │   ├── workflow/        # LangGraph、队列、闸门与状态
│   │   ├── requirements/    # 文档、OpenAPI、Operation 与 YAML 工件
│   │   ├── evidence/        # Evidence 协议与 Provider
│   │   ├── providers/       # LLM Provider 与配置
│   │   ├── executor/        # HTTP、鉴权和目标策略
│   │   ├── assertions/      # 确定性断言引擎
│   │   ├── reports/         # 报告生成与存储
│   │   └── runs/            # 执行结果存储
│   ├── config/prompts/      # 版本化 Prompt YAML
│   └── tests/               # 单元、集成与黑盒 E2E
├── frontend/
│   ├── src/components/      # 工作台页面与组件
│   ├── src/api/             # API Client
│   ├── src/types/           # 领域类型与 OpenAPI 生成类型
│   └── e2e/                 # Playwright 浏览器验收
├── evals/                   # Ground Truth、Graders、Mutation、Recovery、Gate
├── examples/                # 示例 SUT 与示例 OpenAPI
├── docs/                    # 架构、流程、评测和本项目概况
├── README.md                # 项目首页与快速开始
└── SECURITY.md              # 安全边界
```

## 18. 项目定位总结

这个项目目前最准确的定位是：

> 一个面向接口测试场景、强调证据追溯与可验证性的 Multi-Agent 测试工作台。它已经完成从需求到报告的本地端到端闭环，并通过自动化测试和离线评测验证主要工程链路；但模型稳定性、Clean Control、多模型对比、分布式存储和用户权限仍是下一阶段工作。

相关文档：

- [README 与运行说明](../README.md)
- [优化点与风险收益评估](optimization-roadmap.md)
- [产品流程与截图](workflow.md)
- [前后端 API 契约治理](api-contract.md)
- [离线评测设计](evaluation.md)
- [Recovery 五轮实验](recovery_experiments.md)
- [质量门禁口径](evaluation-quality-gate.md)
- [安全基线](../SECURITY.md)
