# 基于 Multi-Agent 的接口自动化测试平台

> 将接口需求文档转换为可追溯的测试点、测试用例和执行报告。
> AI 负责理解和设计，确定性代码负责执行和判定，人工确认负责控制风险。

[产品演示](#产品演示) · [架构设计](#架构设计) · [快速开始](#快速开始) · [测试与验证](#测试与验证)

## 项目简介

这是一个面向接口测试场景的 AI 自动化测试平台。它从 Markdown 需求文档、OpenAPI
或单接口 YAML 契约中提取接口和业务规则，再经过 NLU、Designer、Reviewer 三个工作流角色，
生成带证据引用的测试用例，最后由确定性 HTTP 执行层完成请求、鉴权、断言和报告生成。

它重点解决三个问题：

- 测试人员需要手工把需求文档转换成测试点和测试用例；
- LLM 可能生成缺少依据、不可执行或重复的用例；
- 未经确认的副作用请求可能被误发到真实环境。

## 核心能力

- 需求解析：支持 Markdown、OpenAPI 和“一文件一个接口”的 YAML 契约；
- 证据追溯：接口、业务规则、测试点、用例和报告保留来源关系；
- AI 工作流：NLU 提取需求，Designer 设计用例，Reviewer 进行语义审查；
- 人工闸门：需求确认和执行确认分别控制内容正确性与真实请求授权；
- 确定性执行：HTTP 请求、鉴权注入、断言评估和敏感信息脱敏不交给模型猜测；
- 报告归档：支持历史报告、基线对比、错误分类、HTTP 重试时间线和 HTML 测试报告。
- 契约治理：从 FastAPI OpenAPI 自动生成 TypeScript 类型，并在 CI 中阻断前后端字段漂移。

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 前端 | React 19、TypeScript、Vite、Vitest、Testing Library、Playwright |
| 后端 | Python 3.11+、FastAPI、Pydantic、HTTPX |
| AI 工作流 | LangChain、LangGraph、结构化输出 |
| 数据与报告 | 本地 `.data` 目录、JSON 快照、HTML 报告 |
| 质量保障 | Pytest、Vitest、Testing Library、Playwright、OpenAPI 契约漂移检测、GitHub Actions、前后端覆盖率门禁 |

## 产品演示

### 30 秒看懂闭环

```mermaid
flowchart TB
    subgraph S1["① 需求理解"]
        direction LR
        A["需求输入"] --> B["接口与 Evidence"] --> C["NLU：规则 / 测试点"]
        C --> G1{"Human Gate #1<br/>需求确认通过？"}
        G1 -- "否：暂停" --> H1["需求快照待修订"]
    end

    subgraph S2["② 用例生成与修复"]
        direction LR
        D["Designer<br/>生成草稿"] --> R["Reviewer<br/>语义审查"] --> Q{"发现缺口？"}
        Q -- "否" --> V["Final Validator<br/>可执行性校验"]
        Q -- "是：最多一次" --> P["Repair / Supplement Designer<br/>按规格补例"]
        P --> V
        V --> F{"Final Cases<br/>可执行？"}
        F -- "否：停止" --> E["记录原因"]
    end

    subgraph S3["③ 安全执行与反馈"]
        direction LR
        G2{"Human Gate #2<br/>执行授权？"} --> X["确定性 HTTP<br/>执行"]
        G2 -- "否：暂停" --> H2["执行保持待授权"]
        X --> T["Attempt + Retry Policy"]
        T --> Y{"失败且可重试？"}
        Y -- "是" --> X
        Y -- "否：完成或不可重试" --> Z["断言 / 报告<br/>基线对比"]
    end

    G1 -- "是" --> D
    F -- "是" --> G2

    classDef normal fill:#eef2ff,stroke:#6366f1,color:#0f172a
    classDef decision fill:#fff7ed,stroke:#f59e0b,color:#0f172a
    classDef repair fill:#fef2f2,stroke:#ef4444,color:#0f172a
    classDef execution fill:#ecfdf5,stroke:#10b981,color:#0f172a
    class A,B,C,D,R,V normal
    class G1,Q,F,G2,Y decision
    class H1,H2,E,P repair
    class X,T,Z execution
```

### 场景一：从需求文档到可分析接口

<p align="center"><img src="docs/screenshots/01-project-overview.png" width="960" alt="项目总览：显示当前项目、流程阶段和测试资产数量"></p>

平台把项目、需求文档、接口目录、测试用例和报告放在同一条流程中。用户可以从需求文档开始，
逐个选择接口进入分析，而不是先手工维护一份与需求脱节的测试清单。

### 场景二：AI 分析必须能够回到证据

NLU 根据需求原文和关联证据提取业务规则、成功与失败场景、参数约束和待确认问题。
在进入用例设计前，用户可以检查规则、测试点和证据来源；未确认的需求快照不能继续进入 Designer。

<p align="center"><img src="docs/screenshots/05-requirement-analysis.png" width="960" alt="需求分析：提取业务规则和测试点"></p>

需求分析完成后，用户可以在确认页逐项检查业务规则、测试点和证据来源：

<p align="center"><img src="docs/screenshots/06-requirement-confirmation.png" width="960" alt="需求确认：查看规则、测试点和证据来源"></p>

### 场景三：执行前有风险闸门，执行后有可解释报告

执行前，平台展示目标环境、用例数量、副作用用例和执行策略，要求人工确认后才会发起真实请求。
执行层按确定性规则完成 HTTP 请求和断言评估，报告中可以查看每条用例的 HTTP 状态、断言结果和失败详情。
执行器会为每次 HTTP 尝试保存脱敏的 Attempt 记录；仅对非副作用的 GET/HEAD/OPTIONS 请求执行有界重试，策略拦截、配置错误、断言失败和预期 5xx 不会盲目重试。
Run 与 Report 使用本地持久化快照保存，报告支持历史列表、按 API 聚合以及显式的基线/当前版本回归对比。

执行前确认目标环境和用例范围：

<p align="center"><img src="docs/screenshots/09-execution-confirmation.png" width="960" alt="执行确认：确认目标环境、用例范围和副作用策略"></p>

执行完成后可以选择历史报告作为基线，查看新增失败、已恢复用例、错误分类、重试次数和断言明细：

<p align="center"><img src="docs/screenshots/10-test-report.png" width="960" alt="测试报告：查看 PASS、FAIL 和断言明细"></p>

完整的十张流程截图和阶段说明见 [`docs/workflow.md`](docs/workflow.md)。

## 架构设计

### AI、确定性代码与人工确认的边界

| 部分 | 负责内容 | 不负责内容 |
| --- | --- | --- |
| NLU / Designer / Reviewer | 理解业务语义、提取测试点、设计和审查用例 | 不直接发送真实 HTTP 请求 |
| Evidence 层 | 保存需求、OpenAPI、配置和接口事实的来源关系 | 不替代人工确认业务规则 |
| Deterministic Executor | 鉴权注入、请求发送、断言判定、脱敏和报告 | 不让模型猜测 PASS/FAIL |
| Human Gate | 确认需求快照、执行目标和副作用范围 | 不参与每条请求的手工执行 |

这个边界使系统既能利用 LLM 处理自然语言，又能把高风险的执行和判定留在可测试、可审计的代码中。

### 关键设计取舍

- 默认禁止远程目标执行，避免开发环境误把测试请求发往生产服务；
- 凭证只保存为 `env:NAME` 引用，真实值只在请求需要时从进程环境解析；
- Reviewer 输出的是有边界的审查结果和补例规格，最终用例仍经过本地校验；
- 每个工作流快照记录提示词版本和 SHA-256 哈希，便于复现当时的生成条件；
- FastAPI OpenAPI 是接口契约的单一事实来源，前端生成文件只由脚本更新，CI 会拒绝未同步的字段变更；
- 当前版本使用本地数据目录，适合作为作品演示和隔离测试环境，不等同于生产级多租户平台。

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 20+
- PowerShell（以下命令以 Windows 为例）

完整 AI 流程需要配置 DeepSeek API Key；不配置时仍可启动前后端、查看界面并运行不依赖外部模型的测试。
示例被测服务和需求契约均为仓库内的本地示例，不需要真实业务账号。

### 1. 启动后端

在终端一执行：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. 启动示例被测服务

在终端二，从仓库根目录执行：

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn examples.sample_sut.main:app --host 127.0.0.1 --port 18281
```

示例 SUT 地址为 `http://127.0.0.1:18281`，需求契约为
[`examples/requirements/sample-openapi.yaml`](examples/requirements/sample-openapi.yaml)。
创建项目时，将被测服务地址指向该地址，并选择这个本地 OpenAPI 文件。

### 3. 启动前端

在终端三执行：

```powershell
cd frontend
npm ci
npm run dev
```

打开 `http://127.0.0.1:5173`。后端健康检查为 `http://127.0.0.1:8000/health`，
Swagger API 文档为 `http://127.0.0.1:8000/docs`。

### 4. 开启完整 AI 流程（可选）

在启动后端之前，在同一个终端设置环境变量：

```powershell
$env:AI_TEST_LLM_ENABLED = "true"
$env:DEEPSEEK_API_KEY = "只在本机设置，不要提交到仓库"
```

当前版本使用兼容 OpenAI 接口的 DeepSeek 配置，模型和地址由后端统一管理。`.env.example` 只作为变量名参考；
当前后端不会自动加载 `.env` 文件，因此请在启动进程前设置环境变量，或使用部署平台的 Secret 配置。

## 测试与验证

最近一次本地验证结果：

- Backend：`254 passed`（默认通过 marker 排除独立 E2E），Pytest 收集阶段零 Warning；
- Backend coverage：综合覆盖率继续通过 CI 的 `75%` 门槛，并对 10 个高风险模块设置独立行/分支覆盖率下限；
- Frontend P0：`17 tests passed`；P1 非 LLM 状态与可观测性新增 `3 tests passed`；纳入 `App.tsx`、`AppPageRouter.tsx`、主要 Actions/Hooks 和报告中心后的 P0 行覆盖率 `67.81%`、分支覆盖率 `66.22%`、函数覆盖率 `51.04%`；`npm run build` 构建成功；
- Backend E2E：独立验证 Human Gate、真实 HTTP、断言、自动回归、报告对比和后端重启恢复，全程禁用 LLM；
- Browser E2E：使用 Playwright 和独立固定数据目录，真实串联前端交互、后端报告接口、基线对比与重试明细，全程禁用 LLM；
- CI：推送和 Pull Request 会分别执行后端单元测试、无 LLM 黑盒验收、OpenAPI 契约漂移检测、前端组件测试、前端覆盖率门禁、生产构建和 Chromium 浏览器验收；失败时归档截图与 trace，配置见 [`.github/workflows/ci.yml`](.github/workflows/ci.yml)。

本地验证命令：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest

# 查看覆盖率并生成 HTML 报告
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing --cov-report=html

# 无 LLM 黑盒验收：测试会自行启动后端和仓库内示例 SUT
.\.venv\Scripts\python.exe -m pytest -o addopts="" --basetemp .pytest-basetemp-e2e -q -m e2e tests/e2e/test_full_acceptance.py

cd ..\frontend
npm run test:coverage
npm run build

# 首次运行安装浏览器；随后真实启动前后端执行报告中心验收
npx playwright install chromium
npm run test:e2e
```

在仓库根目录可运行优化总门禁：

```powershell
python scripts\run_p0_suite.py
python scripts\run_p1_non_llm_suite.py
```

前后端接口模型发生变化后，先重新导出并生成契约：

```powershell
cd backend
python scripts\export_openapi.py --output ..\frontend\.openapi\openapi.json

cd ..\frontend
npm run api:generate
npm run api:check
```

生成机制与漂移处理方式见 [`docs/api-contract.md`](docs/api-contract.md)。

## 离线 LLM 质量评测

项目提供了独立的离线评测框架，覆盖 NLU、Designer、Reviewer 和 Telemetry：

- NLU：Test Point Recall、Precision 和 Hallucination Rate；
- Designer：Test Point Coverage、Assertion Coverage、Executable Case Rate 和 Duplicate Rate；
- Reviewer：通过删除用例、删除断言、重复用例和 Expected 篡改等 Mutation 计算 Gap Recall/Precision；进一步通过缺陷注入评估缺陷识别、补例恢复和结构化修复能力；
- Telemetry：聚合首轮成功、Repair/Retry、阶段耗时和 Token 使用；
- Recovery：支持将带双人复核记录、数据集版本和用例指纹的 verified clean control 与未变异 baseline、多类 Mutation 分开统计；当前真实 clean control 标注仍待补齐，不用测试夹具冒充实测结果；
- Ablation：对比 Designer、Reviewer、Supplement 和 Local Rules 变体。

评测只对人工确认的 Ground Truth 计算质量指标，不使用 Reviewer 自评或 LLM-as-a-Judge 作为第一版核心指标。未完成标注时，报告保持 `pending_annotation`，不会编造分数；人工确认的模型漏测通过 `reviewed_missing_assertion_ids` 显式登记，仍按未匹配断言计入覆盖率分母。

在 `baseline_v1` 的 10 个接口上，五轮重复 Recovery 实验共评估 120 个 Mutation 样本，合并测试点覆盖恢复率为 `94.17%（113/120）`，缺陷检测率为 `90.00%（108/120）`。单轮覆盖恢复率最低为 `87.50%`，且独立验证的 Clean Control 仍待补齐，因此结果只表述为“五轮平均/合并达到 90%+”，不表述为“每轮均达到 90%”或“质量门禁全面通过”。详细口径见 [`docs/recovery_experiments.md`](docs/recovery_experiments.md)。

评测框架、数据契约和标注方式见 [`evals/README.md`](evals/README.md) 与 [`docs/evaluation.md`](docs/evaluation.md)。真实需求、业务数据、模型原始输出和评测报告只保留在本地忽略目录。

## 安全边界与当前限制

- 不提交 `.env`、真实账号、密码、Token、API Key 或业务需求原文；
- 默认禁止远程目标和远程 OpenAPI 来源，真实接口执行前请使用隔离环境；
- 项目、队列、Run 和 Report 保存在本地 `.data` 持久化快照中并支持进程重启恢复；当前仍是单机文件存储，不保证多实例并发一致性，也不替代生产数据库；
- 平台不会导入或执行被测项目代码；
- 当前 LLM 配置以 DeepSeek 为默认实现，其他模型服务商尚未做成通用配置界面。

更多安全约束见 [`SECURITY.md`](SECURITY.md)，架构和实现边界见 [`docs/architecture/current-architecture.md`](docs/architecture/current-architecture.md)，
后续演进记录见 [`docs/architecture/migration-plan.md`](docs/architecture/migration-plan.md)。

## 项目文档

- [`docs/project-overview.md`](docs/project-overview.md)：项目功能、架构、成熟度、评测结果、限制与演进方向总览
- [`docs/optimization-roadmap.md`](docs/optimization-roadmap.md)：当前优化项的收益、风险、投入、优先级与验收标准
- [`docs/workflow.md`](docs/workflow.md)：完整产品流程、截图索引和部署说明
- [`docs/architecture/current-architecture.md`](docs/architecture/current-architecture.md)：当前架构与实现边界
- [`SECURITY.md`](SECURITY.md)：安全基线
- [`docs/architecture/migration-plan.md`](docs/architecture/migration-plan.md)：后续演进记录
