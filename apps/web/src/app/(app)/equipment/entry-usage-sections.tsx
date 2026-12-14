"use client";

/** 设备进场、设备使用（分配 / 工作量 / 结束）、设备检查与检查计划分区。 */

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  acceptEquipmentEntry,
  addEquipmentWorkload,
  convertEquipmentCheck,
  createEquipmentCheck,
  createEquipmentCheckPlan,
  createEquipmentEntry,
  createEquipmentUsage,
  endEquipmentUsage,
  type EquipmentCheckItem,
  type EquipmentCheckResult,
} from "@/lib/api-client";

import { ConfirmButton, Field, FormMessage, Pill, Select, Table, TextArea, TextInput } from "./ui";
import {
  CHECK_RESULT_LABELS,
  CHECK_RESULT_TONES,
  CHECK_TYPES,
  CHECK_TYPE_LABELS,
  RECORD_STATUS_LABELS,
  RECORD_STATUS_TONES,
  SEVERITY_LABELS,
  SEVERITY_TONES,
  SOURCE_LABELS,
  SOURCE_OPTIONS,
  STATUS_LABELS,
  formatDate,
  formatDateTime,
  formatNumber,
  nowLocalInput,
  todayIso,
  type DataSectionProps,
} from "./types";

function parseItems(text: string): EquipmentCheckItem[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => ({ name: line, result: "qualified" as EquipmentCheckResult, note: "" }));
}

export function EquipmentEntrySection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [entryDate, setEntryDate] = useState(todayIso());
  const [source, setSource] = useState("owned");
  const [entryUnit, setEntryUnit] = useState("");
  const [location, setLocation] = useState("");
  const [responsible, setResponsible] = useState("");
  const [itemText, setItemText] = useState("");
  const [error, setError] = useState<unknown>(null);

  const [acceptingId, setAcceptingId] = useState<string | null>(null);
  const [acceptor, setAcceptor] = useState("");
  const [acceptResult, setAcceptResult] = useState<"passed" | "rejected">("passed");
  const [opinion, setOpinion] = useState("");
  const [reason, setReason] = useState("");

  const options = data.equipment.map((item) => ({
    value: item.id,
    label: `${item.code} ${item.name}（${STATUS_LABELS[item.status] ?? item.status}）`,
  }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择进场设备"));
      return;
    }
    if (!entryDate) {
      setError(new Error("请填写进场日期"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentEntry(projectId, {
          equipment_id: equipmentId,
          entry_date: entryDate,
          source: source as "owned" | "leased" | "subcontractor",
          entry_unit: entryUnit,
          location,
          responsible_person: responsible,
          items: parseItems(itemText),
          idempotency_key: `entry-${equipmentId}-${Date.now()}`,
        }),
      "设备进场已登记，等待验收",
    );
    if (ok) {
      setEquipmentId("");
      setItemText("");
    }
  }

  async function submitAccept(entryId: string) {
    setError(null);
    if (!acceptor.trim()) {
      setError(new Error("请填写验收人员"));
      return;
    }
    if (acceptResult === "rejected" && !reason.trim()) {
      setError(new Error("验收不通过必须填写原因"));
      return;
    }
    const ok = await run(
      () =>
        acceptEquipmentEntry(projectId, entryId, {
          result: acceptResult,
          acceptor: acceptor.trim(),
          opinion,
          reason,
        }),
      acceptResult === "passed" ? "进场验收通过" : "进场验收不通过",
    );
    if (ok) {
      setAcceptingId(null);
      setOpinion("");
      setReason("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">设备进场登记</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="进场设备"
              includeEmpty="请选择设备"
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="进场日期" required>
            <TextInput aria-label="进场日期" type="date" value={entryDate} onChange={(event) => setEntryDate(event.target.value)} />
          </Field>
          <Field label="设备来源">
            <Select aria-label="进场来源" value={source} options={SOURCE_OPTIONS} onChange={(event) => setSource(event.target.value)} />
          </Field>
          <Field label="进场单位">
            <TextInput aria-label="进场单位" value={entryUnit} onChange={(event) => setEntryUnit(event.target.value)} />
          </Field>
          <Field label="进场位置">
            <TextInput aria-label="进场位置" value={location} onChange={(event) => setLocation(event.target.value)} />
          </Field>
          <Field label="设备责任人">
            <TextInput aria-label="进场责任人" value={responsible} onChange={(event) => setResponsible(event.target.value)} />
          </Field>
          <Field label="进场检查项目（每行一项）">
            <TextArea aria-label="进场检查项目" rows={3} value={itemText} onChange={(event) => setItemText(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "登记进场"}
        </Button>
        <FormMessage error={error} />
      </div>

      <Table head={["进场单号", "设备", "进场日期", "来源", "进场单位", "数量", "责任人", "验收结果", "操作"]}>
        {data.entries.map((entry) => (
          <tr key={entry.id} className="border-t">
            <td className="p-2 font-mono text-xs">{entry.code}</td>
            <td className="p-2">
              {entry.equipment_code} {entry.equipment_name}
            </td>
            <td className="p-2">{formatDate(entry.entry_date)}</td>
            <td className="p-2">{SOURCE_LABELS[entry.source] ?? entry.source}</td>
            <td className="p-2">{entry.entry_unit || "-"}</td>
            <td className="p-2">{entry.quantity}</td>
            <td className="p-2">{entry.responsible_person || "-"}</td>
            <td className="p-2">
              {entry.result ? (
                <Pill
                  labelMap={{ passed: "验收通过", rejected: "验收不通过" }}
                  toneMap={{ passed: "success", rejected: "danger" }}
                  status={entry.result}
                />
              ) : (
                <Pill
                  labelMap={{ pending_acceptance: "待验收" }}
                  toneMap={{ pending_acceptance: "warning" }}
                  status="pending_acceptance"
                />
              )}
              {entry.reason ? <div className="text-xs text-muted-foreground">原因：{entry.reason}</div> : null}
            </td>
            <td className="p-2">
              {entry.result === null ? (
                <Button type="button" variant="outline" size="sm" onClick={() => setAcceptingId(entry.id)}>
                  验收
                </Button>
              ) : (
                <span className="text-xs text-muted-foreground">
                  {entry.acceptor} · {formatDateTime(entry.accepted_at)}
                </span>
              )}
            </td>
          </tr>
        ))}
        {data.entries.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={9}>
              暂无进场记录。
            </td>
          </tr>
        ) : null}
      </Table>

      {acceptingId ? (
        <div role="region" aria-label="进场验收" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">进场验收</h3>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="验收结果" required>
              <Select
                aria-label="验收结果"
                value={acceptResult}
                options={[
                  { value: "passed", label: "验收通过" },
                  { value: "rejected", label: "验收不通过" },
                ]}
                onChange={(event) => setAcceptResult(event.target.value as "passed" | "rejected")}
              />
            </Field>
            <Field label="验收人员" required>
              <TextInput aria-label="验收人员" value={acceptor} onChange={(event) => setAcceptor(event.target.value)} />
            </Field>
            <Field label="验收意见">
              <TextInput aria-label="验收意见" value={opinion} onChange={(event) => setOpinion(event.target.value)} />
            </Field>
            <Field label="不通过原因" required={acceptResult === "rejected"}>
              <TextInput aria-label="不通过原因" value={reason} onChange={(event) => setReason(event.target.value)} />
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
          <FormMessage error={error} />
        </div>
      ) : null}
      <p className="text-xs text-muted-foreground">
        未验收设备不能分配使用；验收不通过必须记录原因，进场历史由后端追加保存，不可覆盖。
      </p>
    </div>
  );
}

export function EquipmentUsageSection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [area, setArea] = useState("");
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [useUnit, setUseUnit] = useState("");
  const [operator, setOperator] = useState("");
  const [startDate, setStartDate] = useState(todayIso());
  const [plannedEnd, setPlannedEnd] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [endId, setEndId] = useState<string | null>(null);
  const [endDate, setEndDate] = useState(todayIso());
  const [endNote, setEndNote] = useState("");
  const [workloadId, setWorkloadId] = useState<string | null>(null);
  const [hours, setHours] = useState("8");
  const [shifts, setShifts] = useState("1");
  const [workload, setWorkload] = useState("");

  const assignable = data.equipment.filter((item) => item.status === "idle" || item.status === "in_use");
  const options = assignable.map((item) => ({
    value: item.id,
    label: `${item.code} ${item.name}（${STATUS_LABELS[item.status] ?? item.status}）`,
  }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择待分配设备"));
      return;
    }
    if (!startDate) {
      setError(new Error("请填写使用开始日期"));
      return;
    }
    if (plannedEnd && plannedEnd < startDate) {
      setError(new Error("预计结束日期不能早于开始日期"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentUsage(projectId, {
          equipment_id: equipmentId,
          area,
          wbs_task_id: wbsTaskId || null,
          use_unit: useUnit,
          operator,
          start_date: startDate,
          planned_end_date: plannedEnd || null,
          idempotency_key: `usage-${equipmentId}-${Date.now()}`,
        }),
      "设备已分配使用",
    );
    if (ok) {
      setEquipmentId("");
    }
  }

  async function submitEnd(usageId: string) {
    setError(null);
    if (!endDate) {
      setError(new Error("请填写实际结束日期"));
      return;
    }
    const ok = await run(
      () => endEquipmentUsage(projectId, usageId, { end_date: endDate, note: endNote }),
      "使用记录已结束",
    );
    if (ok) {
      setEndId(null);
      setEndNote("");
    }
  }

  async function submitWorkload(usageId: string) {
    setError(null);
    if (Number(hours) < 0 || Number(shifts) < 0) {
      setError(new Error("工时与台班不能为负数"));
      return;
    }
    const ok = await run(
      () => addEquipmentWorkload(projectId, usageId, { hours, shifts, workload, recorded_at: nowLocalInput() }),
      "工作量已登记",
    );
    if (ok) {
      setWorkloadId(null);
      setWorkload("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">设备分配（项目 / 区域 / WBS 任务）</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="分配设备"
              includeEmpty={options.length ? "请选择设备" : "暂无可分配设备"}
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="施工区域">
            <TextInput aria-label="施工区域" value={area} onChange={(event) => setArea(event.target.value)} />
          </Field>
          <Field label="关联 WBS 任务（只读）">
            <Select
              aria-label="关联 WBS 任务"
              includeEmpty="不关联"
              value={wbsTaskId}
              options={data.wbsTasks.map((task) => ({ value: task.id, label: `${task.code} ${task.name}` }))}
              onChange={(event) => setWbsTaskId(event.target.value)}
            />
          </Field>
          <Field label="使用单位">
            <TextInput aria-label="使用单位" value={useUnit} onChange={(event) => setUseUnit(event.target.value)} />
          </Field>
          <Field label="操作责任人">
            <TextInput aria-label="操作责任人" value={operator} onChange={(event) => setOperator(event.target.value)} />
          </Field>
          <Field label="使用开始日期" required>
            <TextInput aria-label="使用开始日期" type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
          </Field>
          <Field label="预计结束日期">
            <TextInput aria-label="预计结束日期" type="date" value={plannedEnd} onChange={(event) => setPlannedEnd(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "分配使用"}
        </Button>
        <FormMessage error={error} />
      </div>

      <Table head={["使用单号", "设备", "区域", "WBS 任务", "责任人", "开始", "实际结束", "状态", "累计工时/台班", "操作"]}>
        {data.usages.map((usage) => (
          <tr key={usage.id} className="border-t">
            <td className="p-2 font-mono text-xs">{usage.code}</td>
            <td className="p-2">
              {usage.equipment_code} {usage.equipment_name}
            </td>
            <td className="p-2">{usage.area || "-"}</td>
            <td className="p-2">{usage.wbs_task_code ? `${usage.wbs_task_code} ${usage.wbs_task_name}` : "-"}</td>
            <td className="p-2">{usage.operator || "-"}</td>
            <td className="p-2">{formatDate(usage.start_date)}</td>
            <td className="p-2">{formatDate(usage.actual_end_date)}</td>
            <td className="p-2">
              <Pill labelMap={RECORD_STATUS_LABELS} toneMap={RECORD_STATUS_TONES} status={usage.status} />
            </td>
            <td className="p-2">
              {formatNumber(usage.total_hours)} / {formatNumber(usage.total_shifts)}
            </td>
            <td className="space-x-2 p-2">
              {usage.status === "active" ? (
                <>
                  <Button type="button" variant="outline" size="sm" onClick={() => setWorkloadId(usage.id)}>
                    登记工作量
                  </Button>
                  <Button type="button" variant="outline" size="sm" onClick={() => setEndId(usage.id)}>
                    结束使用
                  </Button>
                </>
              ) : (
                <span className="text-xs text-muted-foreground">已归档，不可修改</span>
              )}
            </td>
          </tr>
        ))}
        {data.usages.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={10}>
              暂无使用记录。
            </td>
          </tr>
        ) : null}
      </Table>

      {endId ? (
        <div role="region" aria-label="结束使用" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">结束使用</h3>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="实际结束日期" required>
              <TextInput aria-label="实际结束日期" type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
            </Field>
            <Field label="说明">
              <TextInput aria-label="结束说明" value={endNote} onChange={(event) => setEndNote(event.target.value)} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitEnd(endId)}>
              {saving ? "提交中…" : "确认结束"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setEndId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}

      {workloadId ? (
        <div role="region" aria-label="登记工作量" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">登记工作量</h3>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="工时（小时）">
              <TextInput aria-label="工时" type="number" step="0.1" min="0" value={hours} onChange={(event) => setHours(event.target.value)} />
            </Field>
            <Field label="台班">
              <TextInput aria-label="台班" type="number" step="0.1" min="0" value={shifts} onChange={(event) => setShifts(event.target.value)} />
            </Field>
            <Field label="工作量说明">
              <TextInput aria-label="工作量说明" value={workload} onChange={(event) => setWorkload(event.target.value)} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitWorkload(workloadId)}>
              {saving ? "提交中…" : "保存工作量"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setWorkloadId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}
      <p className="text-xs text-muted-foreground">
        设备不能同时分配两个互斥使用任务；未验收、已退场、故障停用设备由后端拒绝分配；归档使用记录不可修改或删除。
      </p>
    </div>
  );
}

export function EquipmentCheckSection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [type, setType] = useState("daily");
  const [inspector, setInspector] = useState("");
  const [checkedAt, setCheckedAt] = useState(nowLocalInput());
  const [itemText, setItemText] = useState("");
  const [result, setResult] = useState<EquipmentCheckResult>("qualified");
  const [opinion, setOpinion] = useState("");
  const [issue, setIssue] = useState("");
  const [error, setError] = useState<unknown>(null);

  const [planEquipment, setPlanEquipment] = useState("");
  const [planType, setPlanType] = useState("periodic");
  const [intervalDays, setIntervalDays] = useState("30");
  const [nextDue, setNextDue] = useState(todayIso());
  const [planOwner, setPlanOwner] = useState("");

  const options = data.equipment
    .filter((item) => item.status !== "returned" && item.status !== "disabled")
    .map((item) => ({ value: item.id, label: `${item.code} ${item.name}（${STATUS_LABELS[item.status] ?? item.status}）` }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择检查设备"));
      return;
    }
    if (!inspector.trim()) {
      setError(new Error("请填写检查人员"));
      return;
    }
    if (itemText.trim().split("\n").filter(Boolean).length === 0) {
      setError(new Error("至少填写一个检查项目"));
      return;
    }
    if (result === "unqualified" && !issue.trim()) {
      setError(new Error("不合格检查必须填写问题记录"));
      return;
    }
    const items = parseItems(itemText).map((item) => ({ ...item, result }));
    const ok = await run(
      () =>
        createEquipmentCheck(projectId, {
          equipment_id: equipmentId,
          type: type as "daily",
          items,
          inspector: inspector.trim(),
          checked_at: checkedAt || null,
          opinion,
          issue_description: issue,
          idempotency_key: `check-${equipmentId}-${Date.now()}`,
        }),
      "设备检查已记录",
    );
    if (ok) {
      setEquipmentId("");
      setItemText("");
      setIssue("");
    }
  }

  async function submitPlan() {
    setError(null);
    if (!planEquipment) {
      setError(new Error("请选择检查计划设备"));
      return;
    }
    if (!Number(intervalDays) || Number(intervalDays) <= 0) {
      setError(new Error("检查周期必须为正整数天"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentCheckPlan(projectId, {
          equipment_id: planEquipment,
          type: planType as "periodic",
          interval_days: Number(intervalDays),
          next_due: nextDue,
          responsible_person: planOwner,
          idempotency_key: `checkplan-${planEquipment}-${Date.now()}`,
        }),
      "检查计划已创建",
    );
    if (ok) {
      setPlanEquipment("");
    }
  }

  async function convert(checkId: string, target: "fault" | "repair") {
    setError(null);
    const ok = await run(
      () =>
        convertEquipmentCheck(projectId, checkId, {
          target,
          description: "由不合格设备检查生成",
          reporter: "设备管理员",
        }),
      target === "fault" ? "已生成故障记录" : "已生成维修申请",
    );
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">设备检查记录</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="检查设备"
              includeEmpty="请选择设备"
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="检查类型">
            <Select aria-label="检查类型" value={type} options={CHECK_TYPES} onChange={(event) => setType(event.target.value)} />
          </Field>
          <Field label="检查人员" required>
            <TextInput aria-label="检查人员" value={inspector} onChange={(event) => setInspector(event.target.value)} />
          </Field>
          <Field label="检查日期">
            <TextInput aria-label="检查日期" type="datetime-local" value={checkedAt} onChange={(event) => setCheckedAt(event.target.value)} />
          </Field>
          <Field label="检查结果" required>
            <Select
              aria-label="检查结果"
              value={result}
              options={Object.entries(CHECK_RESULT_LABELS).map(([value, label]) => ({ value, label }))}
              onChange={(event) => setResult(event.target.value as EquipmentCheckResult)}
            />
          </Field>
          <Field label="检查意见">
            <TextInput aria-label="检查意见" value={opinion} onChange={(event) => setOpinion(event.target.value)} />
          </Field>
          <Field label="检查项目（每行一项）" required>
            <TextArea aria-label="检查项目" rows={3} value={itemText} onChange={(event) => setItemText(event.target.value)} />
          </Field>
          <Field label="问题记录" required={result === "unqualified"}>
            <TextArea aria-label="问题记录" rows={3} value={issue} onChange={(event) => setIssue(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "保存检查记录"}
        </Button>
        <FormMessage error={error} />
        <p className="text-xs text-muted-foreground">
          设备内部检查不代表法定特种设备检验或专业检测；不合格检查可生成故障或维修申请，不会自动标记为已修复。
        </p>
      </div>

      <Table head={["检查单号", "设备", "类型", "检查时间", "检查人", "结果", "问题", "操作"]}>
        {data.checks.map((check) => (
          <tr key={check.id} className="border-t">
            <td className="p-2 font-mono text-xs">{check.code}</td>
            <td className="p-2">
              {check.equipment_code} {check.equipment_name}
            </td>
            <td className="p-2">{CHECK_TYPE_LABELS[check.type] ?? check.type}</td>
            <td className="p-2">{formatDateTime(check.checked_at)}</td>
            <td className="p-2">{check.inspector}</td>
            <td className="p-2">
              <Pill labelMap={CHECK_RESULT_LABELS} toneMap={CHECK_RESULT_TONES} status={check.result} />
            </td>
            <td className="p-2">{check.issue_description || "-"}</td>
            <td className="space-x-2 p-2">
              {check.result === "unqualified" && !check.fault_id ? (
                <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => void convert(check.id, "fault")}>
                  生成故障
                </Button>
              ) : null}
              {check.result === "unqualified" && !check.repair_id ? (
                <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => void convert(check.id, "repair")}>
                  生成维修申请
                </Button>
              ) : null}
              {check.fault_id ? <span className="text-xs text-muted-foreground">已关联故障</span> : null}
              {check.repair_id ? <span className="text-xs text-muted-foreground">已关联维修</span> : null}
            </td>
          </tr>
        ))}
        {data.checks.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={8}>
              暂无检查记录。
            </td>
          </tr>
        ) : null}
      </Table>

      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">检查计划</h3>
        <div className="grid gap-3 md:grid-cols-5">
          <Field label="设备" required>
            <Select
              aria-label="计划设备"
              includeEmpty="请选择设备"
              value={planEquipment}
              options={options}
              onChange={(event) => setPlanEquipment(event.target.value)}
            />
          </Field>
          <Field label="检查类型">
            <Select aria-label="计划检查类型" value={planType} options={CHECK_TYPES} onChange={(event) => setPlanType(event.target.value)} />
          </Field>
          <Field label="周期（天）" required>
            <TextInput
              aria-label="检查周期"
              type="number"
              min="1"
              value={intervalDays}
              onChange={(event) => setIntervalDays(event.target.value)}
            />
          </Field>
          <Field label="下次检查日期" required>
            <TextInput aria-label="下次检查日期" type="date" value={nextDue} onChange={(event) => setNextDue(event.target.value)} />
          </Field>
          <Field label="责任人">
            <TextInput aria-label="计划责任人" value={planOwner} onChange={(event) => setPlanOwner(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submitPlan()}>
          {saving ? "提交中…" : "创建检查计划"}
        </Button>
      </div>

      <Table head={["计划编号", "设备", "类型", "周期(天)", "下次检查", "责任人", "状态"]}>
        {data.checkPlans.map((plan) => (
          <tr key={plan.id} className="border-t">
            <td className="p-2 font-mono text-xs">{plan.code}</td>
            <td className="p-2">
              {plan.equipment_code} {plan.equipment_name}
            </td>
            <td className="p-2">{CHECK_TYPE_LABELS[plan.type] ?? plan.type}</td>
            <td className="p-2">{plan.interval_days}</td>
            <td className="p-2">{formatDate(plan.next_due)}</td>
            <td className="p-2">{plan.responsible_person || "-"}</td>
            <td className="p-2">{plan.active ? "启用" : "停用"}</td>
          </tr>
        ))}
        {data.checkPlans.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={7}>
              暂无检查计划。
            </td>
          </tr>
        ) : null}
      </Table>
    </div>
  );
}
