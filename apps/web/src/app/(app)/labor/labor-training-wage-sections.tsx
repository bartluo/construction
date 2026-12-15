"use client";

/** 教育培训、安全交底与工资台账分区。 */

import { useState } from "react";

import {
  advanceLaborWage,
  correctLaborWage,
  createLaborTraining,
  createLaborWage,
  deleteLaborWage,
  recordLaborTraining,
  updateLaborWage,
  type LaborTrainingInput,
  type LaborTrainingType,
  type LaborWageInput,
} from "@/lib/api-client";

import {
  TRAINING_RESULT_LABELS,
  TRAINING_TYPE_LABELS,
  WAGE_STATUS_LABELS,
  labelOf,
  moneyOrZero,
  personName,
  textValue,
  uniquePersonOptions,
  type DataSectionProps,
} from "./types";
import {
  ActionButton,
  ConfirmButton,
  ErrorText,
  Field,
  Input,
  Panel,
  SelectField,
  SuccessText,
  Table,
  formatMoney as moneyFormat,
  today,
} from "./ui";

const EMPTY_TRAINING: LaborTrainingInput = {
  name: "",
  type: "safety",
  content: "",
  location: "",
  training_date: "",
  lecturer: "",
  duration_hours: "0",
  wbs_task_id: null,
  safety_training_id: null,
  note: "",
  idempotency_key: "",
};

const EMPTY_WAGE: LaborWageInput = {
  person_id: "",
  month: "",
  method: "monthly",
  work_days: "0",
  hours: "0",
  quantity: "0",
  base_amount: "0",
  overtime_amount: "0",
  bonus: "0",
  deduction: "0",
  note: "",
  idempotency_key: "",
};

function money(value: string | number | null | undefined): string {
  return moneyFormat(moneyOrZero(value));
}

export function LaborTrainingSection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<LaborTrainingInput>(EMPTY_TRAINING);
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");
  const [activeTrainingId, setActiveTrainingId] = useState("");
  const [participantId, setParticipantId] = useState("");
  const [participantResult, setParticipantResult] = useState("completed");
  const [trainingDate, setTrainingDate] = useState(today());

  function update<K extends keyof LaborTrainingInput>(key: K, value: LaborTrainingInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    setError(null);
    setSuccess("");
    if (!form.name.trim()) {
      setError(new Error("培训名称不能为空"));
      return;
    }
    const ok = await run(
      () =>
        createLaborTraining(projectId, {
          ...form,
          name: form.name.trim(),
          training_date: form.training_date || trainingDate,
          idempotency_key: `training-${Date.now()}`,
        }),
      "培训计划已创建",
    );
    if (ok) {
      setForm(EMPTY_TRAINING);
      setSuccess("培训计划已创建");
    }
  }

  async function submitParticipant() {
    setError(null);
    setSuccess("");
    if (!activeTrainingId || !participantId) {
      setError(new Error("请选择参训人员"));
      return;
    }
    const ok = await run(
      () =>
        recordLaborTraining(projectId, activeTrainingId, {
          participants: [
            {
              person_id: participantId,
              attended: participantResult !== "pending",
              passed: participantResult === "completed",
              result: participantResult,
            },
          ],
        }),
      "培训参加结果已登记",
    );
    if (ok) {
      setSuccess("培训参加结果已登记");
      setActiveTrainingId("");
      setParticipantId("");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="教育培训" description="培训计划与参加结果均来自后端；已完成/不合格结果按接口状态保存。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
          <Field label="培训名称" required>
            <Input aria-label="培训名称" value={form.name} onChange={(event) => update("name", event.target.value)} />
          </Field>
          <SelectField label="培训类型" value={form.type ?? "safety"} options={Object.entries(TRAINING_TYPE_LABELS).filter(([value]) => value !== "disclosure").map(([value, label]) => ({ value, label }))} onChange={(value) => update("type", value as LaborTrainingType)} />
          <Field label="培训日期">
            <Input
              aria-label="培训日期"
              type="date"
              value={form.training_date ?? ""}
              onChange={(event) => update("training_date", event.target.value)}
            />
          </Field>
          <Field label="培训地点">
            <Input aria-label="培训地点" value={form.location} onChange={(event) => update("location", event.target.value)} />
          </Field>
          <div className="flex items-end">
            <ActionButton label="创建培训" busy={saving} onAction={submit} />
          </div>
        </div>

        {activeTrainingId ? (
          <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-4">
            <SelectField
              label="参训人员"
              value={participantId}
              includeEmpty="请选择人员"
              options={uniquePersonOptions(data.persons)}
              onChange={setParticipantId}
            />
            <SelectField
              label="参加结果"
              value={participantResult}
              options={Object.entries(TRAINING_RESULT_LABELS).map(([value, label]) => ({ value, label }))}
              onChange={setParticipantResult}
            />
            <Field label="登记日期">
              <Input aria-label="登记日期" type="date" value={trainingDate} onChange={(event) => setTrainingDate(event.target.value)} />
            </Field>
            <div className="flex items-end gap-2">
              <ActionButton label="保存参加结果" busy={saving} onAction={submitParticipant} />
              <ActionButton
                label="取消"
                busyLabel="取消"
                variant="outline"
                onAction={() => setActiveTrainingId("")}
              />
            </div>
          </div>
        ) : null}

        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="培训清单">
        <Table head={["培训编码", "名称", "类型", "日期", "地点", "参加人数", "操作"]}>
          {data.trainings
            .filter((training) => training.type !== "disclosure")
            .map((training) => (
              <tr key={training.id} className="border-t">
                <td className="p-2 font-mono text-xs">{training.code}</td>
                <td className="p-2">{training.name}</td>
                <td className="p-2">{labelOf(TRAINING_TYPE_LABELS, training.type)}</td>
                <td className="p-2">{training.training_date || "-"}</td>
                <td className="p-2">{training.location || "-"}</td>
                <td className="p-2">{training.participants?.length ?? 0}</td>
                <td className="p-2">
                  <ActionButton
                    label="登记参加结果"
                    busyLabel="登记参加结果"
                    variant="outline"
                    disabled={saving}
                    onAction={() => {
                      setActiveTrainingId(training.id);
                      setError(null);
                      setSuccess("");
                    }}
                  />
                </td>
              </tr>
            ))}
          {data.trainings.filter((training) => training.type !== "disclosure").length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={7}>
                暂无培训计划。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborDisclosureSection({ projectId, data, saving, run }: DataSectionProps) {
  const [topic, setTopic] = useState("");
  const [disclosureDate, setDisclosureDate] = useState(today());
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");
  const disclosures = data.trainings.filter((training) => training.type === "disclosure");

  async function submit() {
    setError(null);
    setSuccess("");
    if (!topic.trim() || !disclosureDate) {
      setError(new Error("交底主题与交底日期不能为空"));
      return;
    }
    const ok = await run(
      () =>
        createLaborTraining(projectId, {
          ...EMPTY_TRAINING,
          name: topic.trim(),
          type: "disclosure",
          content: "安全交底登记",
          training_date: disclosureDate,
          idempotency_key: `disclosure-${Date.now()}`,
        }),
      "安全交底已登记",
    );
    if (ok) {
      setSuccess("安全交底已登记");
      setTopic("");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="安全交底" description="仅展示类型为 disclosure 的交底记录，与普通培训分区隔离。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-4">
          <Field label="交底主题" required>
            <Input aria-label="交底主题" value={topic} onChange={(event) => setTopic(event.target.value)} />
          </Field>
          <Field label="交底日期" required>
            <Input
              aria-label="交底日期"
              type="date"
              value={disclosureDate}
              onChange={(event) => setDisclosureDate(event.target.value)}
            />
          </Field>
          <div className="flex items-end">
            <ActionButton label="登记安全交底" busy={saving} onAction={submit} />
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="安全交底清单">
        <Table head={["交底编码", "主题", "交底日期", "状态", "参加人数"]}>
          {disclosures.map((training) => (
            <tr key={training.id} className="border-t">
              <td className="p-2 font-mono text-xs">{training.code}</td>
              <td className="p-2">{training.name}</td>
              <td className="p-2">{training.training_date || "-"}</td>
              <td className="p-2">{textValue(training.result)}</td>
              <td className="p-2">{Array.isArray(training.participants) ? training.participants.length : 0}</td>
            </tr>
          ))}
          {disclosures.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={5}>
                暂无安全交底记录。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborWageSection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<LaborWageInput>(EMPTY_WAGE);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [correctingId, setCorrectingId] = useState<string | null>(null);
  const [correctionReason, setCorrectionReason] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  function update<K extends keyof LaborWageInput>(key: K, value: LaborWageInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    setError(null);
    setSuccess("");
    if (!form.person_id || !form.month) {
      setError(new Error("请选择工资人员与工资月份"));
      return;
    }
    const ok = await run(async () => {
      if (editingId) {
        await updateLaborWage(projectId, editingId, {
          base_amount: form.base_amount,
          overtime_amount: form.overtime_amount,
          bonus: form.bonus,
          deduction: form.deduction,
          note: form.note,
        });
      } else {
        await createLaborWage(projectId, {
          ...form,
          idempotency_key: `wage-${Date.now()}`,
        });
      }
    }, editingId ? "工资记录已更新" : "工资记录已生成");
    if (ok) {
      setForm(EMPTY_WAGE);
      setEditingId(null);
      setSuccess(editingId ? "工资记录已更新" : "工资记录已生成");
    }
  }

  async function submitCorrection() {
    setError(null);
    setSuccess("");
    if (!correctingId || !correctionReason.trim()) {
      setError(new Error("请填写更正原因"));
      return;
    }
    const ok = await run(
      () =>
        correctLaborWage(projectId, correctingId, {
          patch: {
            base_amount: form.base_amount,
            overtime_amount: form.overtime_amount,
            bonus: form.bonus,
            deduction: form.deduction,
          },
          reason: correctionReason.trim(),
          operator: "项目管理员",
        }),
      "工资更正已提交",
    );
    if (ok) {
      setCorrectingId(null);
      setCorrectionReason("");
      setForm(EMPTY_WAGE);
      setSuccess("工资更正已提交");
    }
  }

  async function advance(wageId: string, action: string, message: string) {
    setError(null);
    setSuccess("");
    const ok = await run(() => advanceLaborWage(projectId, wageId, action, { operator: "项目管理员", note: message }), message);
    if (ok) setSuccess(message);
  }

  return (
    <div className="space-y-4">
      <Panel title="工资台账" description="金额按元录入并由前端统一格式化为两位小数；支付状态只能沿后端状态机流转。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-7">
          <SelectField
            label="工资人员"
            value={form.person_id}
            includeEmpty="请选择人员"
            options={uniquePersonOptions(data.persons)}
            onChange={(value) => update("person_id", value)}
            disabled={editingId !== null}
          />
          <Field label="工资月份" required>
            <Input
              aria-label="工资月份"
              type="month"
              value={form.month}
              disabled={editingId !== null}
              onChange={(event) => update("month", event.target.value)}
            />
          </Field>
          <Field label="基础工资">
            <Input aria-label="基础工资" inputMode="decimal" value={form.base_amount} onChange={(event) => update("base_amount", event.target.value)} />
          </Field>
          <Field label="加班工资">
            <Input aria-label="加班工资" inputMode="decimal" value={form.overtime_amount} onChange={(event) => update("overtime_amount", event.target.value)} />
          </Field>
          <Field label="奖金">
            <Input aria-label="奖金" inputMode="decimal" value={form.bonus} onChange={(event) => update("bonus", event.target.value)} />
          </Field>
          <Field label="扣款">
            <Input aria-label="扣款" inputMode="decimal" value={form.deduction} onChange={(event) => update("deduction", event.target.value)} />
          </Field>
          <div className="flex items-end gap-2">
            <ActionButton label={editingId ? "保存修改" : "生成工资记录"} busy={saving} onAction={submit} />
            {editingId ? (
              <ActionButton
                label="取消编辑"
                busyLabel="取消编辑"
                variant="outline"
                onAction={() => {
                  setEditingId(null);
                  setForm(EMPTY_WAGE);
                }}
              />
            ) : null}
          </div>
        </div>

        {correctingId ? (
          <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
            <Field label="更正原因" required>
              <Input aria-label="更正原因" value={correctionReason} onChange={(event) => setCorrectionReason(event.target.value)} />
            </Field>
            <Field label="更正后基础工资">
              <Input aria-label="更正后基础工资" value={form.base_amount} onChange={(event) => update("base_amount", event.target.value)} />
            </Field>
            <Field label="更正后扣款">
              <Input aria-label="更正后扣款" value={form.deduction} onChange={(event) => update("deduction", event.target.value)} />
            </Field>
            <div className="flex items-end gap-2">
              <ActionButton label="提交更正" busy={saving} onAction={submitCorrection} />
              <ActionButton
                label="取消更正"
                busyLabel="取消更正"
                variant="outline"
                onAction={() => setCorrectingId(null)}
              />
            </div>
          </div>
        ) : null}

        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="工资记录">
        <Table head={["工资单号", "人员", "月份", "基础工资", "加班工资", "奖金", "扣款", "实发金额", "状态", "操作"]}>
          {data.wages.map((wage) => (
            <tr key={wage.id} className="border-t">
              <td className="p-2 font-mono text-xs">{wage.code}</td>
              <td className="p-2">{personName(wage.person_id, data.persons)}</td>
              <td className="p-2">{wage.month}</td>
              <td className="p-2">{money(wage.base_amount)}</td>
              <td className="p-2">{money(wage.overtime_amount)}</td>
              <td className="p-2">{money(wage.bonus)}</td>
              <td className="p-2">{money(wage.deduction)}</td>
              <td className="p-2">{money(wage.net_amount)}</td>
              <td className="p-2">{labelOf(WAGE_STATUS_LABELS, wage.status)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ActionButton
                    label="提交确认"
                    busyLabel="提交确认"
                    variant="outline"
                    disabled={saving || wage.status !== "draft"}
                    onAction={() => advance(wage.id, "submit", "工资记录已提交确认")}
                  />
                  <ActionButton
                    label="确认"
                    busyLabel="确认"
                    variant="outline"
                    disabled={saving || wage.status !== "pending_confirm"}
                    onAction={() => advance(wage.id, "confirm", "工资记录已确认")}
                  />
                  <ActionButton
                    label="申请支付"
                    busyLabel="申请支付"
                    variant="outline"
                    disabled={saving || wage.status !== "confirmed"}
                    onAction={() => advance(wage.id, "request_payment", "工资支付申请已提交")}
                  />
                  <ActionButton
                    label="支付"
                    busyLabel="支付"
                    variant="outline"
                    disabled={saving || wage.status !== "pending_payment"}
                    onAction={() => advance(wage.id, "pay", "工资已支付")}
                  />
                  <ConfirmButton
                    label="作废"
                    confirmText="确认作废该工资记录？"
                    disabled={saving || wage.status === "paid" || wage.status === "cancelled"}
                    onConfirm={() => advance(wage.id, "cancel", "工资记录已作废")}
                  />
                  <ConfirmButton
                    label="删除"
                    confirmText="确认删除该工资记录？此操作不可恢复。"
                    disabled={saving || wage.status === "paid"}
                    onConfirm={() => run(() => deleteLaborWage(projectId, wage.id), "工资记录已删除")}
                  />
                  <ActionButton
                    label="编辑"
                    busyLabel="编辑"
                    variant="outline"
                    disabled={saving || wage.status !== "draft"}
                    onAction={() => {
                      setEditingId(wage.id);
                      setForm({
                        ...EMPTY_WAGE,
                        person_id: wage.person_id,
                        month: wage.month,
                        method: wage.method,
                        base_amount: wage.base_amount,
                        overtime_amount: wage.overtime_amount,
                        bonus: wage.bonus,
                        deduction: wage.deduction,
                        note: wage.note,
                      });
                    }}
                  />
                  <ActionButton
                    label="更正"
                    busyLabel="更正"
                    variant="outline"
                    disabled={saving || wage.status === "paid"}
                    onAction={() => {
                      setCorrectingId(wage.id);
                      setCorrectionReason("");
                      setForm({
                        ...EMPTY_WAGE,
                        person_id: wage.person_id,
                        month: wage.month,
                        base_amount: wage.base_amount,
                        overtime_amount: wage.overtime_amount,
                        bonus: wage.bonus,
                        deduction: wage.deduction,
                      });
                    }}
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.wages.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={10}>
                暂无工资记录。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}
