"use client";

/** 设备保养、故障管理、维修管理分区。状态流转全部由后端状态机校验。 */

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  acceptEquipmentRepair,
  assignEquipmentRepair,
  cancelEquipmentMaintenance,
  cancelEquipmentRepair,
  completeEquipmentMaintenance,
  createEquipmentFault,
  createEquipmentMaintenancePlan,
  createEquipmentRepair,
  finishEquipmentRepair,
  startEquipmentRepair,
  type EquipmentRepair,
} from "@/lib/api-client";

import { ConfirmButton, DetailPanel, DetailRow, EventTimeline, Field, FormMessage, Pill, Select, Table, TextArea, TextInput } from "./ui";
import {
  FAULT_TYPES,
  FAULT_TYPE_LABELS,
  MAINTENANCE_TYPES,
  MAINTENANCE_TYPE_LABELS,
  RECORD_STATUS_LABELS,
  RECORD_STATUS_TONES,
  REPAIR_STATUS_LABELS,
  REPAIR_STATUS_TONES,
  SEVERITY_LABELS,
  SEVERITY_TONES,
  STATUS_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  nowLocalInput,
  todayIso,
  type DataSectionProps,
} from "./types";

const ACTIVE_STATUSES = ["idle", "in_use", "fault", "maintenance"];

export function EquipmentMaintenanceSection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [type, setType] = useState("routine");
  const [intervalDays, setIntervalDays] = useState("30");
  const [plannedDate, setPlannedDate] = useState(todayIso());
  const [responsible, setResponsible] = useState("");
  const [maintenanceUnit, setMaintenanceUnit] = useState("");
  const [content, setContent] = useState("");
  const [error, setError] = useState<unknown>(null);

  const [completingId, setCompletingId] = useState<string | null>(null);
  const [actualDate, setActualDate] = useState(todayIso());
  const [performer, setPerformer] = useState("");
  const [result, setResult] = useState<"qualified" | "failed">("qualified");
  const [cost, setCost] = useState("0");
  const [completeContent, setCompleteContent] = useState("");
  const [nextDate, setNextDate] = useState("");
  const [faultFound, setFaultFound] = useState(false);

  const options = data.equipment
    .filter((item) => ACTIVE_STATUSES.includes(item.status))
    .map((item) => ({ value: item.id, label: `${item.code} ${item.name}（${STATUS_LABELS[item.status] ?? item.status}）` }));

  async function submitPlan() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择保养设备"));
      return;
    }
    if (!Number(intervalDays) || Number(intervalDays) <= 0) {
      setError(new Error("保养周期必须为正整数天"));
      return;
    }
    if (!plannedDate) {
      setError(new Error("请填写计划保养日期"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentMaintenancePlan(projectId, {
          equipment_id: equipmentId,
          type: type as "routine",
          interval_days: Number(intervalDays),
          planned_date: plannedDate,
          responsible_person: responsible,
          maintenance_unit: maintenanceUnit,
          note: content,
          idempotency_key: `maint-${equipmentId}-${Date.now()}`,
        }),
      "保养计划已创建",
    );
    if (ok) {
      setEquipmentId("");
      setContent("");
    }
  }

  async function submitComplete(id: string) {
    setError(null);
    if (!actualDate) {
      setError(new Error("请填写实际保养日期"));
      return;
    }
    if (!performer.trim()) {
      setError(new Error("请填写保养责任人"));
      return;
    }
    if (Number(cost) < 0) {
      setError(new Error("保养费用不能为负数"));
      return;
    }
    const ok = await run(
      () =>
        completeEquipmentMaintenance(projectId, id, {
          actual_date: actualDate,
          performer: performer.trim(),
          maintenance_unit: maintenanceUnit,
          content: completeContent,
          result,
          cost,
          next_planned_date: nextDate || null,
          fault_found: faultFound,
        }),
      "保养已完成",
    );
    if (ok) {
      setCompletingId(null);
      setCompleteContent("");
      setNextDate("");
      setCost("0");
      setFaultFound(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">保养计划</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="保养设备"
              includeEmpty="请选择设备"
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="保养类型">
            <Select
              aria-label="保养类型"
              value={type}
              options={MAINTENANCE_TYPES}
              onChange={(event) => setType(event.target.value)}
            />
          </Field>
          <Field label="保养周期（天）" required>
            <TextInput aria-label="保养周期" type="number" min="1" value={intervalDays} onChange={(event) => setIntervalDays(event.target.value)} />
          </Field>
          <Field label="计划保养日期" required>
            <TextInput aria-label="计划保养日期" type="date" value={plannedDate} onChange={(event) => setPlannedDate(event.target.value)} />
          </Field>
          <Field label="保养责任人">
            <TextInput aria-label="保养责任人" value={responsible} onChange={(event) => setResponsible(event.target.value)} />
          </Field>
          <Field label="保养单位">
            <TextInput aria-label="保养单位" value={maintenanceUnit} onChange={(event) => setMaintenanceUnit(event.target.value)} />
          </Field>
          <Field label="保养内容">
            <TextArea aria-label="保养内容" rows={2} value={content} onChange={(event) => setContent(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submitPlan()}>
          {saving ? "提交中…" : "创建保养计划"}
        </Button>
        <FormMessage error={error} />
      </div>

      <Table head={["保养单号", "设备", "类型", "计划日期", "状态", "逾期", "费用", "下次保养", "操作"]}>
        {data.maintenances.map((item) => (
          <tr key={item.id} className="border-t">
            <td className="p-2 font-mono text-xs">{item.code}</td>
            <td className="p-2">
              {item.equipment_code} {item.equipment_name}
            </td>
            <td className="p-2">{MAINTENANCE_TYPE_LABELS[item.type] ?? item.type}</td>
            <td className="p-2">{formatDate(item.planned_date)}</td>
            <td className="p-2">
              <Pill labelMap={RECORD_STATUS_LABELS} toneMap={RECORD_STATUS_TONES} status={item.status} />
            </td>
            <td className="p-2">
              {item.overdue ? <Pill labelMap={{ overdue: "已逾期" }} toneMap={{ overdue: "danger" }} status="overdue" /> : "否"}
            </td>
            <td className="p-2">{formatMoney(item.cost)}</td>
            <td className="p-2">{formatDate(item.next_planned_date)}</td>
            <td className="space-x-2 p-2">
              {item.status === "planned" || item.status === "in_progress" ? (
                <>
                  <Button type="button" variant="outline" size="sm" onClick={() => setCompletingId(item.id)}>
                    完成保养
                  </Button>
                  <ConfirmButton
                    label="取消"
                    confirmText={`确认取消保养计划 ${item.code}？取消后计划终止，历史记录保留。`}
                    disabled={saving}
                    onConfirm={() =>
                      run(
                        () => cancelEquipmentMaintenance(projectId, item.id, { operator: "设备管理员", note: "计划取消" }),
                        "保养计划已取消",
                      )
                    }
                  />
                </>
              ) : (
                <span className="text-xs text-muted-foreground">{formatDateTime(item.actual_date)}</span>
              )}
            </td>
          </tr>
        ))}
        {data.maintenances.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={9}>
              暂无保养计划。
            </td>
          </tr>
        ) : null}
      </Table>

      {completingId ? (
        <div role="region" aria-label="完成保养" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">完成保养</h3>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="实际保养日期" required>
              <TextInput aria-label="实际保养日期" type="date" value={actualDate} onChange={(event) => setActualDate(event.target.value)} />
            </Field>
            <Field label="保养责任人" required>
              <TextInput aria-label="完成保养责任人" value={performer} onChange={(event) => setPerformer(event.target.value)} />
            </Field>
            <Field label="保养结果">
              <Select
                aria-label="保养结果"
                value={result}
                options={[
                  { value: "qualified", label: "合格" },
                  { value: "failed", label: "不合格" },
                ]}
                onChange={(event) => setResult(event.target.value as "qualified" | "failed")}
              />
            </Field>
            <Field label="保养费用">
              <TextInput aria-label="保养费用" type="number" step="0.01" min="0" value={cost} onChange={(event) => setCost(event.target.value)} />
            </Field>
            <Field label="下次保养日期">
              <TextInput aria-label="下次保养日期" type="date" value={nextDate} onChange={(event) => setNextDate(event.target.value)} />
            </Field>
            <Field label="保养内容">
              <TextArea aria-label="完成保养内容" rows={2} value={completeContent} onChange={(event) => setCompleteContent(event.target.value)} />
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={faultFound} onChange={(event) => setFaultFound(event.target.checked)} />
              保养中发现故障
            </label>
          </div>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitComplete(completingId)}>
              {saving ? "提交中…" : "确认完成"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setCompletingId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}
      <p className="text-xs text-muted-foreground">
        同一设备不能重复创建冲突的有效保养任务；逾期由后端按计划日期实时计算，修改计划日期不会掩盖历史逾期记录。
      </p>
    </div>
  );
}

export function EquipmentFaultSection({ projectId, data, saving, run }: DataSectionProps) {
  const [equipmentId, setEquipmentId] = useState("");
  const [type, setType] = useState("mechanical");
  const [description, setDescription] = useState("");
  const [discoveredAt, setDiscoveredAt] = useState(nowLocalInput());
  const [discoverer, setDiscoverer] = useState("");
  const [severity, setSeverity] = useState("minor");
  const [impact, setImpact] = useState("");
  const [safetyRisk, setSafetyRisk] = useState("");
  const [suspend, setSuspend] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const options = data.equipment
    .filter((item) => item.status !== "returned" && item.status !== "disabled")
    .map((item) => ({ value: item.id, label: `${item.code} ${item.name}（${STATUS_LABELS[item.status] ?? item.status}）` }));

  async function submit() {
    setError(null);
    if (!equipmentId) {
      setError(new Error("请选择故障设备"));
      return;
    }
    if (!description.trim()) {
      setError(new Error("请填写故障描述"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentFault(projectId, {
          equipment_id: equipmentId,
          type: type as "mechanical",
          description: description.trim(),
          discovered_at: discoveredAt || null,
          discoverer,
          severity: severity as "minor",
          impact,
          safety_risk: safetyRisk,
          suspend_equipment: suspend,
          idempotency_key: `fault-${equipmentId}-${Date.now()}`,
        }),
      "故障已登记",
    );
    if (ok) {
      setEquipmentId("");
      setDescription("");
      setImpact("");
      setSafetyRisk("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">故障登记</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备" required>
            <Select
              aria-label="故障设备"
              includeEmpty="请选择设备"
              value={equipmentId}
              options={options}
              onChange={(event) => setEquipmentId(event.target.value)}
            />
          </Field>
          <Field label="故障类型">
            <Select aria-label="故障类型" value={type} options={FAULT_TYPES} onChange={(event) => setType(event.target.value)} />
          </Field>
          <Field label="严重程度">
            <Select
              aria-label="故障严重程度"
              value={severity}
              options={Object.entries(SEVERITY_LABELS).map(([value, label]) => ({ value, label }))}
              onChange={(event) => setSeverity(event.target.value)}
            />
          </Field>
          <Field label="发现时间">
            <TextInput
              aria-label="故障发现时间"
              type="datetime-local"
              value={discoveredAt}
              onChange={(event) => setDiscoveredAt(event.target.value)}
            />
          </Field>
          <Field label="发现人员">
            <TextInput aria-label="故障发现人员" value={discoverer} onChange={(event) => setDiscoverer(event.target.value)} />
          </Field>
          <Field label="故障描述" required>
            <TextArea aria-label="故障描述" rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
          </Field>
          <Field label="故障影响">
            <TextArea aria-label="故障影响" rows={2} value={impact} onChange={(event) => setImpact(event.target.value)} />
          </Field>
          <Field label="相关安全风险">
            <TextArea aria-label="相关安全风险" rows={2} value={safetyRisk} onChange={(event) => setSafetyRisk(event.target.value)} />
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={suspend} onChange={(event) => setSuspend(event.target.checked)} />
            登记后停用设备
          </label>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "登记故障"}
        </Button>
        <FormMessage error={error} />
      </div>

      <Table head={["故障编号", "设备", "类型", "严重程度", "发现时间", "发现人", "停用", "维修单", "描述", "安全风险"]}>
        {data.faults.map((fault) => (
          <tr key={fault.id} className="border-t">
            <td className="p-2 font-mono text-xs">{fault.code}</td>
            <td className="p-2">
              {fault.equipment_code} {fault.equipment_name}
            </td>
            <td className="p-2">{FAULT_TYPE_LABELS[fault.type] ?? fault.type}</td>
            <td className="p-2">
              <Pill labelMap={SEVERITY_LABELS} toneMap={SEVERITY_TONES} status={fault.severity} />
            </td>
            <td className="p-2">{formatDateTime(fault.discovered_at)}</td>
            <td className="p-2">{fault.discoverer || "-"}</td>
            <td className="p-2">{fault.suspended ? "是" : "否"}</td>
            <td className="p-2">{fault.repair_ids.length ? fault.repair_ids.length : "未报修"}</td>
            <td className="p-2">{fault.description}</td>
            <td className="p-2">{fault.safety_risk || "-"}</td>
          </tr>
        ))}
        {data.faults.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={10}>
              暂无故障记录。
            </td>
          </tr>
        ) : null}
      </Table>
      <p className="text-xs text-muted-foreground">
        故障设备不能继续分配正常使用任务；安全风险只建立引用关系，本阶段不修改安全模块历史记录。
      </p>
    </div>
  );
}

export function EquipmentRepairSection({ projectId, data, saving, run }: DataSectionProps) {
  const [faultId, setFaultId] = useState("");
  const [repairUnit, setRepairUnit] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [detail, setDetail] = useState<EquipmentRepair | null>(null);

  const [assigningId, setAssigningId] = useState<string | null>(null);
  const [assignUnit, setAssignUnit] = useState("");
  const [assignRepairer, setAssignRepairer] = useState("");

  const [finishingId, setFinishingId] = useState<string | null>(null);
  const [endedAt, setEndedAt] = useState(nowLocalInput());
  const [finishContent, setFinishContent] = useState("");
  const [laborCost, setLaborCost] = useState("0");
  const [partsCost, setPartsCost] = useState("0");
  const [partText, setPartText] = useState("");

  const [acceptingId, setAcceptingId] = useState<string | null>(null);
  const [acceptResult, setAcceptResult] = useState<"passed" | "rejected">("passed");
  const [acceptor, setAcceptor] = useState("");
  const [opinion, setOpinion] = useState("");
  const [reason, setReason] = useState("");

  const openFaults = data.faults.filter(
    (fault) => !data.repairs.some((repair) => repair.fault_id === fault.id && repair.status !== "cancelled"),
  );

  async function submitRepair() {
    setError(null);
    if (!faultId) {
      setError(new Error("请选择故障记录"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentRepair(projectId, {
          fault_id: faultId,
          repair_unit: repairUnit,
          idempotency_key: `repair-${faultId}-${Date.now()}`,
        }),
      "维修申请已提交",
    );
    if (ok) {
      setFaultId("");
    }
  }

  async function submitAssign(id: string) {
    setError(null);
    if (!assignUnit.trim()) {
      setError(new Error("请填写维修单位"));
      return;
    }
    const ok = await run(
      () => assignEquipmentRepair(projectId, id, { repair_unit: assignUnit.trim(), repairer: assignRepairer }),
      "维修已派工",
    );
    if (ok) {
      setAssigningId(null);
    }
  }

  async function submitStart(id: string) {
    setError(null);
    const ok = await run(() => startEquipmentRepair(projectId, id, { started_at: nowLocalInput() }), "维修已开始");
  }

  async function submitFinish(id: string) {
    setError(null);
    if (!finishContent.trim()) {
      setError(new Error("请填写维修内容"));
      return;
    }
    if (Number(laborCost) < 0 || Number(partsCost) < 0) {
      setError(new Error("维修费用不能为负数"));
      return;
    }
    const parts = partText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [name = line, quantity = "1"] = line.split(",");
        return { material_id: null, material_code: "", name: name.trim(), quantity: quantity.trim(), unit: "件" };
      });
    const ok = await run(
      () =>
        finishEquipmentRepair(projectId, id, {
          ended_at: endedAt || null,
          content: finishContent.trim(),
          labor_cost: laborCost,
          parts_cost: partsCost,
          parts,
        }),
      "维修已完成，等待验收",
    );
    if (ok) {
      setFinishingId(null);
      setFinishContent("");
      setPartText("");
    }
  }

  async function submitAccept(id: string) {
    setError(null);
    if (!acceptor.trim()) {
      setError(new Error("请填写验收人员"));
      return;
    }
    if (acceptResult === "rejected" && !reason.trim()) {
      setError(new Error("验收不通过必须填写退回原因"));
      return;
    }
    const ok = await run(
      () =>
        acceptEquipmentRepair(projectId, id, {
          result: acceptResult,
          acceptor: acceptor.trim(),
          opinion,
          reason,
        }),
      acceptResult === "passed" ? "维修验收通过，设备恢复可用" : "维修验收不通过，已退回维修",
    );
    if (ok) {
      setAcceptingId(null);
      setReason("");
      setOpinion("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">维修申请</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="故障记录" required>
            <Select
              aria-label="维修故障记录"
              includeEmpty={openFaults.length ? "请选择故障记录" : "暂无可报修故障"}
              value={faultId}
              options={openFaults.map((fault) => ({
                value: fault.id,
                label: `${fault.code} ${fault.equipment_code} ${SEVERITY_LABELS[fault.severity] ?? fault.severity}`,
              }))}
              onChange={(event) => setFaultId(event.target.value)}
            />
          </Field>
          <Field label="维修单位">
            <TextInput aria-label="维修单位" value={repairUnit} onChange={(event) => setRepairUnit(event.target.value)} />
          </Field>
        </div>
        <Button type="button" disabled={saving} onClick={() => void submitRepair()}>
          {saving ? "提交中…" : "提交维修申请"}
        </Button>
        <FormMessage error={error} />
      </div>

      <Table head={["维修单号", "设备", "状态", "维修单位", "维修人", "开始", "结束", "费用", "验收", "操作"]}>
        {data.repairs.map((repair) => (
          <tr key={repair.id} className="border-t">
            <td className="p-2 font-mono text-xs">{repair.code}</td>
            <td className="p-2">
              {repair.equipment_code} {repair.equipment_name}
            </td>
            <td className="p-2">
              <Pill labelMap={REPAIR_STATUS_LABELS} toneMap={REPAIR_STATUS_TONES} status={repair.status} />
            </td>
            <td className="p-2">{repair.repair_unit || "-"}</td>
            <td className="p-2">{repair.repairer || "-"}</td>
            <td className="p-2">{formatDateTime(repair.started_at)}</td>
            <td className="p-2">{formatDateTime(repair.ended_at)}</td>
            <td className="p-2">{formatMoney(repair.cost)}</td>
            <td className="p-2">
              {repair.acceptance_result ? (repair.acceptance_result === "passed" ? "通过" : "不通过") : "-"}
            </td>
            <td className="space-x-2 p-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setDetail(repair)}>
                详情
              </Button>
              {(repair.status === "reported" || repair.status === "returned") ? (
                <Button type="button" variant="outline" size="sm" onClick={() => setAssigningId(repair.id)}>
                  派工
                </Button>
              ) : null}
              {repair.status === "assigned" ? (
                <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => void submitStart(repair.id)}>
                  开始维修
                </Button>
              ) : null}
              {repair.status === "repairing" ? (
                <Button type="button" variant="outline" size="sm" onClick={() => setFinishingId(repair.id)}>
                  维修完成
                </Button>
              ) : null}
              {repair.status === "pending_acceptance" ? (
                <Button type="button" variant="outline" size="sm" onClick={() => setAcceptingId(repair.id)}>
                  验收
                </Button>
              ) : null}
              {(repair.status === "reported" || repair.status === "assigned") ? (
                <ConfirmButton
                  label="取消"
                  confirmText={`确认取消维修单 ${repair.code}？取消后需重新报修。`}
                  disabled={saving}
                  onConfirm={() =>
                    run(() => cancelEquipmentRepair(projectId, repair.id, { operator: "设备管理员" }), "维修单已取消")
                  }
                />
              ) : null}
            </td>
          </tr>
        ))}
        {data.repairs.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={10}>
              暂无维修记录。
            </td>
          </tr>
        ) : null}
      </Table>

      {assigningId ? (
        <div role="region" aria-label="维修派工" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">维修派工</h3>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="维修单位" required>
              <TextInput aria-label="派工维修单位" value={assignUnit} onChange={(event) => setAssignUnit(event.target.value)} />
            </Field>
            <Field label="维修人员">
              <TextInput aria-label="派工维修人员" value={assignRepairer} onChange={(event) => setAssignRepairer(event.target.value)} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitAssign(assigningId)}>
              {saving ? "提交中…" : "确认派工"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setAssigningId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}

      {finishingId ? (
        <div role="region" aria-label="维修完成" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">维修完成</h3>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="维修结束时间">
              <TextInput aria-label="维修结束时间" type="datetime-local" value={endedAt} onChange={(event) => setEndedAt(event.target.value)} />
            </Field>
            <Field label="人工费">
              <TextInput aria-label="人工费" type="number" step="0.01" min="0" value={laborCost} onChange={(event) => setLaborCost(event.target.value)} />
            </Field>
            <Field label="配件费">
              <TextInput aria-label="配件费" type="number" step="0.01" min="0" value={partsCost} onChange={(event) => setPartsCost(event.target.value)} />
            </Field>
            <Field label="维修内容" required>
              <TextArea aria-label="维修内容" rows={2} value={finishContent} onChange={(event) => setFinishContent(event.target.value)} />
            </Field>
            <Field label="更换配件（每行：名称,数量）">
              <TextArea aria-label="更换配件" rows={2} value={partText} onChange={(event) => setPartText(event.target.value)} />
            </Field>
          </div>
          <p className="text-xs text-muted-foreground">配件仅记录名称与数量，不扣减物料库存。</p>
          <div className="flex gap-2">
            <Button type="button" disabled={saving} onClick={() => void submitFinish(finishingId)}>
              {saving ? "提交中…" : "确认完成"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setFinishingId(null)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}

      {acceptingId ? (
        <div role="region" aria-label="维修验收" className="space-y-3 rounded-lg border p-3">
          <h3 className="font-medium">维修验收</h3>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="验收结果" required>
              <Select
                aria-label="维修验收结果"
                value={acceptResult}
                options={[
                  { value: "passed", label: "验收通过" },
                  { value: "rejected", label: "验收不通过" },
                ]}
                onChange={(event) => setAcceptResult(event.target.value as "passed" | "rejected")}
              />
            </Field>
            <Field label="验收人员" required>
              <TextInput aria-label="维修验收人员" value={acceptor} onChange={(event) => setAcceptor(event.target.value)} />
            </Field>
            <Field label="验收意见">
              <TextInput aria-label="维修验收意见" value={opinion} onChange={(event) => setOpinion(event.target.value)} />
            </Field>
            <Field label="退回原因" required={acceptResult === "rejected"}>
              <TextInput aria-label="维修退回原因" value={reason} onChange={(event) => setReason(event.target.value)} />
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

      {detail ? (
        <DetailPanel title={`维修单 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="设备">
            {detail.equipment_code} {detail.equipment_name}
          </DetailRow>
          <DetailRow label="关联故障">{detail.fault_code}</DetailRow>
          <DetailRow label="维修内容">{detail.content || "-"}</DetailRow>
          <DetailRow label="更换配件">
            {detail.parts.length
              ? detail.parts.map((part) => `${part.name}×${part.quantity}${part.unit}`).join("、")
              : "-"}
          </DetailRow>
          <DetailRow label="人工费">{formatMoney(detail.labor_cost)}</DetailRow>
          <DetailRow label="配件费">{formatMoney(detail.parts_cost)}</DetailRow>
          <DetailRow label="维修费用">{formatMoney(detail.cost)}</DetailRow>
          <DetailRow label="验收意见">{detail.acceptance_opinion || "-"}</DetailRow>
          <EventTimeline events={detail.status_events} />
        </DetailPanel>
      ) : null}
      <p className="text-xs text-muted-foreground">
        状态流转：已报修 → 已派工 → 维修中 → 待验收 → 已完成；验收不通过退回维修；验收通过后才允许恢复使用。
      </p>
    </div>
  );
}
