"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import { MaterialCostPanel } from "./material-cost-panel";
import { LaborCostPanel } from "./labor-cost-panel";
import { LaborAllocationPanel } from "./labor-allocation-panel";
import { WbsLaborCostPanel } from "./wbs-labor-cost-panel";
import { ActualCostTreePanel } from "./actual-cost-tree-panel";
import { BudgetComparisonPanel } from "./budget-comparison-panel";
import { ActualCostAlertPanel } from "./actual-cost-alert-panel";
import { ActualCostTrendPanel } from "./actual-cost-trend-panel";
import { ActualCostComparisonPanel } from "./actual-cost-comparison-panel";
import { ActualCostReportPanel } from "./actual-cost-report-panel";
import {
  ApiClientError,
  cancelCostExpense,
  confirmCostExpense,
  correctCostExpense,
  createCostBudget,
  createCostContract,
  createCostContractChange,
  createCostExpense,
  createCostSubject,
  describeApiError,
  getCostAlerts,
  getCostAnalysis,
  getCostSummary,
  listCostBudgets,
  listCostContractChanges,
  listCostContracts,
  listCostExpenses,
  listCostSubjects,
  listProjects,
  seedDefaultCostSubjects,
  updateCostBudget,
  updateCostSubject,
  type BudgetStatus,
  type CostAlertReport,
  type CostAnalysis,
  type CostBudget,
  type CostBudgetInput,
  type CostContract,
  type CostContractChange,
  type CostContractInput,
  type CostExpense,
  type CostExpenseFilters,
  type CostSubject,
  type CostSubjectNode,
  type CostSubjectInput,
  type CostSummary,
  type ExpenseStatus,
  type Project,
  type SubjectType,
} from "@/lib/api-client";

const fieldClass = "rounded border bg-background px-3 py-2 text-sm";

export const BUDGET_STATUS_LABELS: Record<BudgetStatus, string> = {
  draft: "草稿",
  approved: "已批准",
  closed: "已关闭",
};

export const EXPENSE_STATUS_LABELS: Record<ExpenseStatus, string> = {
  draft: "草稿",
  confirmed: "已确认",
  cancelled: "已取消",
};

export const SUBJECT_TYPE_LABELS: Record<SubjectType, string> = {
  labor: "人工费",
  material: "材料费",
  machine: "机械使用费",
  subcontract: "专业分包费",
  labor_service: "劳务分包费",
  measure: "措施费",
  overhead: "管理费",
  other: "其他费用",
};

const EXPENSE_STATUS_TONES: Record<ExpenseStatus, StatusTone> = {
  draft: "neutral",
  confirmed: "success",
  cancelled: "warning",
};
const BUDGET_STATUS_TONES: Record<BudgetStatus, StatusTone> = {
  draft: "neutral",
  approved: "success",
  closed: "info",
};

/** 后端返回精确 Decimal 字符串；展示统一保留两位小数，不在此处做累计运算。 */
export function formatMoney(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0.00";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function formatPercent(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0.00%";
  return `${formatMoney(value)}%`;
}

interface SubjectRow {
  subject: CostSubject;
  depth: number;
}

/** 把后端科目树展开为带缩进的表格行，保持后端层级顺序。 */
export function flattenSubjectTree(nodes: readonly CostSubjectNode[]): SubjectRow[] {
  const rows: SubjectRow[] = [];
  const walk = (items: readonly CostSubjectNode[], depth: number) => {
    for (const node of items) {
      rows.push({ subject: node, depth });
      walk(node.children, depth + 1);
    }
  };
  walk(nodes, 0);
  return rows;
}

function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
      {hint ? <div className="text-xs text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

const blankBudget: CostBudgetInput = {
  name: "",
  code: "",
  total_amount: "",
  currency: "CNY",
  compiled_on: "",
  description: "",
  status: "draft",
};

const blankSubject: CostSubjectInput = {
  code: "",
  name: "",
  subject_type: "other",
  parent_id: null,
  description: "",
  is_active: true,
  budget_amount: "0.00",
};

const blankContract: CostContractInput = {
  code: "",
  name: "",
  contract_type: "",
  counterparty: "",
  original_amount: "",
  signed_on: "",
  status: "draft",
  note: "",
};

const blankExpense = {
  subject_id: "",
  contract_id: "",
  name: "",
  amount: "",
  spent_on: "",
  payee: "",
  handler: "",
  description: "",
};

const AMOUNT_PATTERN = /^\d+(\.\d{1,2})?$/;

export function CostWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [summary, setSummary] = useState<CostSummary | null>(null);
  const [summaryError, setSummaryError] = useState<unknown>(null);
  const [analysis, setAnalysis] = useState<CostAnalysis | null>(null);
  const [analysisError, setAnalysisError] = useState<unknown>(null);
  const [alerts, setAlerts] = useState<CostAlertReport | null>(null);
  const [alertsError, setAlertsError] = useState<unknown>(null);

  const [budgets, setBudgets] = useState<CostBudget[]>([]);
  const [budgetsError, setBudgetsError] = useState<unknown>(null);
  const [budgetsLoading, setBudgetsLoading] = useState(false);

  const [subjectTree, setSubjectTree] = useState<CostSubjectNode[]>([]);
  const [subjectsError, setSubjectsError] = useState<unknown>(null);
  const [subjectsLoading, setSubjectsLoading] = useState(false);

  const [contracts, setContracts] = useState<CostContract[]>([]);
  const [contractsError, setContractsError] = useState<unknown>(null);
  const [contractsLoading, setContractsLoading] = useState(false);
  const [selectedContract, setSelectedContract] = useState<string>("");
  const [changes, setChanges] = useState<CostContractChange[]>([]);
  const [changesError, setChangesError] = useState<unknown>(null);

  const [expenses, setExpenses] = useState<CostExpense[]>([]);
  const [expensesError, setExpensesError] = useState<unknown>(null);
  const [expensesLoading, setExpensesLoading] = useState(false);
  const [filters, setFilters] = useState<CostExpenseFilters>({});

  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

  const [budgetForm, setBudgetForm] = useState<CostBudgetInput | null>(null);
  const [editingBudget, setEditingBudget] = useState<string | null>(null);
  /** 项目预算币种：已有预算取第一条，未编预算时由后端默认 CNY，这里取不到则为空。 */
  const projectCurrency = budgets[0]?.currency ?? summary?.currency ?? null;
  const [subjectForm, setSubjectForm] = useState<CostSubjectInput | null>(null);
  const [contractForm, setContractForm] = useState<CostContractInput | null>(null);
  const [changeForm, setChangeForm] = useState({ amount: "", changed_on: "", description: "" });
  const [expenseForm, setExpenseForm] = useState<typeof blankExpense | null>(null);
  const [correction, setCorrection] = useState<{
    expense: CostExpense;
    corrected_amount: string;
    reason: string;
  } | null>(null);
  const [pendingConfirmExpense, setPendingConfirmExpense] = useState<CostExpense | null>(null);
  const [pendingCancelExpense, setPendingCancelExpense] = useState<CostExpense | null>(null);

  useEffect(() => {
    let current = true;
    setProjectsLoading(true);
    setProjectsError(null);
    listProjects({ page: 1, limit: 100 })
      .then((result) => {
        if (!current) return;
        setProjects(result.data);
        setProjectId((value) => value || result.data[0]?.id || "");
      })
      .catch((cause: unknown) => {
        if (current) setProjectsError(cause);
      })
      .finally(() => {
        if (current) setProjectsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectRefresh]);

  useEffect(() => {
    if (!projectId) {
      setSummary(null);
      setAnalysis(null);
      setAlerts(null);
      setBudgets([]);
      setSubjectTree([]);
      setContracts([]);
      setExpenses([]);
      return;
    }
    let current = true;
    setSummaryError(null);
    setAnalysisError(null);
    setAlertsError(null);
    getCostSummary(projectId)
      .then((result) => {
        if (current) setSummary(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setSummaryError(cause);
      });
    getCostAnalysis(projectId)
      .then((result) => {
        if (current) setAnalysis(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setAnalysisError(cause);
      });
    getCostAlerts(projectId)
      .then((result) => {
        if (current) setAlerts(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setAlertsError(cause);
      });

    setBudgetsLoading(true);
    setBudgetsError(null);
    listCostBudgets(projectId)
      .then((result) => {
        if (current) setBudgets(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setBudgetsError(cause);
      })
      .finally(() => {
        if (current) setBudgetsLoading(false);
      });

    setSubjectsLoading(true);
    setSubjectsError(null);
    listCostSubjects(projectId)
      .then((result) => {
        if (current) setSubjectTree(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setSubjectsError(cause);
      })
      .finally(() => {
        if (current) setSubjectsLoading(false);
      });

    setContractsLoading(true);
    setContractsError(null);
    listCostContracts(projectId)
      .then((result) => {
        if (current) setContracts(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setContractsError(cause);
      })
      .finally(() => {
        if (current) setContractsLoading(false);
      });

    return () => {
      current = false;
    };
  }, [projectId, refresh]);

  useEffect(() => {
    if (!projectId) {
      setExpenses([]);
      return;
    }
    let current = true;
    setExpensesLoading(true);
    setExpensesError(null);
    listCostExpenses(projectId, filters)
      .then((result) => {
        if (current) setExpenses(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setExpensesError(cause);
      })
      .finally(() => {
        if (current) setExpensesLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, filters, refresh]);

  useEffect(() => {
    if (!projectId || !selectedContract) {
      setChanges([]);
      return;
    }
    let current = true;
    setChangesError(null);
    listCostContractChanges(projectId, selectedContract)
      .then((result) => {
        if (current) setChanges(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setChangesError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId, selectedContract, refresh]);

  const subjectRows = useMemo(() => flattenSubjectTree(subjectTree), [subjectTree]);
  const flatSubjects = useMemo(
    () => subjectRows.filter((row) => row.subject.is_active).map((row) => row.subject),
    [subjectRows],
  );

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  useEffect(() => {
    function onMaterialCostAllocated(event: Event) {
      const detail = (event as CustomEvent<{ projectId?: string }>).detail;
      if (detail?.projectId === projectId) reload();
    }
    window.addEventListener("material-cost-allocations-updated", onMaterialCostAllocated);
    return () =>
      window.removeEventListener("material-cost-allocations-updated", onMaterialCostAllocated);
  }, [projectId, reload]);

  useEffect(() => {
    function onLaborCostConverted(event: Event) {
      const detail = (event as CustomEvent<{ projectId?: string }>).detail;
      if (detail?.projectId === projectId) reload();
    }
    window.addEventListener("labor-cost-conversions-updated", onLaborCostConverted);
    return () =>
      window.removeEventListener("labor-cost-conversions-updated", onLaborCostConverted);
  }, [projectId, reload]);

  useEffect(() => {
    function onLaborAllocated(event: Event) {
      const detail = (event as CustomEvent<{ projectId?: string }>).detail;
      if (detail?.projectId === projectId) reload();
    }
    window.addEventListener("labor-cost-allocations-updated", onLaborAllocated);
    return () => window.removeEventListener("labor-cost-allocations-updated", onLaborAllocated);
  }, [projectId, reload]);

  async function run(action: () => Promise<unknown>) {
    setSaving(true);
    setActionError(null);
    try {
      await action();
      reload();
    } catch (cause) {
      setActionError(cause);
    } finally {
      setSaving(false);
    }
  }

  function saveBudget(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !budgetForm) return;
    if (!AMOUNT_PATTERN.test(budgetForm.total_amount)) {
      setActionError(new Error("预算总金额必须为非负金额，最多两位小数"));
      return;
    }
    void run(async () => {
      if (editingBudget) {
        await updateCostBudget(projectId, editingBudget, budgetForm);
      } else {
        await createCostBudget(projectId, budgetForm);
      }
      setBudgetForm(null);
      setEditingBudget(null);
      window.dispatchEvent(
        new CustomEvent("budgets-updated", { detail: { projectId } }),
      );
    });
  }

  function saveSubject(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !subjectForm) return;
    if (!AMOUNT_PATTERN.test(subjectForm.budget_amount ?? "0")) {
      setActionError(new Error("科目预算金额必须为非负金额，最多两位小数"));
      return;
    }
    void run(async () => {
      await createCostSubject(projectId, subjectForm);
      setSubjectForm(null);
    });
  }

  function saveContract(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !contractForm) return;
    if (!AMOUNT_PATTERN.test(contractForm.original_amount)) {
      setActionError(new Error("合同原金额必须为非负金额，最多两位小数"));
      return;
    }
    void run(async () => {
      await createCostContract(projectId, contractForm);
      setContractForm(null);
    });
  }

  function saveChange(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !selectedContract) return;
    if (!changeForm.amount || !/^-?\d+(\.\d{1,2})?$/.test(changeForm.amount)) {
      setActionError(new Error("变更金额必须为金额，最多两位小数"));
      return;
    }
    if (!changeForm.changed_on) {
      setActionError(new Error("请填写变更日期"));
      return;
    }
    void run(async () => {
      await createCostContractChange(projectId, selectedContract, {
        amount: changeForm.amount,
        changed_on: changeForm.changed_on,
        description: changeForm.description,
        confirmed: true,
      });
      setChangeForm({ amount: "", changed_on: "", description: "" });
    });
  }

  function saveExpense(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !expenseForm) return;
    if (!AMOUNT_PATTERN.test(expenseForm.amount) || Number(expenseForm.amount) <= 0) {
      setActionError(new Error("支出金额必须大于 0，最多两位小数"));
      return;
    }
    if (!expenseForm.subject_id) {
      setActionError(new Error("请选择成本科目"));
      return;
    }
    if (!expenseForm.spent_on) {
      setActionError(new Error("请填写支出日期"));
      return;
    }
    void run(async () => {
      await createCostExpense(projectId, {
        subject_id: expenseForm.subject_id,
        contract_id: expenseForm.contract_id || null,
        name: expenseForm.name,
        amount: expenseForm.amount,
        spent_on: expenseForm.spent_on,
        payee: expenseForm.payee,
        handler: expenseForm.handler,
        description: expenseForm.description,
      });
      setExpenseForm(null);
    });
  }

  function saveCorrection(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !correction) return;
    if (!AMOUNT_PATTERN.test(correction.corrected_amount) || Number(correction.corrected_amount) <= 0) {
      setActionError(new Error("更正后金额必须大于 0，最多两位小数"));
      return;
    }
    if (!correction.reason.trim()) {
      setActionError(new Error("请填写更正原因"));
      return;
    }
    void run(async () => {
      await correctCostExpense(projectId, correction.expense.id, {
        corrected_amount: correction.corrected_amount,
        reason: correction.reason,
      });
      setCorrection(null);
    });
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="成本管理"
        description="项目成本预算、成本科目、合同金额、实际支出、成本归集与超预算预警"
      />
      <div
        role="note"
        className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950"
      >
        <strong>演示界面 · 临时数据</strong>：预算、科目、合同与支出数据仅保存在服务进程内存中，服务重启后全部丢失，不写入任何数据库。本页面没有真实身份认证或授权，所有金额与统计均以 API 实际响应为准。
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择项目
          <select
            aria-label="选择项目"
            className={`${fieldClass} ml-2`}
            value={projectId}
            disabled={projectsLoading || projectsError !== null}
            onChange={(event) => {
              setProjectId(event.target.value);
              setSelectedContract("");
              setActionError(null);
            }}
          >
            <option value="">请选择项目</option>
            {projects.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}（{item.code}）
              </option>
            ))}
          </select>
        </label>
        <Button type="button" variant="outline" onClick={() => setProjectRefresh((value) => value + 1)}>
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" onClick={reload}>
            刷新成本数据
          </Button>
        ) : null}
      </div>
      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{describeApiError(projectsError).description}{" "}
          <Button type="button" onClick={() => setProjectRefresh((value) => value + 1)}>
            重试
          </Button>
        </p>
      ) : null}
      {!projectsLoading && projectsError === null && projects.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无项目，请先在项目管理中创建项目。</p>
      ) : null}

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          操作失败：
          {actionError instanceof ApiClientError
            ? describeApiError(actionError).description
            : actionError instanceof Error
              ? actionError.message
              : describeApiError(actionError).description}
        </p>
      ) : null}

      {projectId ? (
        <>
          <section aria-label="成本总览" className="space-y-3">
            <h2 className="text-lg font-semibold">成本总览</h2>
            {summaryError !== null ? (
              <p role="alert" className="text-destructive">
                成本总览加载失败：{describeApiError(summaryError).description}{" "}
                <Button type="button" onClick={reload}>
                  重试
                </Button>
              </p>
            ) : null}
            {summary ? (
              <>
                <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
                  <StatCard
                    label={`预算总额（${summary.currency}）`}
                    value={formatMoney(summary.budget_total)}
                    hint={`预算 ${summary.budget_count} 份`}
                  />
                  <StatCard
                    label="合同当前总金额"
                    value={formatMoney(summary.contract_current_total)}
                    hint={`合同 ${summary.contract_count} 份（合同口径，不等于实际支出）`}
                  />
                  <StatCard
                    label="已确认实际支出"
                    value={formatMoney(summary.confirmed_expense_total)}
                    hint={`未确认 ${formatMoney(summary.unconfirmed_expense_total)}`}
                  />
                  <StatCard label="预算余额" value={formatMoney(summary.remaining_budget)} />
                  <StatCard label="预算执行率" value={formatPercent(summary.execution_rate)} />
                </div>
                <p className="text-xs text-muted-foreground">计算口径：{summary.rule}</p>
              </>
            ) : summaryError === null ? (
              <p role="status">正在加载成本总览…</p>
            ) : null}
          </section>

          <section aria-label="成本预警" className="space-y-3">
            <h2 className="text-lg font-semibold">成本预警</h2>
            {alertsError !== null ? (
              <p role="alert" className="text-destructive">
                预警加载失败：{describeApiError(alertsError).description}{" "}
                <Button type="button" onClick={reload}>
                  重试
                </Button>
              </p>
            ) : null}
            {alerts ? (
              alerts.alerts.length === 0 ? (
                <p className="text-sm text-muted-foreground">当前没有预算或合同预警。</p>
              ) : (
                <ul className="space-y-2">
                  {alerts.alerts.map((alert) => (
                    <li
                      key={`${alert.kind}-${alert.target_id ?? alert.scope}`}
                      className="flex items-start gap-2 rounded border p-3 text-sm"
                    >
                      <StatusBadge
                        label={alert.level === "danger" ? "超限" : "提示"}
                        tone={alert.level === "danger" ? "danger" : "warning"}
                      />
                      <span>{alert.message}</span>
                    </li>
                  ))}
                </ul>
              )
            ) : null}
          </section>

          <section aria-label="预算管理" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">预算管理</h2>
              <Button
                type="button"
                onClick={() => {
                  setBudgetForm({ ...blankBudget, currency: projectCurrency ?? blankBudget.currency });
                  setEditingBudget(null);
                }}
              >
                新建预算
              </Button>
            </div>
            <DataTable
              rows={budgets}
              rowKey={(row) => row.id}
              isLoading={budgetsLoading}
              error={budgetsError}
              onRetry={reload}
              emptyTitle="暂无预算"
              emptyDescription="点击“新建预算”登记项目预算"
              columns={[
                { key: "code", header: "预算编号" },
                { key: "name", header: "预算名称" },
                {
                  key: "total_amount",
                  header: "预算总金额",
                  align: "right",
                  render: (row) => formatMoney(row.total_amount),
                },
                { key: "currency", header: "币种" },
                { key: "compiled_on", header: "编制日期" },
                {
                  key: "status",
                  header: "状态",
                  render: (row) => (
                    <StatusBadge
                      label={BUDGET_STATUS_LABELS[row.status]}
                      tone={BUDGET_STATUS_TONES[row.status]}
                    />
                  ),
                },
                {
                  key: "action",
                  header: "操作",
                  render: (row) => (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={saving}
                      onClick={() => {
                        setEditingBudget(row.id);
                        setBudgetForm({
                          name: row.name,
                          code: row.code,
                          total_amount: row.total_amount,
                          currency: row.currency,
                          compiled_on: row.compiled_on,
                          description: row.description,
                          status: row.status,
                        });
                      }}
                    >
                      编辑
                    </Button>
                  ),
                },
              ]}
            />
            {budgetForm ? (
              <form
                onSubmit={saveBudget}
                aria-label="预算表单"
                className="grid max-w-2xl gap-3 rounded border p-4"
              >
                <h3 className="text-lg font-semibold">{editingBudget ? "编辑预算" : "新建预算"}</h3>
                <label>
                  预算编号
                  <input
                    required
                    aria-label="预算编号"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.code}
                    onChange={(event) => setBudgetForm({ ...budgetForm, code: event.target.value })}
                  />
                </label>
                <label>
                  预算名称
                  <input
                    required
                    aria-label="预算名称"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.name}
                    onChange={(event) => setBudgetForm({ ...budgetForm, name: event.target.value })}
                  />
                </label>
                <label>
                  预算总金额
                  <input
                    required
                    aria-label="预算总金额"
                    inputMode="decimal"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.total_amount}
                    onChange={(event) =>
                      setBudgetForm({ ...budgetForm, total_amount: event.target.value })
                    }
                  />
                </label>
                <label>
                  编制日期
                  <input
                    required
                    type="date"
                    aria-label="编制日期"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.compiled_on}
                    onChange={(event) =>
                      setBudgetForm({ ...budgetForm, compiled_on: event.target.value })
                    }
                  />
                </label>
                <label>
                  币种
                  <input
                    required
                    maxLength={8}
                    aria-label="预算币种"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.currency}
                    onChange={(event) =>
                      setBudgetForm({ ...budgetForm, currency: event.target.value.toUpperCase() })
                    }
                  />
                </label>
                <p role="note" className="text-xs text-muted-foreground">
                  同一项目只允许一种预算币种：新建预算必须与现有预算币种一致；项目只有一条预算时可修改币种；系统不做汇率换算。
                  {projectCurrency ? ` 当前项目预算币种：${projectCurrency}。` : ""}
                </p>
                <label>
                  预算状态
                  <select
                    aria-label="预算状态"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.status}
                    onChange={(event) =>
                      setBudgetForm({ ...budgetForm, status: event.target.value as BudgetStatus })
                    }
                  >
                    {(Object.keys(BUDGET_STATUS_LABELS) as BudgetStatus[]).map((value) => (
                      <option key={value} value={value}>
                        {BUDGET_STATUS_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  预算说明
                  <textarea
                    aria-label="预算说明"
                    className={`${fieldClass} ml-2`}
                    value={budgetForm.description}
                    onChange={(event) =>
                      setBudgetForm({ ...budgetForm, description: event.target.value })
                    }
                  />
                </label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>
                    保存预算
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                      setBudgetForm(null);
                      setEditingBudget(null);
                    }}
                  >
                    取消
                  </Button>
                </div>
              </form>
            ) : null}
          </section>

          <section aria-label="成本科目" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">成本科目</h2>
              <Button
                type="button"
                onClick={() => setSubjectForm({ ...blankSubject })}
              >
                新建科目
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={saving}
                onClick={() => void run(() => seedDefaultCostSubjects(projectId))}
              >
                补齐默认科目
              </Button>
            </div>
            <DataTable
              rows={subjectRows}
              rowKey={(row) => row.subject.id}
              isLoading={subjectsLoading}
              error={subjectsError}
              onRetry={reload}
              emptyTitle="暂无成本科目"
              emptyDescription="点击“补齐默认科目”建立 8 类初始科目"
              columns={[
                {
                  key: "name",
                  header: "科目",
                  render: ({ subject, depth }) => (
                    <div style={{ paddingLeft: `${depth * 20}px` }}>
                      <span className="font-mono text-xs text-muted-foreground">{subject.code}</span>{" "}
                      <span className="font-medium">{subject.name}</span>
                    </div>
                  ),
                },
                {
                  key: "type",
                  header: "科目类型",
                  render: ({ subject }) => SUBJECT_TYPE_LABELS[subject.subject_type],
                },
                { key: "level", header: "层级", render: ({ subject }) => `第 ${subject.level} 级` },
                {
                  key: "budget",
                  header: "科目预算",
                  align: "right",
                  render: ({ subject }) => formatMoney(subject.budget_amount),
                },
                {
                  key: "active",
                  header: "启用",
                  render: ({ subject }) => (
                    <StatusBadge
                      label={subject.is_active ? "启用" : "停用"}
                      tone={subject.is_active ? "success" : "neutral"}
                    />
                  ),
                },
                {
                  key: "action",
                  header: "操作",
                  render: ({ subject }) => (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={saving}
                      onClick={() =>
                        void run(() =>
                          updateCostSubject(projectId, subject.id, {
                            is_active: !subject.is_active,
                          }),
                        )
                      }
                    >
                      {subject.is_active ? "停用" : "启用"}
                    </Button>
                  ),
                },
              ]}
            />
            {subjectForm ? (
              <form
                onSubmit={saveSubject}
                aria-label="科目表单"
                className="grid max-w-2xl gap-3 rounded border p-4"
              >
                <h3 className="text-lg font-semibold">新建科目</h3>
                <label>
                  科目编码
                  <input
                    required
                    aria-label="科目编码"
                    className={`${fieldClass} ml-2`}
                    value={subjectForm.code}
                    onChange={(event) =>
                      setSubjectForm({ ...subjectForm, code: event.target.value })
                    }
                  />
                </label>
                <label>
                  科目名称
                  <input
                    required
                    aria-label="科目名称"
                    className={`${fieldClass} ml-2`}
                    value={subjectForm.name}
                    onChange={(event) =>
                      setSubjectForm({ ...subjectForm, name: event.target.value })
                    }
                  />
                </label>
                <label>
                  科目类型
                  <select
                    aria-label="科目类型"
                    className={`${fieldClass} ml-2`}
                    value={subjectForm.subject_type}
                    onChange={(event) =>
                      setSubjectForm({
                        ...subjectForm,
                        subject_type: event.target.value as SubjectType,
                      })
                    }
                  >
                    {(Object.keys(SUBJECT_TYPE_LABELS) as SubjectType[]).map((value) => (
                      <option key={value} value={value}>
                        {SUBJECT_TYPE_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  父级科目
                  <select
                    aria-label="父级科目"
                    className={`${fieldClass} ml-2`}
                    value={subjectForm.parent_id ?? ""}
                    onChange={(event) =>
                      setSubjectForm({ ...subjectForm, parent_id: event.target.value || null })
                    }
                  >
                    <option value="">无（一级科目）</option>
                    {subjectRows.map(({ subject, depth }) => (
                      <option key={subject.id} value={subject.id}>
                        {"　".repeat(depth)}
                        {subject.code} {subject.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  科目预算
                  <input
                    aria-label="科目预算"
                    inputMode="decimal"
                    className={`${fieldClass} ml-2`}
                    value={subjectForm.budget_amount}
                    onChange={(event) =>
                      setSubjectForm({ ...subjectForm, budget_amount: event.target.value })
                    }
                  />
                </label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>
                    保存科目
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setSubjectForm(null)}>
                    取消
                  </Button>
                </div>
              </form>
            ) : null}
          </section>

          <section aria-label="合同管理" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">合同管理</h2>
              <Button type="button" onClick={() => setContractForm({ ...blankContract })}>
                登记合同
              </Button>
            </div>
            <DataTable
              rows={contracts}
              rowKey={(row) => row.id}
              isLoading={contractsLoading}
              error={contractsError}
              onRetry={reload}
              emptyTitle="暂无合同"
              emptyDescription="点击“登记合同”登记项目合同金额"
              columns={[
                { key: "code", header: "合同编号" },
                { key: "name", header: "合同名称" },
                { key: "contract_type", header: "合同类型" },
                {
                  key: "original_amount",
                  header: "合同原金额",
                  align: "right",
                  render: (row) => formatMoney(row.original_amount),
                },
                {
                  key: "confirmed_change_amount",
                  header: "已确认变更",
                  align: "right",
                  render: (row) => formatMoney(row.confirmed_change_amount),
                },
                {
                  key: "current_amount",
                  header: "当前合同金额",
                  align: "right",
                  render: (row) => formatMoney(row.current_amount),
                },
                {
                  key: "action",
                  header: "操作",
                  render: (row) => (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setSelectedContract(row.id)}
                    >
                      查看变更
                    </Button>
                  ),
                },
              ]}
            />
            {contractForm ? (
              <form
                onSubmit={saveContract}
                aria-label="合同表单"
                className="grid max-w-2xl gap-3 rounded border p-4"
              >
                <h3 className="text-lg font-semibold">登记合同</h3>
                <label>
                  合同编号
                  <input
                    required
                    aria-label="合同编号"
                    className={`${fieldClass} ml-2`}
                    value={contractForm.code}
                    onChange={(event) =>
                      setContractForm({ ...contractForm, code: event.target.value })
                    }
                  />
                </label>
                <label>
                  合同名称
                  <input
                    required
                    aria-label="合同名称"
                    className={`${fieldClass} ml-2`}
                    value={contractForm.name}
                    onChange={(event) =>
                      setContractForm({ ...contractForm, name: event.target.value })
                    }
                  />
                </label>
                <label>
                  合同类型
                  <input
                    required
                    aria-label="合同类型"
                    className={`${fieldClass} ml-2`}
                    value={contractForm.contract_type}
                    onChange={(event) =>
                      setContractForm({ ...contractForm, contract_type: event.target.value })
                    }
                  />
                </label>
                <label>
                  合同单位
                  <input
                    aria-label="合同单位"
                    className={`${fieldClass} ml-2`}
                    value={contractForm.counterparty}
                    onChange={(event) =>
                      setContractForm({ ...contractForm, counterparty: event.target.value })
                    }
                  />
                </label>
                <label>
                  合同原金额
                  <input
                    required
                    aria-label="合同原金额"
                    inputMode="decimal"
                    className={`${fieldClass} ml-2`}
                    value={contractForm.original_amount}
                    onChange={(event) =>
                      setContractForm({ ...contractForm, original_amount: event.target.value })
                    }
                  />
                </label>
                <label>
                  签订日期
                  <input
                    required
                    type="date"
                    aria-label="签订日期"
                    className={`${fieldClass} ml-2`}
                    value={contractForm.signed_on}
                    onChange={(event) =>
                      setContractForm({ ...contractForm, signed_on: event.target.value })
                    }
                  />
                </label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>
                    保存合同
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setContractForm(null)}>
                    取消
                  </Button>
                </div>
              </form>
            ) : null}

            {selectedContract ? (
              <div className="space-y-3">
                <h3 className="font-semibold">合同变更记录</h3>
                <DataTable
                  rows={changes}
                  rowKey={(row) => row.id}
                  error={changesError}
                  onRetry={reload}
                  emptyTitle="暂无变更记录"
                  emptyDescription="登记变更后将显示变更前金额、变更金额与变更后金额"
                  columns={[
                    { key: "changed_on", header: "变更日期" },
                    {
                      key: "before_amount",
                      header: "变更前金额",
                      align: "right",
                      render: (row) => formatMoney(row.before_amount),
                    },
                    {
                      key: "change_amount",
                      header: "变更金额",
                      align: "right",
                      render: (row) => formatMoney(row.change_amount),
                    },
                    {
                      key: "after_amount",
                      header: "变更后金额",
                      align: "right",
                      render: (row) => formatMoney(row.after_amount),
                    },
                    {
                      key: "confirmed",
                      header: "是否确认",
                      render: (row) => (
                        <StatusBadge
                          label={row.confirmed ? "已确认" : "未确认（不计入当前金额）"}
                          tone={row.confirmed ? "success" : "neutral"}
                        />
                      ),
                    },
                    { key: "description", header: "变更说明", render: (row) => row.description || "—" },
                  ]}
                />
                <form
                  onSubmit={saveChange}
                  aria-label="合同变更表单"
                  className="grid max-w-2xl gap-3 rounded border p-4"
                >
                  <h4 className="font-semibold">登记合同变更</h4>
                  <label>
                    变更金额
                    <input
                      required
                      aria-label="变更金额"
                      inputMode="decimal"
                      className={`${fieldClass} ml-2`}
                      value={changeForm.amount}
                      onChange={(event) =>
                        setChangeForm({ ...changeForm, amount: event.target.value })
                      }
                    />
                  </label>
                  <label>
                    变更日期
                    <input
                      required
                      type="date"
                      aria-label="变更日期"
                      className={`${fieldClass} ml-2`}
                      value={changeForm.changed_on}
                      onChange={(event) =>
                        setChangeForm({ ...changeForm, changed_on: event.target.value })
                      }
                    />
                  </label>
                  <label>
                    变更说明
                    <input
                      aria-label="变更说明"
                      className={`${fieldClass} ml-2`}
                      value={changeForm.description}
                      onChange={(event) =>
                        setChangeForm({ ...changeForm, description: event.target.value })
                      }
                    />
                  </label>
                  <Button type="submit" disabled={saving} className="w-fit">
                    登记变更
                  </Button>
                </form>
              </div>
            ) : null}
          </section>

          <section aria-label="实际支出" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">实际支出</h2>
              <Button type="button" onClick={() => setExpenseForm({ ...blankExpense })}>
                登记支出
              </Button>
            </div>
            <div className="flex flex-wrap items-end gap-2 text-sm">
              <label>
                状态
                <select
                  aria-label="支出状态筛选"
                  className={`${fieldClass} ml-2`}
                  value={filters.status ?? ""}
                  onChange={(event) =>
                    setFilters({ ...filters, status: event.target.value as ExpenseStatus | "" })
                  }
                >
                  <option value="">全部</option>
                  {(Object.keys(EXPENSE_STATUS_LABELS) as ExpenseStatus[]).map((value) => (
                    <option key={value} value={value}>
                      {EXPENSE_STATUS_LABELS[value]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                科目
                <select
                  aria-label="支出科目筛选"
                  className={`${fieldClass} ml-2`}
                  value={filters.subject_id ?? ""}
                  onChange={(event) =>
                    setFilters({ ...filters, subject_id: event.target.value || undefined })
                  }
                >
                  <option value="">全部</option>
                  {flatSubjects.map((subject) => (
                    <option key={subject.id} value={subject.id}>
                      {subject.code} {subject.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                合同
                <select
                  aria-label="支出合同筛选"
                  className={`${fieldClass} ml-2`}
                  value={filters.contract_id ?? ""}
                  onChange={(event) =>
                    setFilters({ ...filters, contract_id: event.target.value || undefined })
                  }
                >
                  <option value="">全部</option>
                  {contracts.map((contract) => (
                    <option key={contract.id} value={contract.id}>
                      {contract.code} {contract.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                起始日期
                <input
                  type="date"
                  aria-label="支出起始日期"
                  className={`${fieldClass} ml-2`}
                  value={filters.date_from ?? ""}
                  onChange={(event) =>
                    setFilters({ ...filters, date_from: event.target.value || undefined })
                  }
                />
              </label>
              <label>
                结束日期
                <input
                  type="date"
                  aria-label="支出结束日期"
                  className={`${fieldClass} ml-2`}
                  value={filters.date_to ?? ""}
                  onChange={(event) =>
                    setFilters({ ...filters, date_to: event.target.value || undefined })
                  }
                />
              </label>
              <Button type="button" variant="outline" onClick={() => setFilters({})}>
                清除筛选
              </Button>
            </div>
            <DataTable
              rows={expenses}
              rowKey={(row) => row.id}
              isLoading={expensesLoading}
              error={expensesError}
              onRetry={reload}
              emptyTitle="暂无支出记录"
              emptyDescription="点击“登记支出”登记实际成本"
              columns={[
                { key: "code", header: "支出编号" },
                { key: "name", header: "支出名称" },
                { key: "subject_name", header: "成本科目" },
                {
                  key: "amount",
                  header: "支出金额",
                  align: "right",
                  render: (row) => formatMoney(row.amount),
                },
                { key: "spent_on", header: "支出日期" },
                {
                  key: "status",
                  header: "状态",
                  render: (row) => (
                    <StatusBadge
                      label={EXPENSE_STATUS_LABELS[row.status]}
                      tone={EXPENSE_STATUS_TONES[row.status]}
                    />
                  ),
                },
                {
                  key: "action",
                  header: "操作",
                  render: (row) => (
                    <span className="flex flex-wrap gap-1">
                      {row.status === "draft" ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={saving}
                          onClick={() => setPendingConfirmExpense(row)}
                        >
                          确认
                        </Button>
                      ) : null}
                      {row.status === "confirmed" ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={saving}
                          onClick={() =>
                            setCorrection({
                              expense: row,
                              corrected_amount: row.amount,
                              reason: "",
                            })
                          }
                        >
                          更正
                        </Button>
                      ) : null}
                      {row.status !== "cancelled" ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={saving}
                          onClick={() => setPendingCancelExpense(row)}
                        >
                          取消
                        </Button>
                      ) : null}
                    </span>
                  ),
                },
              ]}
            />
            {expenseForm ? (
              <form
                onSubmit={saveExpense}
                aria-label="支出表单"
                className="grid max-w-2xl gap-3 rounded border p-4"
              >
                <h3 className="text-lg font-semibold">登记支出</h3>
                <label>
                  支出名称
                  <input
                    required
                    aria-label="支出名称"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.name}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, name: event.target.value })
                    }
                  />
                </label>
                <label>
                  成本科目
                  <select
                    required
                    aria-label="支出成本科目"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.subject_id}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, subject_id: event.target.value })
                    }
                  >
                    <option value="">请选择科目</option>
                    {flatSubjects.map((subject) => (
                      <option key={subject.id} value={subject.id}>
                        {subject.code} {subject.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  关联合同（可选）
                  <select
                    aria-label="支出关联合同"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.contract_id}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, contract_id: event.target.value })
                    }
                  >
                    <option value="">不关联合同</option>
                    {contracts.map((contract) => (
                      <option key={contract.id} value={contract.id}>
                        {contract.code} {contract.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  支出金额
                  <input
                    required
                    aria-label="支出金额"
                    inputMode="decimal"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.amount}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, amount: event.target.value })
                    }
                  />
                </label>
                <label>
                  支出日期
                  <input
                    required
                    type="date"
                    aria-label="支出日期"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.spent_on}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, spent_on: event.target.value })
                    }
                  />
                </label>
                <label>
                  收款单位
                  <input
                    aria-label="收款单位"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.payee}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, payee: event.target.value })
                    }
                  />
                </label>
                <label>
                  经办人
                  <input
                    aria-label="经办人"
                    className={`${fieldClass} ml-2`}
                    value={expenseForm.handler}
                    onChange={(event) =>
                      setExpenseForm({ ...expenseForm, handler: event.target.value })
                    }
                  />
                </label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>
                    保存支出
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setExpenseForm(null)}>
                    取消
                  </Button>
                </div>
              </form>
            ) : null}
            {correction ? (
              <form
                onSubmit={saveCorrection}
                aria-label="支出更正表单"
                className="grid max-w-2xl gap-3 rounded border p-4"
              >
                <h3 className="text-lg font-semibold">
                  更正支出 {correction.expense.code}（原金额 {formatMoney(correction.expense.amount)}）
                </h3>
                <p className="text-xs text-muted-foreground">
                  已确认支出不能直接修改金额；更正将保留原金额与更正记录。
                </p>
                <label>
                  更正后金额
                  <input
                    required
                    aria-label="更正后金额"
                    inputMode="decimal"
                    className={`${fieldClass} ml-2`}
                    value={correction.corrected_amount}
                    onChange={(event) =>
                      setCorrection({ ...correction, corrected_amount: event.target.value })
                    }
                  />
                </label>
                <label>
                  更正原因
                  <input
                    required
                    aria-label="更正原因"
                    className={`${fieldClass} ml-2`}
                    value={correction.reason}
                    onChange={(event) => setCorrection({ ...correction, reason: event.target.value })}
                  />
                </label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>
                    提交更正
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setCorrection(null)}>
                    取消
                  </Button>
                </div>
              </form>
            ) : null}
          </section>

          <MaterialCostPanel projectId={projectId} />

          <LaborCostPanel projectId={projectId} />

          <LaborAllocationPanel projectId={projectId} />

          <WbsLaborCostPanel projectId={projectId} />

          <ActualCostAlertPanel projectId={projectId} />

          <BudgetComparisonPanel projectId={projectId} />

          <ActualCostTreePanel projectId={projectId} />

          <ActualCostTrendPanel projectId={projectId} />

          <ActualCostComparisonPanel projectId={projectId} />

          <ActualCostReportPanel projectId={projectId} />

          <section aria-label="成本分析" className="space-y-4">
            <h2 className="text-lg font-semibold">成本分析</h2>
            {analysisError !== null ? (
              <p role="alert" className="text-destructive">
                成本分析加载失败：{describeApiError(analysisError).description}{" "}
                <Button type="button" onClick={reload}>
                  重试
                </Button>
              </p>
            ) : null}
            {analysis ? (
              <>
                <div>
                  <h3 className="font-semibold">按成本科目统计（预算与实际对比）</h3>
                  <DataTable
                    rows={analysis.by_subject}
                    rowKey={(row) => row.subject_id}
                    emptyTitle="暂无科目数据"
                    columns={[
                      { key: "subject_name", header: "科目" },
                      {
                        key: "budget_amount",
                        header: "科目预算",
                        align: "right",
                        render: (row) => formatMoney(row.budget_amount),
                      },
                      {
                        key: "confirmed_amount",
                        header: "已确认支出",
                        align: "right",
                        render: (row) => formatMoney(row.confirmed_amount),
                      },
                      {
                        key: "draft_amount",
                        header: "未确认支出",
                        align: "right",
                        render: (row) => formatMoney(row.draft_amount),
                      },
                      {
                        key: "variance",
                        header: "预算余额",
                        align: "right",
                        render: (row) => formatMoney(row.variance),
                      },
                      {
                        key: "over_budget",
                        header: "是否超科目预算",
                        render: (row) =>
                          row.over_budget ? (
                            <StatusBadge label="超支" tone="danger" />
                          ) : (
                            <StatusBadge label="正常" tone="success" />
                          ),
                      },
                    ]}
                  />
                </div>
                <div>
                  <h3 className="font-semibold">按合同统计</h3>
                  <DataTable
                    rows={analysis.by_contract}
                    rowKey={(row) => row.contract_id}
                    emptyTitle="暂无合同数据"
                    columns={[
                      { key: "contract_name", header: "合同" },
                      {
                        key: "current_amount",
                        header: "当前合同金额",
                        align: "right",
                        render: (row) => formatMoney(row.current_amount),
                      },
                      {
                        key: "confirmed_amount",
                        header: "已确认支出",
                        align: "right",
                        render: (row) => formatMoney(row.confirmed_amount),
                      },
                      {
                        key: "remaining_amount",
                        header: "合同余额",
                        align: "right",
                        render: (row) => formatMoney(row.remaining_amount),
                      },
                    ]}
                  />
                </div>
                <div>
                  <h3 className="font-semibold">按月份统计</h3>
                  <DataTable
                    rows={analysis.by_month}
                    rowKey={(row) => row.month}
                    emptyTitle="暂无月度支出"
                    columns={[
                      { key: "month", header: "月份" },
                      {
                        key: "confirmed_amount",
                        header: "已确认支出",
                        align: "right",
                        render: (row) => formatMoney(row.confirmed_amount),
                      },
                      {
                        key: "draft_amount",
                        header: "未确认支出",
                        align: "right",
                        render: (row) => formatMoney(row.draft_amount),
                      },
                    ]}
                  />
                </div>
              </>
            ) : analysisError === null ? (
              <p role="status">正在加载成本分析…</p>
            ) : null}
          </section>
        </>
      ) : null}

      <ConfirmDialog
        open={pendingConfirmExpense !== null}
        title="确认支出"
        description={
          pendingConfirmExpense
            ? `确认后支出 ${pendingConfirmExpense.code} ${pendingConfirmExpense.name}（${formatMoney(pendingConfirmExpense.amount)}）将计入预算执行统计，且不能直接修改金额。`
            : undefined
        }
        confirmText="确认支出"
        isConfirming={saving}
        onCancel={() => setPendingConfirmExpense(null)}
        onConfirm={() => {
          const target = pendingConfirmExpense;
          if (!target || !projectId) return;
          void run(async () => {
            await confirmCostExpense(projectId, target.id);
            setPendingConfirmExpense(null);
          });
        }}
      />
      <ConfirmDialog
        open={pendingCancelExpense !== null}
        title="取消支出"
        description={
          pendingCancelExpense
            ? `取消后支出 ${pendingCancelExpense.code} 将不再计入实际成本统计。`
            : undefined
        }
        confirmText="确认取消"
        tone="danger"
        isConfirming={saving}
        onCancel={() => setPendingCancelExpense(null)}
        onConfirm={() => {
          const target = pendingCancelExpense;
          if (!target || !projectId) return;
          void run(async () => {
            await cancelCostExpense(projectId, target.id);
            setPendingCancelExpense(null);
          });
        }}
      />
    </div>
  );
}
