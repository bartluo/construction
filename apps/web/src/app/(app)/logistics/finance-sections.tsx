"use client";

import { useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  adjustLogisticsExpense,
  completeLogisticsInspection,
  confirmLogisticsExpense,
  convertInspectionToMaintenance,
  createLogisticsEvaluation,
  createLogisticsExpense,
  createLogisticsInspection,
  scheduleLogisticsInspection,
  updateLogisticsExpense,
  updateLogisticsInspection,
  type LogisticsEvaluation,
  type LogisticsEvaluationSummary,
  type LogisticsExpense,
  type LogisticsExpenseSummary,
  type LogisticsFacility,
  type LogisticsInspection,
  type LogisticsInspectionItem,
  type LogisticsMaintenance,
  type LogisticsOverview,
  type LogisticsTask,
} from "@/lib/api-client";

import {
  currentMonth,
  EXPENSE_CATEGORY_LABELS,
  EXPENSE_STATUS_LABELS,
  EXPENSE_STATUS_TONES,
  formatDateTime,
  formatMoney,
  formatRate,
  INSPECTION_RESULT_LABELS,
  INSPECTION_RESULT_TONES,
  INSPECTION_STATUS_LABELS,
  INSPECTION_STATUS_TONES,
  isoFromDate,
  label,
  MONEY_PATTERN,
  options,
  TASK_STATUS_LABELS,
  today,
} from "./shared";
import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  sectionError,
  StatCard,
  StatusPill,
  type SectionProps,
} from "./types";
import {
  FormError,
  Pagination,
  SelectField,
  TableFilters,
  TextField,
  TextareaField,
} from "./form";
import { actionEvents } from "./shared";

const PAGE_SIZE = 8;

/* ------------------------------ 巡检管理 ------------------------------ */

interface InspectionForm {
  title: string;
  facility_id: string;
  area: string;
  planned_date: string;
  inspector: string;
  item_names: string;
}

const emptyInspectionForm: InspectionForm = {
  title: "",
  facility_id: "",
  area: "",
  planned_date: "",
  inspector: "",
  item_names: "消防通道\n门窗完好\n用电安全",
};

function buildItems(names: string, previous: LogisticsInspectionItem[] = []): LogisticsInspectionItem[] {
  return names
    .split("\n")
    .map((name) => name.trim())
    .filter((name) => name.length > 0)
    .map((name, index) => {
      const existing = previous.find((item) => item.name === name);
      return {
        id: existing?.id ?? `I-${String(index + 1).padStart(2, "0")}`,
        line_no: index + 1,
        name,
        result: existing?.result ?? null,
        problem_description: existing?.problem_description ?? "",
      };
    });
}

export function InspectionsSection({
  projectId,
  inspections,
  facilities,
  saving,
  run,
  loading,
  onRetry,
  error,
}: SectionProps & { inspections: LogisticsInspection[]; facilities: LogisticsFacility[] }) {
  const [form, setForm] = useState<InspectionForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [areaFilter, setAreaFilter] = useState("");
  const [applied, setApplied] = useState({ status: "", area: "" });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsInspection | null>(null);
  const [record, setRecord] = useState<LogisticsInspection | null>(null);
  const [results, setResults] = useState<LogisticsInspectionItem[]>([]);
  const [inspectionDate, setInspectionDate] = useState(today());
  const [recordError, setRecordError] = useState("");
  const [convert, setConvert] = useState<LogisticsInspection | null>(null);
  const [convertFacility, setConvertFacility] = useState("");
  const [convertDescription, setConvertDescription] = useState("");
  const [pendingSchedule, setPendingSchedule] = useState<LogisticsInspection | null>(null);

  const rows = useMemo(
    () =>
      inspections.filter((row) => {
        if (applied.status && row.status !== applied.status) return false;
        if (applied.area && !row.area.toLowerCase().includes(applied.area.toLowerCase())) return false;
        return true;
      }),
    [inspections, applied],
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!form.title.trim()) return setFormError("请填写巡检计划名称");
    if (!form.planned_date) return setFormError("请选择巡检日期");
    const items = buildItems(form.item_names);
    if (items.length === 0) return setFormError("至少填写一个巡检项目");
    const payload = {
      title: form.title.trim(),
      facility_id: form.facility_id || null,
      area: form.area,
      planned_date: form.planned_date,
      inspector: form.inspector,
      items,
    };
    const ok = await run(
      () =>
        editing
          ? updateLogisticsInspection(projectId, editing, payload)
          : createLogisticsInspection(projectId, payload),
      editing ? "巡检计划已更新" : "巡检计划已创建",
    );
    if (ok) {
      setForm(null);
      setEditing(null);
      setFormError("");
    }
  }

  function openRecord(row: LogisticsInspection) {
    setRecord(row);
    setRecordError("");
    setInspectionDate(row.inspection_date ?? row.planned_date ?? today());
    setResults(
      row.items.length > 0
        ? row.items.map((item) => ({ ...item, result: item.result ?? "normal" }))
        : [
            { id: "I-01", line_no: 1, name: "消防通道", result: "normal", problem_description: "" },
          ],
    );
  }

  function updateResult(index: number, patch: Partial<LogisticsInspectionItem>) {
    setResults((items) => items.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  async function submitRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!record) return;
    if (!inspectionDate) return setRecordError("请选择巡检日期");
    if (results.some((item) => item.result !== "normal" && !item.problem_description.trim()))
      return setRecordError("异常或需维修的项目必须填写问题描述");
    const ok = await run(
      () =>
        completeLogisticsInspection(projectId, record.id, {
          inspection_date: inspectionDate,
          items: results,
        }),
      "巡检记录已提交",
    );
    if (ok) {
      setRecord(null);
    }
  }

  async function executeSchedule() {
    if (!pendingSchedule) return;
    const ok = await run(
      () => scheduleLogisticsInspection(projectId, pendingSchedule.id),
      "巡检已排期",
    );
    if (ok) setPendingSchedule(null);
  }

  async function executeConvert() {
    if (!convert) return;
    if (!convertFacility) return;
    if (!convertDescription.trim()) return;
    const ok = await run(
      () =>
        convertInspectionToMaintenance(projectId, convert.id, {
          facility_id: convertFacility,
          issue_description: convertDescription.trim(),
        }),
      "已转为后勤维修任务",
    );
    if (ok) {
      setConvert(null);
      setConvertDescription("");
    }
  }

  function openConvert(row: LogisticsInspection) {
    setConvert(row);
    setConvertFacility(row.facility_id ?? "");
    const problems = row.items
      .filter((item) => item.result !== "normal")
      .map((item) => item.name);
    setConvertDescription(`巡检异常整改：${problems.join("、") || "异常问题"}`);
  }

  const problems = (row: LogisticsInspection) =>
    row.items.filter((item) => item.result === "abnormal" || item.result === "needs_repair");

  return (
    <section aria-label="巡检管理" className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          onClick={() => {
            setForm(emptyInspectionForm);
            setEditing(null);
            setFormError("");
          }}
        >
          新建巡检计划
        </Button>
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ status: statusFilter, area: areaFilter });
          setPage(1);
        }}
        onReset={() => {
          setStatusFilter("");
          setAreaFilter("");
          setApplied({ status: "", area: "" });
          setPage(1);
        }}
      >
        <select
          aria-label="巡检状态筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
        >
          <option value="">全部状态</option>
          {options(INSPECTION_STATUS_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <input
          aria-label="巡检区域筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          placeholder="巡检区域"
          value={areaFilter}
          onChange={(event) => setAreaFilter(event.target.value)}
        />
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <TextField
            label="巡检计划名称"
            required
            value={form.title}
            onChange={(value) => setForm({ ...form, title: value })}
          />
          <SelectField
            label="巡检设施"
            value={form.facility_id}
            placeholder="按区域巡检可不选"
            options={facilities.map((row) => ({ value: row.id, label: `${row.name}（${row.code}）` }))}
            onChange={(value) => setForm({ ...form, facility_id: value })}
          />
          <TextField
            label="巡检区域"
            value={form.area}
            onChange={(value) => setForm({ ...form, area: value })}
          />
          <TextField
            label="巡检日期"
            type="date"
            required
            value={form.planned_date}
            onChange={(value) => setForm({ ...form, planned_date: value })}
          />
          <TextField
            label="巡检责任人"
            value={form.inspector}
            onChange={(value) => setForm({ ...form, inspector: value })}
          />
          <TextareaField
            label="巡检项目"
            value={form.item_names}
            onChange={(value) => setForm({ ...form, item_names: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "保存中…" : "保存巡检计划"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={saving}
              onClick={() => {
                setForm(null);
                setEditing(null);
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载巡检计划…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && inspections.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无巡检计划，创建计划并排期后即可执行巡检。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">巡检编号</th>
              <th className="p-2">计划名称</th>
              <th className="p-2">区域</th>
              <th className="p-2">巡检日期</th>
              <th className="p-2">责任人</th>
              <th className="p-2">状态</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2">{row.title}</td>
                <td className="p-2">{row.area || "—"}</td>
                <td className="p-2">{row.inspection_date ?? row.planned_date}</td>
                <td className="p-2">{row.inspector || "—"}</td>
                <td className="p-2">
                  <StatusPill
                    toneMap={INSPECTION_STATUS_TONES}
                    labelMap={INSPECTION_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                    巡检详情
                  </Button>
                  {row.status === "draft" ? (
                    <>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setEditing(row.id);
                          setFormError("");
                          setForm({
                            title: row.title,
                            facility_id: row.facility_id ?? "",
                            area: row.area,
                            planned_date: row.planned_date,
                            inspector: row.inspector,
                            item_names: row.items.map((item) => item.name).join("\n"),
                          });
                        }}
                      >
                        编辑巡检
                      </Button>
                      <Button type="button" size="sm" onClick={() => setPendingSchedule(row)}>
                        安排排期
                      </Button>
                    </>
                  ) : null}
                  {row.status === "scheduled" ? (
                    <Button type="button" size="sm" onClick={() => openRecord(row)}>
                      登记巡检结果
                    </Button>
                  ) : null}
                  {row.status === "completed" && problems(row).length > 0 ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={!row.facility_id}
                      onClick={() => openConvert(row)}
                    >
                      转维修任务
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`巡检详情：${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="计划名称">{detail.title}</DetailRow>
          <DetailRow label="巡检区域">{detail.area || "—"}</DetailRow>
          <DetailRow label="计划日期">{detail.planned_date}</DetailRow>
          <DetailRow label="巡检日期">{detail.inspection_date ?? "—"}</DetailRow>
          <DetailRow label="巡检责任人">{detail.inspector || "—"}</DetailRow>
          <DetailRow label="当前状态">{label(INSPECTION_STATUS_LABELS, detail.status)}</DetailRow>
          <div className="space-y-1">
            <div className="font-medium">巡检项目</div>
            {detail.items.length === 0 ? <p className="text-sm">暂无巡检项目。</p> : null}
            {detail.items.map((item) => (
              <div key={item.id} className="flex items-center gap-2 text-sm">
                <span className="text-muted-foreground">{item.line_no}.</span>
                <span>{item.name}</span>
                {item.result ? (
                  <StatusPill
                    toneMap={INSPECTION_RESULT_TONES}
                    labelMap={INSPECTION_RESULT_LABELS}
                    status={item.result}
                  />
                ) : (
                  <span className="text-xs text-muted-foreground">未检查</span>
                )}
                {item.problem_description ? (
                  <span className="text-xs text-red-600">{item.problem_description}</span>
                ) : null}
              </div>
            ))}
          </div>
          {detail.converted_maintenance_ids.length > 0 ? (
            <DetailRow label="已转维修">{detail.converted_maintenance_ids.length} 张</DetailRow>
          ) : null}
        </DetailPanel>
      ) : null}

      {record ? (
        <form
          onSubmit={submitRecord}
          role="region"
          aria-label={`巡检登记：${record.code}`}
          className="space-y-3 rounded-lg border p-4"
        >
          <h3 className="font-medium">巡检结果登记：{record.code}</h3>
          <TextField label="巡检日期" type="date" required value={inspectionDate} onChange={setInspectionDate} />
          {results.map((item, index) => (
            <div key={item.id} className="grid gap-2 rounded border p-2 sm:grid-cols-3">
              <div className="text-sm font-medium">{item.name}</div>
              <SelectField
                label={`${item.name} 检查结果`}
                value={item.result ?? "normal"}
                options={options(INSPECTION_RESULT_LABELS)}
                onChange={(value) => updateResult(index, { result: value })}
              />
              <TextField
                label={`${item.name} 问题描述`}
                value={item.problem_description}
                onChange={(value) => updateResult(index, { problem_description: value })}
              />
            </div>
          ))}
          <FormError message={recordError} />
          <div className="flex gap-2">
            <Button type="submit" disabled={saving}>
              {saving ? "提交中…" : "提交巡检记录"}
            </Button>
            <Button type="button" variant="outline" disabled={saving} onClick={() => setRecord(null)}>
              取消
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">巡检记录提交后不可覆盖或删除，异常项可转维修任务。</p>
        </form>
      ) : null}

      <ConfirmDialog
        open={pendingSchedule !== null}
        title={pendingSchedule ? `确认安排巡检「${pendingSchedule.title}」排期？` : ""}
        description="排期后可登记巡检结果。"
        confirmText="确认排期"
        isConfirming={saving}
        onConfirm={() => void executeSchedule()}
        onCancel={() => setPendingSchedule(null)}
      />

      <ConfirmDialog
        open={convert !== null}
        title={convert ? `将巡检「${convert.code}」的异常转为维修任务？` : ""}
        description="系统会创建一张后勤维修单并关联该巡检记录。"
        confirmText="转维修任务"
        isConfirming={saving}
        onConfirm={() => void executeConvert()}
        onCancel={() => setConvert(null)}
      >
        <div className="space-y-2">
          <SelectField
            label="维修设施"
            required
            value={convertFacility}
            placeholder="请选择设施"
            options={facilities.map((row) => ({ value: row.id, label: `${row.name}（${row.code}）` }))}
            onChange={setConvertFacility}
          />
          <TextareaField label="维修描述" required value={convertDescription} onChange={setConvertDescription} />
        </div>
      </ConfirmDialog>
    </section>
  );
}

/* ------------------------------ 后勤费用 ------------------------------ */

interface ExpenseForm {
  category: string;
  amount: string;
  occurred_on: string;
  supplier: string;
  description: string;
  facility_id: string;
  department: string;
  operator: string;
}

type ExpensePending =
  | { kind: "confirm" | "edit"; row: LogisticsExpense }
  | { kind: "adjust"; row: LogisticsExpense };

export function ExpensesSection({
  projectId,
  expenses,
  expenseSummary,
  facilities,
  saving,
  run,
  loading,
  onRetry,
  error,
}: SectionProps & {
  expenses: LogisticsExpense[];
  expenseSummary: LogisticsExpenseSummary | null;
  facilities: LogisticsFacility[];
}) {
  const [form, setForm] = useState<ExpenseForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [monthFilter, setMonthFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [applied, setApplied] = useState({ month: "", category: "", department: "" });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsExpense | null>(null);
  const [pending, setPending] = useState<ExpensePending | null>(null);
  const [adjustAmount, setAdjustAmount] = useState("");
  const [adjustReason, setAdjustReason] = useState("");
  const [adjustDate, setAdjustDate] = useState(today());

  const rows = useMemo(
    () =>
      expenses.filter((row) => {
        if (applied.month && !row.occurred_on.startsWith(applied.month)) return false;
        if (applied.category && row.category !== applied.category) return false;
        if (applied.department && !row.department.includes(applied.department)) return false;
        return true;
      }),
    [expenses, applied],
  );

  const summary = expenseSummary;
  const monthTotal = useMemo(() => {
    if (!summary) return "0.00";
    const month = applied.month || currentMonth();
    const found = summary.by_month.find((item) => item.month === month);
    return found ? found.amount : "0.00";
  }, [summary, applied.month]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!MONEY_PATTERN.test(form.amount)) return setFormError("金额需为数字，最多两位小数");
    if (!form.occurred_on) return setFormError("请选择发生日期");
    const payload = {
      category: form.category,
      amount: form.amount,
      occurred_on: form.occurred_on,
      supplier: form.supplier,
      description: form.description,
      facility_id: form.facility_id || null,
      department: form.department,
      operator: form.operator,
    };
    const ok = await run(
      () =>
        editing
          ? updateLogisticsExpense(projectId, editing, payload)
          : createLogisticsExpense(projectId, payload),
      editing ? "后勤费用已更新" : "后勤费用草稿已保存",
    );
    if (ok) {
      setForm(null);
      setEditing(null);
    }
  }

  async function executePending() {
    if (!pending) return;
    if (pending.kind === "adjust") {
      if (!MONEY_PATTERN.test(adjustAmount)) return;
      if (!adjustReason.trim() || !adjustDate) return;
      const ok = await run(
        () =>
          adjustLogisticsExpense(projectId, pending.row.id, {
            amount: adjustAmount,
            reason: adjustReason.trim(),
            occurred_on: adjustDate,
          }),
        "已生成费用调整记录",
      );
      if (ok) {
        setPending(null);
        setDetail(null);
        setAdjustAmount("");
        setAdjustReason("");
      }
      return;
    }
    const ok = await run(
      () => confirmLogisticsExpense(projectId, pending.row.id),
      "后勤费用已确认",
    );
    if (ok) {
      setPending(null);
      setDetail(null);
    }
  }

  return (
    <section aria-label="后勤费用" className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="筛选月份费用" value={formatMoney(monthTotal)} />
        <StatCard label="累计费用（已确认）" value={formatMoney(summary?.total_amount)} />
        <StatCard label="费用单据数" value={String(summary?.total_count ?? 0)} />
      </div>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          onClick={() => {
            setForm({
              category: "water",
              amount: "",
              occurred_on: today(),
              supplier: "",
              description: "",
              facility_id: "",
              department: "",
              operator: "",
            });
            setEditing(null);
            setFormError("");
          }}
        >
          新增费用草稿
        </Button>
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ month: monthFilter, category: categoryFilter, department: departmentFilter });
          setPage(1);
        }}
        onReset={() => {
          setMonthFilter("");
          setCategoryFilter("");
          setDepartmentFilter("");
          setApplied({ month: "", category: "", department: "" });
          setPage(1);
        }}
      >
        <input
          aria-label="费用月份筛选"
          type="month"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={monthFilter}
          onChange={(event) => setMonthFilter(event.target.value)}
        />
        <select
          aria-label="费用类型筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={categoryFilter}
          onChange={(event) => setCategoryFilter(event.target.value)}
        >
          <option value="">全部费用类型</option>
          {options(EXPENSE_CATEGORY_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <input
          aria-label="费用部门筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          placeholder="部门"
          value={departmentFilter}
          onChange={(event) => setDepartmentFilter(event.target.value)}
        />
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <SelectField
            label="费用分类"
            required
            value={form.category}
            options={options(EXPENSE_CATEGORY_LABELS)}
            onChange={(value) => setForm({ ...form, category: value })}
          />
          <TextField
            label="费用金额"
            required
            value={form.amount}
            onChange={(value) => setForm({ ...form, amount: value })}
            hint="使用 Decimal 计算，最多两位小数"
          />
          <TextField
            label="发生日期"
            type="date"
            required
            value={form.occurred_on}
            onChange={(value) => setForm({ ...form, occurred_on: value })}
          />
          <TextField
            label="供应方"
            value={form.supplier}
            onChange={(value) => setForm({ ...form, supplier: value })}
          />
          <SelectField
            label="关联设施"
            value={form.facility_id}
            placeholder="可不关联"
            options={facilities.map((row) => ({ value: row.id, label: `${row.name}（${row.code}）` }))}
            onChange={(value) => setForm({ ...form, facility_id: value })}
          />
          <TextField
            label="费用部门"
            value={form.department}
            onChange={(value) => setForm({ ...form, department: value })}
          />
          <TextField
            label="经办人"
            value={form.operator}
            onChange={(value) => setForm({ ...form, operator: value })}
          />
          <TextareaField
            label="费用说明"
            value={form.description}
            onChange={(value) => setForm({ ...form, description: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "保存中…" : "保存费用草稿"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={saving}
              onClick={() => {
                setForm(null);
                setEditing(null);
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载后勤费用…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && expenses.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无后勤费用记录，可新增草稿后确认。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">费用编号</th>
              <th className="p-2">分类</th>
              <th className="p-2">金额</th>
              <th className="p-2">发生日期</th>
              <th className="p-2">供应方</th>
              <th className="p-2">部门</th>
              <th className="p-2">状态</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2">{label(EXPENSE_CATEGORY_LABELS, row.category)}</td>
                <td className="p-2">{formatMoney(row.amount)}</td>
                <td className="p-2">{row.occurred_on}</td>
                <td className="p-2">{row.supplier || "—"}</td>
                <td className="p-2">{row.department || "—"}</td>
                <td className="p-2">
                  <StatusPill
                    toneMap={EXPENSE_STATUS_TONES}
                    labelMap={EXPENSE_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                    费用详情
                  </Button>
                  {row.status === "draft" ? (
                    <>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setEditing(row.id);
                          setFormError("");
                          setForm({
                            category: row.category,
                            amount: row.amount,
                            occurred_on: row.occurred_on,
                            supplier: row.supplier,
                            description: row.description,
                            facility_id: row.facility_id ?? "",
                            department: row.department,
                            operator: row.operator,
                          });
                        }}
                      >
                        编辑草稿
                      </Button>
                      <Button type="button" size="sm" onClick={() => setPending({ kind: "confirm", row })}>
                        确认费用
                      </Button>
                    </>
                  ) : null}
                  {row.status === "confirmed" && row.adjustment_of_id === null ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setAdjustAmount("");
                        setAdjustReason("");
                        setAdjustDate(row.occurred_on);
                        setPending({ kind: "adjust", row });
                      }}
                    >
                      新增调整
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {summary && summary.by_category.length > 0 ? (
        <div className="rounded-lg border p-3 text-sm">
          <div className="font-medium">按费用类型统计（后端计算）</div>
          {summary.by_category.map((item) => (
            <div key={item.category} className="flex justify-between">
              <span>{label(EXPENSE_CATEGORY_LABELS, item.category)}</span>
              <span>
                {formatMoney(item.amount)} · {item.count} 笔
              </span>
            </div>
          ))}
        </div>
      ) : null}

      {detail ? (
        <DetailPanel title={`费用详情：${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="费用分类">{label(EXPENSE_CATEGORY_LABELS, detail.category)}</DetailRow>
          <DetailRow label="金额">{formatMoney(detail.amount)}</DetailRow>
          <DetailRow label="发生日期">{detail.occurred_on}</DetailRow>
          <DetailRow label="供应方">{detail.supplier || "—"}</DetailRow>
          <DetailRow label="费用说明">{detail.description || "—"}</DetailRow>
          <DetailRow label="费用部门">{detail.department || "—"}</DetailRow>
          <DetailRow label="经办人">{detail.operator || "—"}</DetailRow>
          <DetailRow label="确认时间">{formatDateTime(detail.confirmed_at)}</DetailRow>
          {detail.adjustment_of_id ? (
            <DetailRow label="调整原单">{detail.adjustment_of_id}</DetailRow>
          ) : null}
          {detail.adjustment_reason ? (
            <DetailRow label="调整原因">{detail.adjustment_reason}</DetailRow>
          ) : null}
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={
          pending
            ? pending.kind === "confirm"
              ? `确认费用「${pending.row.code}」？确认后不可直接覆盖，只能通过调整记录纠错。`
              : `为费用「${pending.row.code}」新增调整记录`
            : ""
        }
        confirmText={pending?.kind === "confirm" ? "确认费用" : "提交调整"}
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      >
        {pending?.kind === "adjust" ? (
          <div className="space-y-2">
            <TextField
              label="调整金额"
              required
              value={adjustAmount}
              onChange={setAdjustAmount}
              hint="负数表示冲减，例如 -34.57"
            />
            <TextField label="调整日期" type="date" required value={adjustDate} onChange={setAdjustDate} />
            <TextareaField label="调整原因" required value={adjustReason} onChange={setAdjustReason} />
            {!MONEY_PATTERN.test(adjustAmount) || !adjustReason.trim() || !adjustDate ? (
              <p className="text-xs text-red-600">请填写合法金额、调整日期与原因</p>
            ) : null}
          </div>
        ) : null}
      </ConfirmDialog>
    </section>
  );
}

/* ------------------------------ 服务评价 ------------------------------ */

interface EvaluationForm {
  task_id: string;
  evaluator: string;
  score: string;
  content: string;
  evaluated_date: string;
}

export function EvaluationsSection({
  projectId,
  evaluations,
  evaluationSummary,
  tasks,
  saving,
  run,
  loading,
  onRetry,
  error,
}: SectionProps & {
  evaluations: LogisticsEvaluation[];
  evaluationSummary: LogisticsEvaluationSummary | null;
  tasks: LogisticsTask[];
}) {
  const evaluable = tasks.filter((row) => row.status === "completed");
  const [form, setForm] = useState<EvaluationForm | null>(null);
  const [formError, setFormError] = useState("");
  const [pending, setPending] = useState<EvaluationForm | null>(null);
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsEvaluation | null>(null);

  const evaluatedTaskIds = new Set(evaluations.map((row) => row.task_id));
  const available = evaluable.filter((row) => !evaluatedTaskIds.has(row.id));

  function validate(target: EvaluationForm): string {
    if (!target.task_id) return "请选择已完成的任务";
    const score = Number(target.score);
    if (!Number.isInteger(score) || score < 1 || score > 5) return "评分需为 1-5 的整数";
    if (!target.evaluated_date) return "请选择评价日期";
    if (evaluatedTaskIds.has(target.task_id)) return "该任务已提交过有效评价";
    return "";
  }

  async function executePending() {
    if (!pending) return;
    const ok = await run(
      () =>
        createLogisticsEvaluation(projectId, {
          task_id: pending.task_id,
          evaluator: pending.evaluator,
          score: Number(pending.score),
          content: pending.content,
          evaluated_at: isoFromDate(pending.evaluated_date),
        }),
      "服务评价已提交",
    );
    if (ok) {
      setPending(null);
      setForm(null);
    }
  }

  return (
    <section aria-label="服务评价" className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="评价数量" value={String(evaluationSummary?.count ?? 0)} />
        <StatCard label="平均评分" value={evaluationSummary?.average_score ?? "—"} />
        <StatCard
          label="5 星评价"
          value={String(evaluationSummary?.distribution["5"] ?? 0)}
        />
      </div>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          disabled={available.length === 0}
          onClick={() => {
            setForm({ task_id: "", evaluator: "", score: "5", content: "", evaluated_date: today() });
            setFormError("");
          }}
        >
          提交服务评价
        </Button>
        {available.length === 0 ? (
          <span className="self-center text-xs text-muted-foreground">
            暂无可评价的已完成任务
          </span>
        ) : null}
      </div>

      {form ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const message = validate(form);
            if (message) return setFormError(message);
            setPending(form);
          }}
          className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2"
        >
          <SelectField
            label="评价任务"
            required
            value={form.task_id}
            placeholder="请选择已完成任务"
            options={available.map((row) => ({ value: row.id, label: `${row.code} · ${row.title || row.request_code}` }))}
            onChange={(value) => setForm({ ...form, task_id: value })}
          />
          <TextField
            label="评价人"
            value={form.evaluator}
            onChange={(value) => setForm({ ...form, evaluator: value })}
          />
          <SelectField
            label="评分"
            required
            value={form.score}
            options={[1, 2, 3, 4, 5].map((score) => ({ value: String(score), label: `${score} 星` }))}
            onChange={(value) => setForm({ ...form, score: value })}
          />
          <TextField
            label="评价日期"
            type="date"
            required
            value={form.evaluated_date}
            onChange={(value) => setForm({ ...form, evaluated_date: value })}
          />
          <TextareaField
            label="评价内容"
            value={form.content}
            onChange={(value) => setForm({ ...form, content: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              提交评价
            </Button>
            <Button type="button" variant="outline" disabled={saving} onClick={() => setForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载服务评价…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && evaluations.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无服务评价。
        </p>
      ) : null}

      {evaluations.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">评价编号</th>
              <th className="p-2">任务</th>
              <th className="p-2">评价人</th>
              <th className="p-2">评分</th>
              <th className="p-2">评价时间</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {evaluations.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((row) => {
              const task = tasks.find((item) => item.id === row.task_id);
              return (
                <tr key={row.id} className="border-t">
                  <td className="p-2 font-mono text-xs">{row.code}</td>
                  <td className="p-2 font-mono text-xs">{task?.code ?? row.task_id}</td>
                  <td className="p-2">{row.evaluator || "—"}</td>
                  <td className="p-2">{row.score} 星</td>
                  <td className="p-2">{formatDateTime(row.evaluated_at)}</td>
                  <td className="p-2">
                    <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                      评价详情
                    </Button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : null}

      <Pagination total={evaluations.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`评价详情：${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="评价人">{detail.evaluator || "—"}</DetailRow>
          <DetailRow label="评分">{detail.score} 星</DetailRow>
          <DetailRow label="评价内容">{detail.content || "—"}</DetailRow>
          <DetailRow label="评价时间">{formatDateTime(detail.evaluated_at)}</DetailRow>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title="确认提交服务评价？同一任务只能提交一次有效评价。"
        confirmText="提交评价"
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

/* ------------------------------ 后勤统计 ------------------------------ */

export function StatisticsSection({
  overview,
  expenseSummary,
  evaluationSummary,
  inspections,
  maintenances,
  tasks,
  loading,
  onRetry,
  error,
}: {
  overview: LogisticsOverview | null;
  expenseSummary: LogisticsExpenseSummary | null;
  evaluationSummary: LogisticsEvaluationSummary | null;
  inspections: LogisticsInspection[];
  maintenances: LogisticsMaintenance[];
  tasks: LogisticsTask[];
  loading: boolean;
  onRetry: () => void;
  error?: unknown;
}) {
  const [month, setMonth] = useState(currentMonth());

  if (loading) return <p role="status">正在加载后勤统计…</p>;
  if (error) return sectionError(error, onRetry);
  if (!overview) return <p role="status">暂无统计数据。</p>;

  const abnormalItems = inspections.flatMap((row) =>
    row.items
      .filter((item) => item.result === "abnormal" || item.result === "needs_repair")
      .map((item) => ({ inspection: row, item })),
  );
  const monthSummary = expenseSummary?.by_month.find((item) => item.month === month);

  return (
    <section aria-label="后勤统计" className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="维修完成率" value={formatRate(overview.maintenance_completion_rate)} />
        <StatCard label="巡检完成率" value={formatRate(overview.inspection_completion_rate)} />
        <StatCard label="巡检异常项" value={String(overview.inspection_abnormal_count)} />
        <StatCard label="平均服务评分" value={overview.evaluation_average_score} />
      </div>

      <div className="space-y-2 rounded-lg border p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium">按月费用统计</span>
          <input
            aria-label="统计月份"
            type="month"
            className="h-9 rounded-md border bg-background px-3 text-sm"
            value={month}
            onChange={(event) => setMonth(event.target.value)}
          />
          <span className="text-sm text-muted-foreground">
            本月合计 {formatMoney(monthSummary?.amount ?? "0.00")} · {monthSummary?.count ?? 0} 笔
          </span>
        </div>
        {expenseSummary && expenseSummary.by_month.length > 0 ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-muted-foreground">
                <th className="p-2">月份</th>
                <th className="p-2">费用金额</th>
                <th className="p-2">单据数</th>
              </tr>
            </thead>
            <tbody>
              {expenseSummary.by_month.map((item) => (
                <tr key={item.month} className="border-t">
                  <td className="p-2">{item.month}</td>
                  <td className="p-2">{formatMoney(item.amount)}</td>
                  <td className="p-2">{item.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="text-sm text-muted-foreground">暂无费用数据。</p>
        )}
      </div>

      <div className="space-y-2 rounded-lg border p-3">
        <div className="text-sm font-medium">维修完成情况</div>
        <p className="text-sm">
          维修单 {overview.maintenance_total} 张，已完工/验收 {overview.maintenance_completed} 张，
          进行中 {maintenances.filter((row) => row.status === "processing").length} 张。
        </p>
      </div>

      <div className="space-y-2 rounded-lg border p-3">
        <div className="text-sm font-medium">巡检异常问题</div>
        {abnormalItems.length === 0 ? (
          <p className="text-sm text-muted-foreground">暂无异常巡检问题。</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-muted-foreground">
                <th className="p-2">巡检编号</th>
                <th className="p-2">巡检项目</th>
                <th className="p-2">结果</th>
                <th className="p-2">问题描述</th>
              </tr>
            </thead>
            <tbody>
              {abnormalItems.map(({ inspection, item }) => (
                <tr key={`${inspection.id}-${item.id}`} className="border-t">
                  <td className="p-2 font-mono text-xs">{inspection.code}</td>
                  <td className="p-2">{item.name}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={INSPECTION_RESULT_TONES}
                      labelMap={INSPECTION_RESULT_LABELS}
                      status={item.result ?? undefined}
                    />
                  </td>
                  <td className="p-2">{item.problem_description || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="space-y-2 rounded-lg border p-3">
        <div className="text-sm font-medium">任务状态汇总</div>
        <div className="flex flex-wrap gap-3 text-sm">
          {Object.entries(TASK_STATUS_LABELS).map(([status, text]) => (
            <span key={status}>
              {text}：{tasks.filter((row) => row.status === status).length}
            </span>
          ))}
        </div>
      </div>

      {evaluationSummary ? (
        <div className="space-y-2 rounded-lg border p-3">
          <div className="text-sm font-medium">服务评价分布</div>
          <EventTimeline
            events={Object.entries(evaluationSummary.distribution).map(([score, count]) => ({
              key: score,
              action: `${score} 星`,
              note: `${count} 条`,
            }))}
          />
        </div>
      ) : null}
    </section>
  );
}
