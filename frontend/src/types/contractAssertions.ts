import type { components as OpenApiComponents } from "./openapi.generated";
import type {
  ExecutionAttempt,
  ExecutionResult,
  ReportComparison,
  ReportCountDelta,
  ReportSnapshot,
  RunResult,
} from "./api";

type Schemas = OpenApiComponents["schemas"];
type SameKeys<Manual, Generated> =
  Exclude<keyof Manual, keyof Generated> extends never
    ? Exclude<keyof Generated, keyof Manual> extends never
      ? true
      : false
    : false;
type SameType<Left, Right> =
  [Left] extends [Right]
    ? [Right] extends [Left]
      ? true
      : false
    : false;
type Assert<Condition extends true> = Condition;

type _ExecutionAttemptKeys = Assert<SameKeys<ExecutionAttempt, Schemas["ExecutionAttempt"]>>;
type _ExecutionResultKeys = Assert<SameKeys<ExecutionResult, Schemas["ExecutionResult"]>>;
type _RunResultKeys = Assert<SameKeys<RunResult, Schemas["RunResult"]>>;
type _ReportSnapshotKeys = Assert<SameKeys<ReportSnapshot, Schemas["ReportSnapshot"]>>;
type _ReportCountDeltaKeys = Assert<SameKeys<ReportCountDelta, Schemas["ReportCountDelta"]>>;
type _ReportComparisonKeys = Assert<SameKeys<ReportComparison, Schemas["ReportComparison"]>>;

type _ExecutionStatus = Assert<SameType<ExecutionResult["status"], Schemas["ExecutionResult"]["status"]>>;
type _AttemptTrigger = Assert<SameType<ExecutionAttempt["trigger"], Schemas["ExecutionAttempt"]["trigger"]>>;
type _AttemptOutcome = Assert<SameType<ExecutionAttempt["outcome"], Schemas["ExecutionAttempt"]["outcome"]>>;
type _ReportStatus = Assert<SameType<ReportSnapshot["status"], Schemas["ReportSnapshot"]["status"]>>;
