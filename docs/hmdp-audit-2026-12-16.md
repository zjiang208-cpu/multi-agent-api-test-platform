# 黑马点评 10 个接口首轮审计

## 后续验证 · 独立实例真实 HTTP 已完成

2026-12-16 在独立 MySQL 8、Redis 5 和 Spring Boot 进程上完成三轮，每轮 38 次真实 HTTP 请求，合计 114 次。所有脚本断言通过，包括预期的业务拒绝、401 和 400。每轮比较 11 张表的完整行快照，清理后与初始值相同，Redis 键数回到 0。自增序列继续前进，脚本使用创建响应中的 ID。结束后已检查临时进程与目录均已清理。下文“首轮”描述的是此前的 MVC 隔离检查。

| 场景 | 三轮验证结果 |
|---|---|
| 商铺详情、分类分页 | 完整与缺字段样本的冷、热响应分别一致，缺字段样本均省略 area、avgPrice、openHours。存在记录缓存有效期约 30 分钟，不存在记录约 2 分钟。6 条同类型记录分为 5+1，空页和无匹配类型返回空数组 |
| 优惠券详情 | 下架普通券可查且无秒杀字段，已过期秒杀券可查且返回库存与时间，不存在的 ID 返回业务失败 |
| 用户摘要、热门笔记、笔记详情 | 未登录摘要 401，合成会话获续期。12 条笔记跨页同赞数按 ID 降序，匿名、已点赞、未点赞状态均符合预期 |
| 商铺类型列表、创建、删除 | 排序及缓存复读一致。创建和删除后缓存键消失，重查列表反映变更。重复名称、删除被引用类型、重复删除均被拒绝 |
| 用户资料 | JSON null、空请求体和损坏 JSON 均返回 400 且未写入。首次创建、只改城市、忽略请求中的其他用户 ID 和计数均验证通过 |

**评测决定建议**：保留两个争议点待业务裁决。建议新版契约统一规定上述三种非法请求返回 400，并为完整和可空商铺分别建样本。其他已覆盖场景可作为固定回归样例。未改动旧版评分标准。请求通过率不能代表 AI 生成质量。

### 复跑

从平台根目录运行 [isolated_http.py](../scripts/hmdp-audit/isolated_http.py)。需要本机 JDK 17、项目现有 Surefire 报告及对应 Maven JAR、MySQL 8.0、Redis Windows 版及同目录 redis-cli、Python 环境中的 PyMySQL 和 HTTPX。用 --mysqld 和 --redis 可指定程序绝对路径。输出文件须为新路径。

```powershell
$result = Join-Path $env:TEMP ("hmdp-http-" + [guid]::NewGuid() + ".json")
backend/.venv/Scripts/python.exe scripts/hmdp-audit/isolated_http.py --project 'D:/idea/IntelliJ IDEA 2024.2.1/workspace/hm-dianping' --output $result
```

[本次逐轮 HTTP 状态记录](hmdp-http-2026-12-16.json)仅保存方法、路径、状态及恢复结论。HTTP 200 中的业务失败由脚本另外校验。每次复跑从源码编译 Java 8 字节码，使用随机本机端口和临时数据目录。只提取原 SQL 的 11 条建表语句，去除 begin_time 和 end_time 的零时间默认值以兼容严格模式，再运行质量迁移并写入合成夹具。原始库和 Java 文件未修改。

**边界**：由脚本直接发起 HTTP，未接入 AI 工作流。会话直接写入临时 Redis，未覆盖验证码登录、自然过期、并发缓存竞争、RabbitMQ 和秒杀下单。临时库用于重现契约行为，不是现有业务数据库的逐字克隆。

## 首轮检查记录

2026-12-16 · 对照 [baseline_v1 1.2.0](../evals/datasets/baseline_v1/manifest-v1.2.yaml)、本机 hm-dianping 的 docs/api、src/main/java/com/hmdp、Mapper XML、MySQL hmdp 库和 Redis。Java 目录未发现 Git 版本信息。本轮保留原有实现和历史标注。

## 结论

建议继续使用黑马点评。先用商铺分类分页和优惠券详情建立成功路径的可复现样例。两个待裁决问题集中在用户资料请求解析、商铺可空字段。正式评测应单独标记争议点、保留原始分母，不回写历史标注。下列 B 表示可进入受控回归候选，C 表示有明确争议。没有接口完成隔离环境成功链路及恢复验收，暂不定 A。

## 两处需要先裁决

### 1. PUT /user/info 的 JSON null 与基线冲突，已在 MVC 层复现

- [USER-008-BOUNDARY-REQUIRED](../evals/datasets/baseline_v1/manifest-v1.2.yaml#L1982) 预期 HTTP 200、success=false、user info is required。[标注逻辑](../evals/ground_truth_review.py#L263)专门区分 JSON null 与缺失请求体。Java 文档 user/update-user-info.md 使用“请求体为空”，没有明确这两种输入的区别。
- 在已模拟登录、Content-Type 为 application/json 的条件下，JSON 字面量 null、零字节请求体和损坏的 JSON 均得到 HTTP 400、success=false、Request body is invalid。UserController.java:143 的 @RequestBody 必填，绑定阶段先失败，WebExceptionAdvice.java:24 处理该异常，方法中的空值判断无法覆盖该请求。
- 建议采用当前 HTTP 400 行为，在新版契约中分别写明三种输入。若产品明确要求区分 JSON null，应调整请求解析并分别回归，单纯放宽必填可能合并空体和 null。决策完成前不据此认定 AI 漏测或服务错误。

### 2. GET /shop/{id} 的成功用例依赖未声明的数据条件

- [成功断言](../evals/datasets/baseline_v1/manifest-v1.2.yaml#L65)要求 area、avgPrice、openHours 存在且类型正确，夹具仅要求商铺 ID 存在。文档 shop/get-shop.md 罗列主要字段，未明确每个字段都必填。
- MySQL 实际 33 条商铺记录中，area 有 5 条为空，avg_price 有 6 条为空，open_hours 有 5 条为空。合并去重后有 6 条至少缺一项，27 条三项完整。ID 1 属于完整组。这个比例不能直接当成测试误报率。
- application.yaml 配置 non_null。隔离测试用仅有 ID 的模拟商铺确认空字段被省略。未对真实 6 条记录发 HTTP 请求，仍需在隔离环境核对缓存命中与未命中两条路径。
- 建议同时准备完整与缺字段两类固定样本。完整样本保留严格类型断言，另一类待业务确认是否允许省略。若字段业务必填，记录数据质量缺陷，避免直接放宽评分。

## 分接口审计

| 接口 | 暂定 | 本轮证据 | 下一项验收 |
|---|---|---|---|
| GET /shop/of/type | B | typeId=0、current=0 业务失败，缺 typeId、类型错误均 400。源码按 id 升序，每页 5 条。库中仅 1 个类型超过 5 条 | 固定同一类型的 6 条以上商铺，核对默认页、跨页不重复、末页与空页 |
| GET /shop/{id} | C | 0 返回业务失败。模拟对象空字段省略，真实库有 6 条存在空值 | 裁决字段可空性，回归完整与缺字段样本、缺失 ID 及缓存 |
| GET /shop-type/list | B | 模拟空列表返回 []。18 个类型仅 9 个不同 sort 值，当前缓存键 TTL 为 -1，即无过期时间 | 只断言 sort 非递减，同值顺序不作要求。隔离验证增删后缓存重建 |
| GET /voucher/{id} | B | 负数返回业务失败。Mapper 按 ID 左连接，6 张普通券均无秒杀关联，9 张秒杀券均有关联 | 各取固定样本，验证字段省略、有效期、下架可查和不存在 ID |
| GET /blog/hot | B | current=0 业务失败。源码按 liked、id 双降序。当前仅 6 条笔记、4 个不同点赞数 | 扩充隔离数据至超过 10 条，包含跨页同赞数，验证排序及匿名 isLike |
| GET /blog/{id} | B | 0 业务失败，当前无缺失作者的笔记。作者与点赞状态由不同来源补充 | 固定同一笔记，分别核对匿名、已点赞和未点赞身份 |
| GET /user/me | B | 无用户上下文返回 401，模拟用户返回摘要 | 通过真实测试会话核对有效、过期和缺失 Token 以及敏感字段缺失 |
| POST /shop-type | B | 匿名 401，空对象、负 sort 业务失败。名称唯一索引已存在，sort 缺省 0 | 隔离验证重复名、首尾空格、默认排序、创建后列表可见及清理 |
| PUT /user/info | C | 匿名 401，超长城市业务失败，非法日期 400，JSON null 见上 | 分离解析失败与业务失败，验证部分更新、首次创建、其他字段保持和恢复 |
| DELETE /shop-type/{id} | B | 匿名 401，0 业务失败。存在商铺到类型的外键，代码先检查引用再删除 | 仅使用隔离环境新建的专用类型，检查被引用拒绝、移除引用后成功、再次删除和缓存 |

## 环境与证据边界

- 通过本机已有测试连接配置访问 MySQL 8.0.39，在 READ ONLY 事务内查询表结构、索引、外键及聚合计数并回滚。Redis 仅做 PING 和指定缓存键 TTL 查询。未导出业务记录或凭据。Java 默认连接参数尝试未通过，测试 DSN 成功，完整应用启动时需核对实际环境变量。
- 检查时 8081 无监听。重新编译当前 Java 源码，使用 Spring MockMvc standalone、实际 LoginInterceptor、WebExceptionAdvice 和模拟用户上下文。商铺成功对象及类型空列表由桩提供。没有启动 Spring Boot、真实 Token 刷新、消息队列或数据库写入。23 项是行为快照，不能用作接口质量通过率。
- 仓库根目录 PowerShell 复跑如下。使用 JDK 17 和本机既有 Maven Surefire 报告中的依赖路径，不运行原项目测试或启动服务。缺少报告时可用 -DependencyClasspath 指定以分号分隔的测试依赖 JAR 路径。编译输出保存在独立系统临时目录。

```powershell
$rows = & ./scripts/hmdp-audit/run.ps1 -Project 'D:/idea/IntelliJ IDEA 2024.2.1/workspace/hm-dianping'
$rows
$rows.Count
```

见[检查源码](../scripts/hmdp-audit/HmdpAudit.java)和[执行脚本](../scripts/hmdp-audit/run.ps1)。如契约裁决改变预期，同步修改行为检查并建立新版本基线。

## 升级为正式评测的顺序

1. 先处理上述两个争议点，冻结规则、样本版本和复核记录。对旧实验保留原始结果。
2. 在独立 MySQL 与 Redis 环境构造固定数据，优先跑分页和优惠券详情，随后覆盖缓存、会话与用户相关行为。不要把当前库中未被引用的现有类型当作可删除的测试夹具。
3. 写接口仅使用本轮创建的资源和专用测试账号。每轮核对数据库与缓存终态，清理失败时停止后续轮次。建议同一基线连续运行三轮，结果一致且能恢复后再升级为 A。
