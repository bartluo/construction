"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  createLaborCostConversion,
  describeApiError,
  getLaborCostPreview,
  listLaborTeams,
  type LaborCostConversionStatus,
  type LaborCostConversionSummary,
  type LaborCostPreviewRow,
  type LaborTeam,
} from "@/lib/api-client";

const fieldClass = "rounded border bg-background px-3 py-2 text-sm";

export const LABOR_COST_STATUS_LABELS: Record<LaborCostConversionStatus, string> = {
  convertible: "可转换",
  already_converted: "已转换",
  source_changed: "来源已变更",
  not_convertible: "不可转换",
};

const STATUS_TONES: Record<LaborCostConversionStatus, StatusTone> = {
  convertible: "info",
  already_converted: "success",
  source_changed: "danger",
  not_convertible: "warning",
};

const WAGE_STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "confirmed", label: "已确认" },
  { value: "pending_payment", label: "待支付" },
  { value: "paid", label: "已支付" },
  { value: "draft", label: "草稿" },
  { value: "pending_confirm", label: "待确认" },
  { value: "cancelled", label: "已取消" },
];

/** 后端返回精确 Decimal 字符串；展示保留两位小数并加千分位，不在前端做累计运算。 */
function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

type LoadState<T> =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: T }
  | { phase: "error"; message: string };

interface Confirmation {
  row: LaborCostPreviewRow;
  requestId: string;
}

function newRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `lc-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

interface LaborCostPanelProps {
  projectId: string;
}

/**
 * 劳务工资转成本面板（P1-INTEGRATION-020）。
 *
 * 只把用户明确选择的一条已确认 / 待支付 / 已支付工资记录转换为人工费成本草稿：
 * 金额取工资应发 gross_amount，归属日期为工资月份最后一天，科目固定关联项目现有人工费科目。
 * 转换前二次确认并说明「生成的是草稿，不代表付款」；转换中禁用重复操作；失败重试复用同一
 * request_id；成功后通知成本工作台刷新汇总。项目切换时清空筛选、选择、预览与错误状态。
 */
export function LaborCostPanel({ projectId }: LaborCostPanelProps) {
  const [month, setMonth] = useState("");
  const [teamId, setTeamId] = useState("");
  const [wageStatus, setWageStatus] = useState("");
  const [teams, setTeams] = useState<LaborTeam[]>([]);
  const [summary, setSummary] = useState<LoadState<LaborCostConversionSummary>>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [pending, setPending] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<Confirmation | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setMonth("");
    setTeamId("");
    setWageStatus("");
    setTeams([]);
    setSummary({ phase: "idle" });
    setPending(null);
    setConfirming(null);
    setActionError(null);
    setNotice(null);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    listLaborTeams(projectId, { status: "active" })
      .then((result) => {
        if (current) setTeams(result.data);
      })
      .catch(() => {
        if (current) setTeams([]);
      });
    return () => {
      current = false;
    };
  }, [projectId, reloadToken]);

  const filters = useMemo(
    () => ({ month, team_id: teamId, wage_status: wageStatus }),
    [month, teamId, wageStatus],
  );

  useEffect(() => {
    if (!projectId) {
      setSummary({ phase: "idle" });
      return;
    }
    let current = true;
    setSummary({ phase: "loading" });
    getLaborCostPreview(projectId, filters)
      .then((result) => {
        if (current) setSummary({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setSummary({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, filters, reloadToken]);

  function requestConversion(row: LaborCostPreviewRow) {
    if (pending !== null || !row.convertible) return;
    setActionError(null);
    setNotice(null);
    setConfirming({ row, requestId: newRequestId() });
  }

  async function submit(confirmation: Confirmation) {
    if (!projectId || pending !== null) return;
    const { row, requestId } = confirmation;
    setPending(requestId);
    setActionError(null);
    setNotice(null);
    try {
      const response = await createLaborCostConversion(projectId, {
        wage_id: row.wage_id,
        request_id: requestId,
      });
      const { record, idempotent_replay: replay } = response.data;
      setNotice(
        replay
          ? `请求 ${requestId} 已转换，返回既有结果（成本支出 ${record.expense_code}，金额 ${money(record.gross_amount)} 元），未重复生成。`
          : `已将工资 ${record.wage_code} 转换为人工费成本草稿 ${record.expense_code}（金额 ${money(record.gross_amount)} 元，科目 ${record.subject_name}，归属日期 ${record.spent_on}）。草稿不代表付款，需在成本工作台确认后才计入已确认实际支出。`,
      );
      setConfirming(null);
      setReloadToken((value) => value + 1);
      window.dispatchEvent(
        new CustomEvent("labor-cost-conversions-updated", { detail: { projectId } }),
      );
    } catch (cause) {
      // 失败/超时保留同一 requestId：用户重试不会生成新操作
      setActionError(describeApiError(cause).description);
    } finally {
      setPending(null);
    }
  }

  const data = summary.phase === "ready" ? summary.data : null;

  return (
    <section aria-label="劳务工资转成本" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">劳务工资转成本</h2>
        <Button
          type="button"
          variant="outline"
          onClick={() => setReloadToken((value) => value + 1)}
        >
          刷新
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        只有已确认、待支付、已支付的工资记录可以转换；成本金额取应发工资，不使用实发工资；
        归属日期为工资月份最后一天；科目固定为项目现有人工费科目；生成的是成本支出草稿，不代表付款，
        也不会自动确认或生成付款记录。数据仅保存在服务进程内存，重启后丢失。
      </p>

      <div className="flex flex-wrap items-end gap-2 text-sm">
        <label>
          工资月份
          <input
            type="month"
            aria-label="工资月份筛选"
            className={`${fieldClass} ml-2`}
            value={month}
            onChange={(event) => setMonth(event.target.value)}
          />
        </label>
        <label>
          班组
          <select
            aria-label="班组筛选"
            className={`${fieldClass} ml-2`}
            value={teamId}
            onChange={(event) => setTeamId(event.target.value)}
          >
            <option value="">全部班组</option>
            {teams.map((team) => (
              <option key={team.id} value={team.id}>
                {team.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          工资状态
          <select
            aria-label="工资状态筛选"
            className={`${fieldClass} ml-2`}
            value={wageStatus}
            onChange={(event) => setWageStatus(event.target.value)}
          >
            <option value="">全部状态</option>
            {WAGE_STATUS_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setMonth("");
            setTeamId("");
            setWageStatus("");
          }}
        >
          清除筛选
        </Button>
      </div>

      {data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">可转换工资</div>
              <div className="text-xl font-semibold">{data.convertible_count} 条</div>
              <div className="text-xs text-muted-foreground">
                预计人工费 {money(data.convertible_amount)} 元
              </div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">已转换</div>
              <div className="text-xl font-semibold">{data.converted_count} 条</div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">来源已变更</div>
              <div className="text-xl font-semibold">{data.source_changed_count} 条</div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">人工费科目</div>
              <div className="text-xl font-semibold">
                {data.labor_subject_name ?? "未配置"}
              </div>
              <div className="text-xs text-muted-foreground">
                {data.labor_subject_code ? `${data.labor_subject_code} · ` : ""}
                {data.date_rule}
              </div>
            </div>
          </div>
          {data.labor_subject_missing_reason ? (
            <p role="alert" className="text-sm text-destructive">
              {data.labor_subject_missing_reason}
            </p>
          ) : null}
        </>
      ) : null}

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          转换失败：{actionError}
          {confirming ? "（可点击“重试”使用同一请求编号再次提交）" : ""}
        </p>
      ) : null}
      {notice !== null ? <p role="status">{notice}</p> : null}

      <DataTable
        rows={data?.rows ?? []}
        rowKey={(row) => row.wage_id}
        isLoading={summary.phase === "loading"}
        error={summary.phase === "error" ? new Error(summary.message) : null}
        onRetry={() => setReloadToken((value) => value + 1)}
        emptyTitle="暂无可转换工资记录"
        emptyDescription="请先在劳务管理中建立并审核确认工资台账"
        columns={[
          { key: "wage_code", header: "工资编号" },
          { key: "person_name", header: "人员" },
          {
            key: "org",
            header: "劳务公司 / 班组",
            render: (row) =>
              `${row.company_name || "—"} / ${row.team_name || "未分班组"}`,
          },
          { key: "wage_month", header: "工资月份" },
          { key: "wage_status_label", header: "工资状态" },
          {
            key: "gross_amount",
            header: "应发工资",
            align: "right",
            render: (row) => money(row.gross_amount),
          },
          {
            key: "expected_expense_amount",
            header: "预计人工费成本",
            align: "right",
            render: (row) => money(row.expected_expense_amount),
          },
          { key: "spent_on", header: "归属日期" },
          {
            key: "status",
            header: "转换状态",
            render: (row) => (
              <span className="flex flex-col gap-1">
                <StatusBadge
                  label={LABOR_COST_STATUS_LABELS[row.status]}
                  tone={STATUS_TONES[row.status]}
                />
                {row.reason ? (
                  <span className="text-xs text-muted-foreground">{row.reason}</span>
                ) : null}
              </span>
            ),
          },
          {
            key: "expense",
            header: "成本支出",
            render: (row) => row.expense_code ?? "—",
          },
          {
            key: "action",
            header: "操作",
            render: (row) => (
              <Button
                type="button"
                size="sm"
                variant="outline"
                aria-label={`转换预览：工资 ${row.wage_code}`}
                disabled={!row.convertible || pending !== null}
                onClick={() => requestConversion(row)}
              >
                {pending !== null && confirming?.row.wage_id === row.wage_id
                  ? "转换中…"
                  : "转换预览"}
              </Button>
            ),
          },
        ]}
      />

      <ConfirmDialog
        open={confirming !== null}
        title="确认转换劳务工资为人工费成本草稿"
        description={
          confirming
            ? `工资 ${confirming.row.wage_code}（${confirming.row.person_name}，${confirming.row.wage_month}）应发 ${money(confirming.row.gross_amount)} 元将生成一条人工费成本支出草稿，归属日期 ${confirming.row.spent_on}，科目 ${confirming.row.subject_name ?? "人工费"}。生成的是草稿，不代表付款，不会自动确认，也不会生成付款或支付记录。`
            : undefined
        }
        confirmText="生成成本草稿"
        isConfirming={pending !== null}
        onCancel={() => {
          if (pending !== null) return;
          setConfirming(null);
        }}
        onConfirm={() => {
          if (confirming) void submit(confirming);
        }}
      />
    </section>
  );
}
