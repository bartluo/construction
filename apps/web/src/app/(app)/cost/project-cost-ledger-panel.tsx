"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  exportProjectCostLedgerCsv,
  getProjectCostLedger,
  listWbsTasks,
  type LedgerAllocationStatus,
  type LedgerCategory,
  type LedgerValidStatus,
  type ProjectCostLedger,
  type ProjectCostLedgerLine,
  type ProjectCostLedgerQuery,
} from "@/lib/api-client";

function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

type LoadState =
  | { phase: "idle" }
  | { phase: "loading"; data?: ProjectCostLedger }
  | { phase: "ready"; data: ProjectCostLedger }
  | { phase: "error"; message: string };

type CategoryFilter = "all" | LedgerCategory;
type AllocationFilter = "all" | LedgerAllocationStatus;
type ValidFilter = "all" | LedgerValidStatus;

const CATEGORY_OPTIONS: Array<{ value: CategoryFilter; label: string }> = [
  { value: "all", label: "全部类别" },
  { value: "material", label: "材料费" },
  { value: "labor", label: "人工费" },
  { value: "subcontract", label: "专业分包费" },
];

const ALLOCATION_OPTIONS: Array<{ value: AllocationFilter; label: string }> = [
  { value: "all", label: "全部状态" },
  { value: "allocated", label: "已分配" },
  { value: "unallocated", label: "未分配" },
];

const VALID_OPTIONS: Array<{ value: ValidFilter; label: string }> = [
  { value: "all", label: "全部有效状态" },
  { value: "valid", label: "有效" },
  { value: "source_changed", label: "来源已变更" },
  { value: "reversed", label: "已冲正" },
  { value: "corrected", label: "已更正" },
];

const PAGE_SIZE_OPTIONS = [10, 20, 50] as const;
const DEFAULT_PAGE = 1;
const DEFAULT_PAGE_SIZE = 20;

interface LedgerTaskOption {
  id: string;
  code: string;
  name: string;
}

type TasksState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; items: LedgerTaskOption[] }
  | { phase: "error"; message: string };

type ExportState =
  | { phase: "idle" }
  | { phase: "exporting" }
  | { phase: "done"; rowCount: number; empty: boolean }
  | { phase: "error"; message: string };

interface ProjectCostLedgerPanelProps {
  projectId: string;
  onClose?: () => void;
}

function validStatusTone(status: string): "success" | "warning" | "danger" {
  if (status === "valid") return "success";
  if (status === "reversed" || status === "corrected") return "warning";
  return "danger";
}

function lineKey(line: ProjectCostLedgerLine): string {
  return `${line.category}-${line.source_record_id}`;
}

function sourceEvidence(line: ProjectCostLedgerLine): string {
  if (line.category === "material") {
    const parts = [
      line.material_log_no ? `施工日志 ${line.material_log_no}` : null,
      line.material_code,
      line.material_name,
      line.material_specification,
      line.material_quantity !== null && line.material_quantity !== undefined
        ? `数量 ${line.material_quantity}`
        : null,
    ].filter(Boolean);
    return parts.join(" · ") || line.source_reference || "—";
  }
  if (line.category === "labor") {
    const parts = [
      line.labor_expense_code,
      line.labor_expense_name,
      line.labor_wage_id ? `工资单 ${line.labor_wage_id}` : null,
      line.labor_conversion_id ? `折算 ${line.labor_conversion_id}` : null,
    ].filter(Boolean);
    return parts.join(" · ") || line.source_reference || "—";
  }
  const parts = [
    line.subcontract_expense_code,
    line.subcontract_expense_name,
    line.subcontract_payee,
  ].filter(Boolean);
  return parts.join(" · ") || line.source_reference || "—";
}

/**
 * 项目实际成本综合明细台账（P1-INTEGRATION-048）。
 *
 * 把材料费、人工费、专业分包费三类实际成本来源统一展示为一张只读台账：已分配与未分配、
 * 来源已变更异常、每笔原始业务凭据、业务日期与归属状态。筛选只改变明细集合，分类汇总、
 * 项目总额与守恒核对始终来自后端基于完整数据的返回值，不在前端重新累计。切换项目时清空
 * 旧结果并用请求序号丢弃迟到响应。
 */
export function ProjectCostLedgerPanel({ projectId, onClose }: ProjectCostLedgerPanelProps) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [category, setCategory] = useState<CategoryFilter>("all");
  const [allocation, setAllocation] = useState<AllocationFilter>("all");
  const [validStatus, setValidStatus] = useState<ValidFilter>("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [keyword, setKeyword] = useState("");
  const [tasksState, setTasksState] = useState<TasksState>({ phase: "idle" });
  const [tasksReloadToken, setTasksReloadToken] = useState(0);
  const [page, setPage] = useState(DEFAULT_PAGE);
  const [pageSize, setPageSize] = useState<number>(DEFAULT_PAGE_SIZE);
  const [exportState, setExportState] = useState<ExportState>({ phase: "idle" });
  const requestSeq = useRef(0);
  const tasksSeq = useRef(0);
  const exportSeq = useRef(0);

  useEffect(() => {
    setState({ phase: "idle" });
    setCategory("all");
    setAllocation("all");
    setValidStatus("all");
    setDateFrom("");
    setDateTo("");
    setWbsTaskId("");
    setKeyword("");
    setTasksState({ phase: "idle" });
    setPage(DEFAULT_PAGE);
    setPageSize(DEFAULT_PAGE_SIZE);
    setExportState({ phase: "idle" });
    requestSeq.current += 1;
    tasksSeq.current += 1;
    exportSeq.current += 1;
  }, [projectId]);

  // WBS 任务选项来自项目级只读任务列表，独立于分页明细加载，保证选项完整
  useEffect(() => {
    if (!projectId) return;
    const seq = (tasksSeq.current += 1);
    setTasksState({ phase: "loading" });
    listWbsTasks(projectId)
      .then((result) => {
        if (seq !== tasksSeq.current) return;
        const items: LedgerTaskOption[] = result.data.map((task) => ({
          id: task.id,
          code: task.code,
          name: task.name,
        }));
        setTasksState({ phase: "ready", items });
        // 已选任务不属于新项目时清除旧选择
        setWbsTaskId((previous) =>
          previous && !items.some((item) => item.id === previous) ? "" : previous,
        );
      })
      .catch((cause: unknown) => {
        if (seq !== tasksSeq.current) return;
        setTasksState({
          phase: "error",
          message: describeApiError(cause).description,
        });
      });
  }, [projectId, tasksReloadToken]);

  const filters = useMemo<ProjectCostLedgerQuery>(() => {
    const result: ProjectCostLedgerQuery = {};
    if (category !== "all") result.category = category;
    if (allocation !== "all") result.allocation_status = allocation;
    if (validStatus !== "all") result.valid_status = validStatus;
    if (dateFrom) result.date_from = dateFrom;
    if (dateTo) result.date_to = dateTo;
    if (wbsTaskId) result.wbs_task_id = wbsTaskId;
    if (keyword.trim()) result.keyword = keyword.trim();
    return result;
  }, [category, allocation, validStatus, dateFrom, dateTo, wbsTaskId, keyword]);

  // 分页参数始终成对传递，满足后端「page 与 page_size 必须同时提供或同时省略」契约
  const query = useMemo<ProjectCostLedgerQuery>(
    () => ({ ...filters, page, page_size: pageSize }),
    [filters, page, pageSize],
  );

  useEffect(() => {
    if (!projectId) return;
    const seq = (requestSeq.current += 1);
    setState((previous) => ({
      phase: "loading",
      data: previous.phase === "ready" || previous.phase === "loading" ? previous.data : undefined,
    }));
    getProjectCostLedger(projectId, query)
      .then((result) => {
        if (seq !== requestSeq.current) return;
        setState({ phase: "ready", data: result.data });
        // 总记录数变化导致当前页越界时收敛到最后一页
        const pageSizeValue = query.page_size ?? 20;
        const maxPage = Math.max(1, Math.ceil(result.data.total_lines / pageSizeValue));
        if ((query.page ?? 1) > maxPage) {
          setPage(maxPage);
        }
      })
      .catch((cause: unknown) => {
        if (seq !== requestSeq.current) return;
        setState({ phase: "error", message: describeApiError(cause).description });
      });
  }, [projectId, reloadToken, query]);

  const data =
    state.phase === "ready"
      ? state.data
      : state.phase === "loading"
        ? (state.data ?? null)
        : null;
  const unavailable = (data?.categories ?? []).filter((item) => !item.available);
  const totalLines = data?.total_lines ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalLines / pageSize));
  const currentPage = Math.min(page, totalPages);
  const hasPrev = currentPage > 1;
  const hasNext = currentPage < totalPages;
  const hasFilters =
    category !== "all" ||
    allocation !== "all" ||
    validStatus !== "all" ||
    Boolean(dateFrom) ||
    Boolean(dateTo) ||
    Boolean(wbsTaskId) ||
    Boolean(keyword.trim());

  // 任何筛选条件变化都回到第一页（filters 仅在其依赖变化时重建）
  const firstRenderRef = useRef(true);
  useEffect(() => {
    if (firstRenderRef.current) {
      firstRenderRef.current = false;
      return;
    }
    setPage(DEFAULT_PAGE);
  }, [filters]);

  function clearFilters() {
    setCategory("all");
    setAllocation("all");
    setValidStatus("all");
    setDateFrom("");
    setDateTo("");
    setWbsTaskId("");
    setKeyword("");
    setPage(DEFAULT_PAGE);
  }

  function changePageSize(nextSize: number) {
    setPageSize(nextSize);
    setPage(DEFAULT_PAGE);
  }

  /**
   * 导出当前筛选条件下的全部明细（不受分页影响）。
   * 使用请求序号隔离项目切换后的迟到响应；导出失败明确提示，不生成不完整文件。
   */
  function handleExport() {
    if (exportState.phase === "exporting") return;
    const seq = (exportSeq.current += 1);
    const targetProject = projectId;
    setExportState({ phase: "exporting" });
    exportProjectCostLedgerCsv(targetProject, filters)
      .then((result) => {
        if (seq !== exportSeq.current || targetProject !== projectId) return;
        if (typeof document !== "undefined" && typeof URL.createObjectURL === "function") {
          const url = URL.createObjectURL(result.blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = result.filename;
          document.body.appendChild(link);
          link.click();
          link.remove();
          URL.revokeObjectURL(url);
        }
        setExportState({
          phase: "done",
          rowCount: result.rowCount,
          empty: result.rowCount === 0,
        });
      })
      .catch((cause: unknown) => {
        if (seq !== exportSeq.current || targetProject !== projectId) return;
        setExportState({ phase: "error", message: describeApiError(cause).description });
      });
  }

  return (
    <div aria-label="实际成本综合明细台账" className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">实际成本综合明细台账</h3>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            aria-label="导出筛选结果"
            disabled={exportState.phase === "exporting"}
            onClick={handleExport}
          >
            {exportState.phase === "exporting" ? "导出中…" : "导出筛选结果"}
          </Button>
          <Button
            type="button"
            variant="outline"
            aria-label="刷新实际成本综合明细台账"
            onClick={() => setReloadToken((value) => value + 1)}
          >
            刷新台账
          </Button>
          {onClose ? (
            <Button type="button" variant="outline" onClick={onClose}>
              关闭综合台账
            </Button>
          ) : null}
        </div>
      </div>

      {exportState.phase === "error" ? (
        <div
          aria-label="台账导出失败"
          className="mt-3 rounded border p-3 text-sm"
        >
          <p>台账导出失败：{exportState.message}</p>
        </div>
      ) : null}

      {exportState.phase === "done" ? (
        <div
          aria-label="台账导出结果"
          className="mt-3 rounded border p-3 text-sm"
        >
          {exportState.empty
            ? "当前筛选条件下没有可导出的记录，已导出仅含表头的 CSV 文件"
            : `已导出 ${exportState.rowCount} 条记录`}
        </div>
      ) : null}

      {state.phase === "error" ? (
        <div aria-label="实际成本综合明细台账失败" className="mt-3 rounded border p-3 text-sm">
          <p>实际成本综合明细台账加载失败：{state.message}</p>
          <Button
            type="button"
            variant="outline"
            aria-label="重试"
            className="mt-2"
            onClick={() => setReloadToken((v) => v + 1)}
          >
            重试
          </Button>
        </div>
      ) : null}

      {state.phase === "loading" && !data ? (
        <p className="mt-3 text-sm text-muted-foreground">实际成本综合明细台账加载中…</p>
      ) : null}

      <section aria-label="筛选条件" className="mt-3 flex flex-wrap items-end gap-2">
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">成本类别</span>
          <select
            aria-label="按成本类别筛选"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={category}
            onChange={(event) => setCategory(event.target.value as CategoryFilter)}
          >
            {CATEGORY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">业务日期起</span>
          <input
            type="date"
            aria-label="业务日期起"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={dateFrom}
            onChange={(event) => setDateFrom(event.target.value)}
          />
        </label>
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">业务日期止</span>
          <input
            type="date"
            aria-label="业务日期止"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={dateTo}
            onChange={(event) => setDateTo(event.target.value)}
          />
        </label>
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">WBS 任务</span>
          <select
            aria-label="按 WBS 任务筛选"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={wbsTaskId}
            onChange={(event) => setWbsTaskId(event.target.value)}
          >
            <option value="">全部任务</option>
            {(tasksState.phase === "ready" ? tasksState.items : []).map((task) => (
              <option key={task.id} value={task.id}>
                {task.code} {task.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">分配状态</span>
          <select
            aria-label="按分配状态筛选"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={allocation}
            onChange={(event) => setAllocation(event.target.value as AllocationFilter)}
          >
            {ALLOCATION_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">有效状态</span>
          <select
            aria-label="按有效状态筛选"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={validStatus}
            onChange={(event) => setValidStatus(event.target.value as ValidFilter)}
          >
            {VALID_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs">
          <span className="text-muted-foreground">关键字</span>
          <input
            type="text"
            aria-label="按关键字筛选"
            placeholder="来源编号、名称或业务凭据"
            className="mt-1 rounded border px-2 py-1 text-sm"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
        </label>
        <Button
          type="button"
          variant="outline"
          aria-label="清空筛选条件"
          disabled={!hasFilters}
          onClick={clearFilters}
        >
          清空筛选
        </Button>
      </section>

      {tasksState.phase === "loading" ? (
        <p className="mt-2 text-xs text-muted-foreground">WBS 任务选项加载中…</p>
      ) : null}

      {tasksState.phase === "error" ? (
        <div
          aria-label="WBS 任务选项加载失败"
          className="mt-2 rounded border p-2 text-xs"
        >
          <p>WBS 任务选项加载失败：{tasksState.message}</p>
          <Button
            type="button"
            variant="outline"
            aria-label="重试加载 WBS 任务选项"
            className="mt-1"
            onClick={() => setTasksReloadToken((value) => value + 1)}
          >
            重试
          </Button>
        </div>
      ) : null}

      {data ? (
        <>
          <p className="mt-1 text-xs text-muted-foreground">{data.rule}</p>

          <section aria-label="项目成本汇总" className="mt-3">
            <h4 className="text-sm font-medium">项目成本汇总</h4>
            <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm md:grid-cols-4">
              <div>
                <dt className="text-muted-foreground">项目综合实际成本</dt>
                <dd>{money(data.project_actual_cost)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">已分配有效成本</dt>
                <dd>{money(data.allocated_cost)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">未分配有效成本</dt>
                <dd>{money(data.unallocated_cost)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">金额核对</dt>
                <dd>
                  {data.reconciled ? (
                    <StatusBadge label="核对一致" tone="success" />
                  ) : (
                    <StatusBadge label="核对不成立或不可核对" tone="danger" />
                  )}
                </dd>
              </div>
            </dl>
          </section>

          <section aria-label="三类成本分类汇总" className="mt-3">
            <h4 className="text-sm font-medium">三类成本分类汇总</h4>
            <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-3">
              {data.categories.map((item) => (
                <div key={item.category} className="rounded border p-2 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-medium">{item.category_label}</span>
                    {item.available ? (
                      item.conserved ? (
                        <StatusBadge label="核对一致" tone="success" />
                      ) : (
                        <StatusBadge label="核对不成立" tone="danger" />
                      )
                    ) : (
                      <StatusBadge label="来源不可用" tone="danger" />
                    )}
                  </div>
                  <dl className="mt-1 grid grid-cols-2 gap-x-2 gap-y-0.5 text-xs">
                    <dt className="text-muted-foreground">实际成本</dt>
                    <dd>{money(item.project_cost)}</dd>
                    <dt className="text-muted-foreground">已分配</dt>
                    <dd>{money(item.allocated_cost)}</dd>
                    <dt className="text-muted-foreground">未分配</dt>
                    <dd>{money(item.unallocated_cost)}</dd>
                    {item.category === "labor" ? (
                      <>
                        <dt className="text-muted-foreground">来源已变更（不计入有效）</dt>
                        <dd>{money(item.source_changed_cost)}</dd>
                      </>
                    ) : null}
                  </dl>
                </div>
              ))}
            </div>
          </section>

          <section aria-label="来源已变更异常金额" className="mt-3 rounded border p-2 text-sm">
            <span className="text-muted-foreground">来源已变更人工费（异常，不计入有效成本）：</span>
            <span className="font-medium">{money(data.source_changed_labor_cost)}</span>
            <span className="ml-1 text-muted-foreground">
              （{data.source_changed_labor_count} 条）
            </span>
          </section>

          {unavailable.length > 0 ? (
            <div aria-label="部分来源不可用" className="mt-2 rounded border p-2 text-xs">
              {unavailable.map((item) => (
                <p key={item.category}>
                  {item.category_label}来源不可用：{item.reason || "未返回原因"}
                </p>
              ))}
            </div>
          ) : null}

          <DataTable
            className="mt-2"
            caption="实际成本综合明细台账"
            rows={data.lines}
            rowKey={lineKey}
            isLoading={state.phase === "loading"}
            emptyTitle="暂无符合条件的成本记录"
            emptyDescription="没有匹配当前筛选条件的材料费、人工费或专业分包费记录"
            columns={[
              { key: "category", header: "成本类别", render: (line) => line.category_label },
              {
                key: "business_date",
                header: "业务日期",
                render: (line: ProjectCostLedgerLine) => {
                  if (line.business_date_status === "ok" && line.business_date) {
                    return line.business_date;
                  }
                  return (
                    <StatusBadge
                      label={
                        line.business_date_status === "invalid"
                          ? "业务日期不可解析"
                          : "业务日期不可用"
                      }
                      tone="danger"
                    />
                  );
                },
              },
              {
                key: "source",
                header: "来源编号 / 名称",
                render: (line: ProjectCostLedgerLine) => (
                  <span className="flex flex-col text-xs">
                    <span>{line.source_code || "—"}</span>
                    <span className="text-muted-foreground">{line.source_name || "—"}</span>
                  </span>
                ),
              },
              {
                key: "amount",
                header: "金额",
                align: "right",
                render: (line) => money(line.amount),
              },
              {
                key: "allocation",
                header: "WBS 归属",
                render: (line: ProjectCostLedgerLine) =>
                  line.allocation_status === "allocated" ? (
                    <span className="flex flex-col text-xs">
                      <span>{line.wbs_task_code}</span>
                      <span className="text-muted-foreground">{line.wbs_task_name}</span>
                    </span>
                  ) : (
                    <StatusBadge label={line.allocation_status_label || "未分配"} tone="warning" />
                  ),
              },
              {
                key: "valid_status",
                header: "有效状态",
                render: (line: ProjectCostLedgerLine) => (
                  <span className="flex flex-col text-xs">
                    <StatusBadge
                      label={line.valid_status_label}
                      tone={validStatusTone(line.valid_status)}
                    />
                    {!line.counted ? (
                      <span className="text-muted-foreground">不计入有效成本</span>
                    ) : null}
                  </span>
                ),
              },
              {
                key: "evidence",
                header: "原始来源凭据",
                render: (line: ProjectCostLedgerLine) => (
                  <span className="flex flex-col text-xs text-muted-foreground">
                    <span>{sourceEvidence(line)}</span>
                    <span>{line.source_record_id}</span>
                    {line.note ? <span>{line.note}</span> : null}
                  </span>
                ),
              },
            ]}
          />

          <section
            aria-label="实际成本综合明细台账分页"
            className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs"
          >
            <div className="flex items-center gap-2">
              <span aria-label="当前页码">
                第 {currentPage} / {totalPages} 页
              </span>
              <span aria-label="总记录数">共 {totalLines} 条</span>
              <label className="flex items-center gap-1">
                <span className="text-muted-foreground">每页</span>
                <select
                  aria-label="每页条数"
                  className="rounded border px-2 py-1 text-sm"
                  value={pageSize}
                  onChange={(event) => changePageSize(Number(event.target.value))}
                >
                  {PAGE_SIZE_OPTIONS.map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </select>
                <span className="text-muted-foreground">条</span>
              </label>
            </div>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                aria-label="上一页"
                disabled={!hasPrev}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
              >
                上一页
              </Button>
              <Button
                type="button"
                variant="outline"
                aria-label="下一页"
                disabled={!hasNext}
                onClick={() => setPage((value) => value + 1)}
              >
                下一页
              </Button>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
