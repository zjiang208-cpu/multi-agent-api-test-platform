# 前后端 API 契约治理

FastAPI OpenAPI 是项目接口契约的单一事实来源。前端不手工维护另一份独立的接口枚举，而是通过生成文件和编译期断言发现字段漂移。

## 契约链路

1. `backend/scripts/export_openapi.py` 在禁用 LLM 的临时数据目录中构建 FastAPI 路由并导出 OpenAPI JSON；
2. `openapi-typescript` 生成 `frontend/src/types/openapi.generated.ts`；
3. `frontend/src/types/contractAssertions.ts` 检查执行、Run、报告与报告对比模型的字段集合；
4. CI 重新生成契约，并通过 Git 差异检查阻断未提交的契约变化；
5. TypeScript 构建继续检查状态枚举与 Attempt 类型是否兼容。

导出过程不会启动 HTTP 服务、读取业务数据或调用 LLM。`.openapi/openapi.json` 只是本地中间文件，已加入忽略规则；生成的 TypeScript 契约需要提交到版本库。

## 后端模型变化后的处理

在仓库根目录依次执行：

```powershell
cd backend
python scripts\export_openapi.py --output ..\frontend\.openapi\openapi.json

cd ..\frontend
npm run api:generate
npm run api:check
npm run test:coverage
npm run build
```

如果 `api:check` 失败，应审查生成文件差异，并同步更新前端适配代码或类型断言；不应直接删除漂移检查。
