"use client";

/** 设备调拨、设备退场、设备费用分区。 */

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  acceptEquipmentExit,
  acceptEquipmentTransfer,
  createEquipmentCost,
  createEquipmentExit,
  createEquipmentTransfer,
  type Project,
} from "@/lib/api-client";

import { ConfirmButton, Field, FormMessage, Pill, Select, Table, TextArea, TextInput } from "./ui";
import {
  COST_CATEGORY_LABELS,
  COST_CATEGORY_OPTIONS,
  RECORD_STATUS_LABELS,
  RECORD_STATUS_TONES,
  SOURCE_LABELS,
  STATUS_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  todayIso,
  type DataSectionProps,
} from "./types";

export function EquipmentTransferSection({
  projectId,
  data,
  saving,
  run,
  projects,
}: DataSectionProps & { projects: Project[] }) {
  const [equipmentId, setEquipmentId] = useState("");
  const [toProjectId, setToProjectId] = useState("");
  const [reason, setReason] = useState("");
  const [transferDate, setTransferDate] = useState(todayIso());
  const [fromResponsible, setFromResponsible] = useState("");
  const [toResponsible, setToResponsible] = useState("");
  const [error, setError] = useState<unknown>(null);

  const [acceptingId, setAcceptingId] = useState<string | null>(null);
  const [acceptResult, setAcceptResult] = useState<"passed" | "rejected">("passed");
  const [acceptor, setAcceptor] = useState("");
  const [opinion, setOpinion] = useState("");

  const options = data.equipment
    .filter((item) => item.status === "idle")
    .map((item) => ({ value: item.id, label: `${item.code} ${item.name}（闲置）` }));
  const projectOptions = projects
    .filter((item) => item.id !== projectId)
    .map((item) => ({ value: item.id, label: `${item.code} ${item.name}` }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择待调拨设备"));
      return;
    }
    if (!toProjectId) {
      setError(new Error("请选择调入项目"));
      return;
    }
    if (!reason.trim()) {
      setError(new Error("请填写调拨原因"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentTransfer(projectId, {
          equipment_id: equipmentId,
          to_project_id: toProjectId,
          reason: reason.trim(),
          transfer_date: transferDate,
          from_responsible: fromResponsible,
          to_responsible: toResponsible,
          idempotency_key: `transfer-${equipmentId}-${Date.now()}`,
        }),
      "调拨单已创建",
    );
    if (ok) {
      setEquipmentId("");
      setReason("");
    }
  }

  async function submitAccept(id: string) {
    setError(null);
    if (!acceptor.trim()) {
      setError(new Error("请填写验收人员"));
      return;
    }
    const ok = await run(
      () =>
        acceptEquipmentTransfer(projectId, id, {
          result: acceptResult,
          acceptor: acceptor.trim(),
          opinion,
        }),
      acceptResult === "passed" ? "调拨验收通过" : "调拨验收不通过",
    );
    if (ok) {
      setAcceptingId(null);
      setOpinion("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">设备调拨</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="调拨设备（闲置）" required>
            <Select
              aria-label="调拨设备"
              includeEmpty={options.length ? "请选择设备" : "暂无闲置设备可调拨"}
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="调入项目" required>
            <Select
              aria-label="调入项目"
              includeEmpty={projectOptions.length ? "请选择项目" : "暂无其他项目"}
              value={toProjectId}
              options={projectOptions}
              onChange={(event) => setToProjectId(event.target.value)}
            />
          </Field>
          <Field label="调拨日期" required>
            <TextInput aria-label="调拨日期" type="date" value={transferDate} onChange={(event) => setTransferDate(event.target.value)} />
          </Field>
          <Field label="调拨原因" required>
            <TextInput aria-label="调拨原因" value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          <Field label="调出责任人">
            <TextInput aria-label="调出责任人" value={fromResponsible} onChange={(event) => setFromResponsible(event.target.value)} />
          </Field>
          <Field label="调入责任人">
            <TextInput aria-label="调入责任人" value={toResponsible} onChange={(event) => setToResponsible(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "创建调拨单"}
        </Button>
        <FormMessage error={error} />
        <p className="text-xs text-muted-foreground">
          调拨前后端会校验设备状态：存在未结束使用任务、未完成维修或保养的设备不得调拨；本阶段仅在当前 Repository
          范围内记录调拨业务，未建立跨项目组织授权。
        </p>
      </div>

      <Table head={["调拨单号", "设备", "调出项目", "调入项目", "调拨日期", "原因", "状态", "操作"]}>
        {data.transfers.map((transfer) => (
          <tr key={transfer.id} className="border-t">
            <td className="p-2 font-mono text-xs">{transfer.code}</td>
            <td className="p-2">
              {transfer.equipment_code} {transfer.equipment_name}
            </td>
            <td className="p-2">{transfer.from_project_id}</td>
            <td className="p-2">{transfer.to_project_id}</td>
            <td className="p-2">{formatDate(transfer.transfer_date)}</td>
            <td className="p-2">{transfer.reason}</td>
            <td className="p-2">
              <Pill labelMap={RECORD_STATUS_LABELS} toneMap={RECORD_STATUS_TONES} status={transfer.status} />
            </td>
            <td className="p-2">
              {transfer.status === "pending" ? (
                <Button type="button" variant="outline" size="sm" onClick={() => setAcceptingId(transfer.id)}>
                  验收
                </Button>
              ) : (
                <span className="text-xs text-muted-foreground">
                  {transfer.acceptor} · {formatDateTime(transfer.accepted_at)}
                </span>
              )}
            </td>
          </tr>
        ))}
        {data.transfers.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={8}>
              暂无调拨记录。
            </td>
          </tr>
        ) : null}
      </Table>

      {acceptingId ? (
        <div role="region" aria-label="调拨验收" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">调拨验收</h3>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="验收结果" required>
              <Select
                aria-label="调拨验收结果"
                value={acceptResult}
                options={[
                  { value: "passed", label: "验收通过" },
                  { value: "rejected", label: "验收不通过" },
                ]}
                onChange={(event) => setAcceptResult(event.target.value as "passed" | "rejected")}
              />
            </Field>
            <Field label="验收人员" required>
              <TextInput aria-label="调拨验收人员" value={acceptor} onChange={(event) => setAcceptor(event.target.value)} />
            </Field>
            <Field label="验收意见">
              <TextInput aria-label="调拨验收意见" value={opinion} onChange={(event) => setOpinion(event.target.value)} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitAccept(acceptingId)}>
              {saving ? "提交中…" : "提交验收"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setAcceptingId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function EquipmentExitSection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [reason, setReason] = useState("");
  const [exitDate, setExitDate] = useState(todayIso());
  const [responsible, setResponsible] = useState("");
  const [forceClose, setForceClose] = useState(false);
  const [pendingNote, setPendingNote] = useState("");
  const [error, setError] = useState<unknown>(null);

  const [acceptingId, setAcceptingId] = useState<string | null>(null);
  const [acceptResult, setAcceptResult] = useState<"passed" | "rejected">("passed");
  const [acceptor, setAcceptor] = useState("");
  const [opinion, setOpinion] = useState("");
  const [rejectReason, setRejectReason] = useState("");

  const options = data.equipment
    .filter((item) => item.status !== "returned")
    .map((item) => ({ value: item.id, label: `${item.code} ${item.name}（${STATUS_LABELS[item.status] ?? item.status}）` }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择退场设备"));
      return;
    }
    if (!reason.trim()) {
      setError(new Error("请填写退场原因"));
      return;
    }
    if (forceClose && !pendingNote.trim()) {
      setError(new Error("强制关闭未完成维修/保养时必须填写处理说明"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentExit(projectId, {
          equipment_id: equipmentId,
          reason: reason.trim(),
          exit_date: exitDate,
          responsible_person: responsible,
          force_close_pending: forceClose,
          pending_note: pendingNote,
          idempotency_key: `exit-${equipmentId}-${Date.now()}`,
        }),
      "退场申请已创建",
    );
    if (ok) {
      setEquipmentId("");
      setReason("");
      setPendingNote("");
    }
  }

  async function submitAccept(id: string) {
    setError(null);
    if (!acceptor.trim()) {
      setError(new Error("请填写验收人员"));
      return;
    }
    if (acceptResult === "rejected" && !rejectReason.trim()) {
      setError(new Error("退场验收不通过必须填写原因"));
      return;
    }
    const ok = await run(
      () =>
        acceptEquipmentExit(projectId, id, {
          result: acceptResult,
          acceptor: acceptor.trim(),
          opinion,
          reason: rejectReason,
        }),
      acceptResult === "passed" ? "退场验收通过" : "退场验收不通过",
    );
    if (ok) {
      setAcceptingId(null);
      setRejectReason("");
      setOpinion("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">退场申请</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="退场设备"
              includeEmpty="请选择设备"
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="退场日期" required>
            <TextInput aria-label="退场日期" type="date" value={exitDate} onChange={(event) => setExitDate(event.target.value)} />
          </Field>
          <Field label="退场责任人">
            <TextInput aria-label="退场责任人" value={responsible} onChange={(event) => setResponsible(event.target.value)} />
          </Field>
          <Field label="退场原因" required>
            <TextInput aria-label="退场原因" value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={forceClose} onChange={(event) => setForceClose(event.target.checked)} />
            存在未完成维修/保养时强制关闭
          </label>
          {forceClose ? (
            <Field label="未完成事项处理说明" required>
              <TextInput aria-label="未完成事项处理说明" value={pendingNote} onChange={(event) => setPendingNote(event.target.value)} />
            </Field>
          ) : null}
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "提交退场申请"}
        </Button>
        <FormMessage error={error} />
        <p className="text-xs text-muted-foreground">
          退场前必须结束使用分配；存在未完成维修或保养任务时默认阻止退场，需明确处理说明后方可强制关闭。
        </p>
      </div>

      <Table head={["退场单号", "设备", "退场日期", "原因", "状态", "验收", "操作"]}>
        {data.exits.map((exit) => (
          <tr key={exit.id} className="border-t">
            <td className="p-2 font-mono text-xs">{exit.code}</td>
            <td className="p-2">
              {exit.equipment_code} {exit.equipment_name}
            </td>
            <td className="p-2">{formatDate(exit.exit_date)}</td>
            <td className="p-2">
              {exit.reason}
              {exit.force_closed ? <div className="text-xs text-destructive">强制关闭：{exit.pending_note}</div> : null}
            </td>
            <td className="p-2">
              <Pill labelMap={RECORD_STATUS_LABELS} toneMap={RECORD_STATUS_TONES} status={exit.status} />
            </td>
            <td className="p-2">
              {exit.opinion || "-"}
              {exit.reject_reason ? <div className="text-xs text-destructive">不通过原因：{exit.reject_reason}</div> : null}
            </td>
            <td className="p-2">
              {exit.status === "pending" ? (
                <Button type="button" variant="outline" size="sm" onClick={() => setAcceptingId(exit.id)}>
                  验收
                </Button>
              ) : (
                <span className="text-xs text-muted-foreground">{formatDateTime(exit.accepted_at)}</span>
              )}
            </td>
          </tr>
        ))}
        {data.exits.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={7}>
              暂无退场记录。
            </td>
          </tr>
        ) : null}
      </Table>

      {acceptingId ? (
        <div role="region" aria-label="退场验收" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">退场验收</h3>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="验收结果" required>
              <Select
                aria-label="退场验收结果"
                value={acceptResult}
                options={[
                  { value: "passed", label: "验收通过" },
                  { value: "rejected", label: "验收不通过" },
                ]}
                onChange={(event) => setAcceptResult(event.target.value as "passed" | "rejected")}
              />
            </Field>
            <Field label="验收人员" required>
              <TextInput aria-label="退场验收人员" value={acceptor} onChange={(event) => setAcceptor(event.target.value)} />
            </Field>
            <Field label="验收意见">
              <TextInput aria-label="退场验收意见" value={opinion} onChange={(event) => setOpinion(event.target.value)} />
            </Field>
            <Field label="不通过原因" required={acceptResult === "rejected"}>
              <TextInput aria-label="退场不通过原因" value={rejectReason} onChange={(event) => setRejectReason(event.target.value)} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitAccept(acceptingId)}>
              {saving ? "提交中…" : "提交验收"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setAcceptingId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}
      <p className="text-xs text-muted-foreground">退场后设备不得继续分配使用，历史档案由后端完整保留。</p>
    </div>
  );
}

export function EquipmentCostSection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [category, setCategory] = useState("lease");
  const [amount, setAmount] = useState("");
  const [occurredOn, setOccurredOn] = useState(todayIso());
  const [description, setDescription] = useState("");
  const [error, setError] = useState<unknown>(null);

  const options = data.equipment.map((item) => ({ value: item.id, label: `${item.code} ${item.name}` }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择费用归属设备"));
      return;
    }
    if (!amount || Number(amount) <= 0) {
      setError(new Error("费用金额必须大于 0"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentCost(projectId, {
          equipment_id: equipmentId,
          category: category as "lease",
          amount,
          occurred_on: occurredOn,
          description,
          idempotency_key: `cost-${equipmentId}-${Date.now()}`,
        }),
      "设备费用已登记",
    );
    if (ok) {
      setEquipmentId("");
      setAmount("");
      setDescription("");
    }
  }

  const total = data.costs.reduce((sum, item) => sum + Number(item.amount), 0);

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">设备费用登记</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="费用设备"
              includeEmpty="请选择设备"
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="费用类型" required>
            <Select aria-label="费用类型" value={category} options={COST_CATEGORY_OPTIONS} onChange={(event) => setCategory(event.target.value)} />
          </Field>
          <Field label="金额" required>
            <TextInput aria-label="费用金额" type="number" step="0.01" min="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} />
          </Field>
          <Field label="发生日期" required>
            <TextInput aria-label="费用发生日期" type="date" value={occurredOn} onChange={(event) => setOccurredOn(event.target.value)} />
          </Field>
          <Field label="费用说明">
            <TextArea aria-label="费用说明" rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "登记费用"}
        </Button>
        <FormMessage error={error} />
        <p className="text-xs text-muted-foreground">金额由后端使用 Decimal 计算，前端仅展示两位小数，不参与金额运算。</p>
      </div>

      <div className="rounded-lg border p-3 text-sm">
        费用合计（当前加载记录）：<span className="font-medium">{formatMoney(total.toFixed(2))}</span>
        <span className="ml-2 text-xs text-muted-foreground">项目级统计以后端设备统计接口为准。</span>
      </div>

      <Table head={["费用单号", "设备", "类型", "金额", "发生日期", "来源", "说明"]}>
        {data.costs.map((cost) => (
          <tr key={cost.id} className="border-t">
            <td className="p-2 font-mono text-xs">{cost.code}</td>
            <td className="p-2">
              {cost.equipment_code} {cost.equipment_name}
            </td>
            <td className="p-2">{COST_CATEGORY_LABELS[cost.category] ?? cost.category}</td>
            <td className="p-2">{formatMoney(cost.amount)}</td>
            <td className="p-2">{formatDate(cost.occurred_on)}</td>
            <td className="p-2">{cost.source_kind || "手工登记"}</td>
            <td className="p-2">{cost.description || "-"}</td>
          </tr>
        ))}
        {data.costs.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={7}>
              暂无费用记录。
            </td>
          </tr>
        ) : null}
      </Table>

      {data.statistics ? (
        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-lg border p-3">
            <h4 className="mb-2 font-medium">按设备统计</h4>
            <ul className="space-y-1 text-sm">
              {data.statistics.by_equipment.map((row) => (
                <li key={row.equipment_id}>
                  {row.equipment_code} {row.equipment_name}：{formatMoney(row.total_cost)}（维修 {formatMoney(row.repair_cost)} / 保养{" "}
                  {formatMoney(row.maintenance_cost)} / 租赁 {formatMoney(row.lease_cost)}）
                </li>
              ))}
              {data.statistics.by_equipment.length === 0 ? <li className="text-muted-foreground">暂无数据。</li> : null}
            </ul>
          </div>
          <div className="rounded-lg border p-3">
            <h4 className="mb-2 font-medium">按费用类型 / 月份 / 来源统计</h4>
            <ul className="space-y-1 text-sm">
              {data.statistics.by_category_cost.map((row) => (
                <li key={row.key}>
                  {row.label}：{formatMoney(row.amount)}
                </li>
              ))}
              {data.statistics.by_month_cost.map((row) => (
                <li key={row.month}>
                  {row.month}：{formatMoney(row.amount)}
                </li>
              ))}
              {data.statistics.by_source_cost.map((row) => (
                <li key={row.key}>
                  {SOURCE_LABELS[row.key] ?? row.label}：{formatMoney(row.amount)}（{row.equipment_count} 台）
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}
    </div>
  );
}
