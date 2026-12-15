"use client";

/** 考勤登记/更正、月度考勤汇总与请假审批分区。 */

import { useState } from "react";

import {
  approveLaborLeave,
  correctLaborAttendance,
  createLaborAttendance,
  createLaborLeave,
  type LaborAttendanceInput,
  type LaborAttendanceStatus,
  type LaborLeaveInput,
  type LaborLeaveType,
} from "@/lib/api-client";

import {
  ATTENDANCE_STATUS_OPTIONS,
  LEAVE_TYPE_OPTIONS,
  labelOf,
  personName,
  textValue,
  uniquePersonOptions,
  ATTENDANCE_STATUS_LABELS,
  LEAVE_TYPE_LABELS,
  RESULT_LABELS,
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
  TextareaField,
  monthOf as monthValue,
  today,
} from "./ui";

const STATUS_OPTIONS = ATTENDANCE_STATUS_OPTIONS;

export function LaborAttendanceSection({ projectId, data, saving, run }: DataSectionProps) {
  const [personId, setPersonId] = useState("");
  const [attendanceDate, setAttendanceDate] = useState(today());
  const [status, setStatus] = useState<LaborAttendanceStatus>("normal");
  const [checkIn, setCheckIn] = useState("");
  const [checkOut, setCheckOut] = useState("");
  const [note, setNote] = useState("");
  const [correctingId, setCorrectingId] = useState<string | null>(null);
  const [correctStatus, setCorrectStatus] = useState<LaborAttendanceStatus>("normal");
  const [correctReason, setCorrectReason] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  async function submit() {
    setError(null);
    setSuccess("");
    if (!personId || !attendanceDate) {
      setError(new Error("请选择考勤人员与考勤日期"));
      return;
    }
    const input: LaborAttendanceInput = {
      person_id: personId,
      attendance_date: attendanceDate,
      status,
      check_in: checkIn,
      check_out: checkOut,
      late: status === "late" || status === "late_and_early",
      early_leave: status === "early_leave" || status === "late_and_early",
      absent: status === "absent",
      overtime_hours: status === "overtime" ? "1" : "0",
      source: "manual",
      note,
    };
    const ok = await run(() => createLaborAttendance(projectId, input), "考勤已登记");
    if (ok) {
      setSuccess("考勤已登记");
      setPersonId("");
      setNote("");
    }
  }

  async function submitCorrection() {
    setError(null);
    setSuccess("");
    if (!correctingId || !correctReason.trim()) {
      setError(new Error("请填写更正原因"));
      return;
    }
    const ok = await run(
      () =>
        correctLaborAttendance(projectId, correctingId, {
          status: correctStatus,
          reason: correctReason.trim(),
          operator: "项目管理员",
        }),
      "考勤更正已提交",
    );
    if (ok) {
      setSuccess("考勤更正已提交");
      setCorrectingId(null);
      setCorrectReason("");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="考勤管理" description="更正以追加记录方式保存，不覆盖原始考勤数据。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
          <SelectField
            label="考勤人员"
            value={personId}
            includeEmpty="请选择人员"
            options={uniquePersonOptions(data.persons)}
            onChange={setPersonId}
          />
          <Field label="考勤日期" required>
            <Input
              aria-label="考勤日期"
              type="date"
              value={attendanceDate}
              onChange={(event) => setAttendanceDate(event.target.value)}
            />
          </Field>
          <SelectField label="考勤状态" value={status} options={STATUS_OPTIONS} onChange={(value) => setStatus(value as LaborAttendanceStatus)} />
          <Field label="上班打卡">
            <Input aria-label="上班打卡" value={checkIn} onChange={(event) => setCheckIn(event.target.value)} />
          </Field>
          <Field label="下班打卡">
            <Input aria-label="下班打卡" value={checkOut} onChange={(event) => setCheckOut(event.target.value)} />
          </Field>
          <Field label="备注">
            <Input aria-label="备注" value={note} onChange={(event) => setNote(event.target.value)} />
          </Field>
          <div className="flex items-end">
            <ActionButton label="登记考勤" busy={saving} onAction={submit} />
          </div>
        </div>

        {correctingId ? (
          <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-4">
            <SelectField label="更正状态" value={correctStatus} options={STATUS_OPTIONS} onChange={(value) => setCorrectStatus(value as LaborAttendanceStatus)} />
            <Field label="更正原因" required>
              <Input aria-label="更正原因" value={correctReason} onChange={(event) => setCorrectReason(event.target.value)} />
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

      <Panel title="考勤明细">
        <Table head={["考勤单号", "人员", "日期", "状态", "上班", "下班", "工时", "来源", "操作"]}>
          {data.attendance.map((record) => (
            <tr key={record.id} className="border-t">
              <td className="p-2 font-mono text-xs">{record.code}</td>
              <td className="p-2">{record.person_name || personName(record.person_id, data.persons)}</td>
              <td className="p-2">{record.attendance_date}</td>
              <td className="p-2">{labelOf(ATTENDANCE_STATUS_LABELS, record.status)}</td>
              <td className="p-2">{record.check_in || "-"}</td>
              <td className="p-2">{record.check_out || "-"}</td>
              <td className="p-2">{record.overtime_hours ?? "-"}</td>
              <td className="p-2">{textValue(record.source)}</td>
              <td className="p-2">
                <ActionButton
                  label="更正"
                  busyLabel="更正"
                  variant="outline"
                  disabled={saving}
                  onAction={() => {
                    setCorrectingId(record.id);
                    setCorrectStatus(record.status);
                    setCorrectReason("");
                    setError(null);
                    setSuccess("");
                  }}
                />
              </td>
            </tr>
          ))}
          {data.attendance.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={9}>
                暂无考勤记录。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborMonthlyAttendanceSection({ data }: DataSectionProps) {
  const [month, setMonth] = useState(monthValue(today()));
  const [exportMessage, setExportMessage] = useState("");

  const rows = data.attendance.filter((record) => monthValue(record.attendance_date) === month);
  const grouped = new Map<string, typeof rows>();
  rows.forEach((record) => {
    const list = grouped.get(record.person_id) ?? [];
    list.push(record);
    grouped.set(record.person_id, list);
  });

  return (
    <div className="space-y-4">
      <Panel title="月度考勤" description="月报由当前项目已加载的考勤接口数据汇总，不内置任何示例考勤。">
        <div className="flex flex-wrap items-end gap-3 rounded-lg border p-3">
          <Field label="汇总月份">
            <Input
              aria-label="汇总月份"
              type="month"
              value={month}
              onChange={(event) => setMonth(event.target.value || monthValue(today()))}
            />
          </Field>
          <ActionButton
            label="导出月份"
            busyLabel="导出月份"
            variant="outline"
            onAction={() => setExportMessage("导出功能仅演示")}
          />
          {exportMessage ? (
            <p role="status" className="text-sm text-muted-foreground">
              {exportMessage}
            </p>
          ) : null}
        </div>

        <Table ariaLabel="月度考勤汇总" head={["人员", "出勤天数", "正常", "迟到", "早退", "缺勤", "请假", "加班小时"]}>
          {Array.from(grouped.entries()).map(([personId, records]) => (
            <tr key={personId} className="border-t">
              <td className="p-2">{personName(personId, data.persons)}</td>
              <td className="p-2">{records.length}</td>
              <td className="p-2">{records.filter((item) => item.status === "normal").length}</td>
              <td className="p-2">{records.filter((item) => item.status === "late" || item.status === "late_and_early").length}</td>
              <td className="p-2">{records.filter((item) => item.status === "early_leave" || item.status === "late_and_early").length}</td>
              <td className="p-2">{records.filter((item) => item.status === "absent").length}</td>
              <td className="p-2">{records.filter((item) => item.status === "leave").length}</td>
              <td className="p-2">
                {records.reduce((sum, item) => sum + (Number(item.overtime_hours) || 0), 0).toFixed(2)}
              </td>
            </tr>
          ))}
          {grouped.size === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={8}>
                {month} 暂无考勤汇总。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborLeaveSection({ projectId, data, saving, run }: DataSectionProps) {
  const [personId, setPersonId] = useState("");
  const [leaveType, setLeaveType] = useState<LaborLeaveType>("personal");
  const [startDate, setStartDate] = useState(today());
  const [endDate, setEndDate] = useState(today());
  const [reason, setReason] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  async function submit() {
    setError(null);
    setSuccess("");
    if (!personId || !startDate || !endDate) {
      setError(new Error("请选择请假人员与请假日期"));
      return;
    }
    const input: LaborLeaveInput = {
      person_id: personId,
      leave_type: leaveType,
      start_date: startDate,
      end_date: endDate,
      hours: "0",
      reason,
      apply_date: today(),
      idempotency_key: `leave-${Date.now()}`,
    };
    const ok = await run(() => createLaborLeave(projectId, input), "请假申请已提交");
    if (ok) {
      setSuccess("请假申请已提交");
      setPersonId("");
      setReason("");
    }
  }

  async function approve(leaveId: string, result: "approved" | "rejected") {
    setError(null);
    setSuccess("");
    const ok = await run(
      () =>
        approveLaborLeave(projectId, leaveId, {
          result,
          approver: "项目管理员",
          opinion: result === "approved" ? "同意" : "不同意",
        }),
      result === "approved" ? "请假已审批通过" : "请假已驳回",
    );
    if (ok) setSuccess(result === "approved" ? "请假已审批通过" : "请假已驳回");
  }

  return (
    <div className="space-y-4">
      <Panel title="请假管理" description="审批通过会同步生成请假状态考勤；驳回动作需二次确认。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
          <SelectField
            label="请假人员"
            value={personId}
            includeEmpty="请选择人员"
            options={uniquePersonOptions(data.persons)}
            onChange={setPersonId}
          />
          <SelectField label="请假类型" value={leaveType} options={LEAVE_TYPE_OPTIONS} onChange={(value) => setLeaveType(value as LaborLeaveType)} />
          <Field label="开始日期" required>
            <Input aria-label="开始日期" type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
          </Field>
          <Field label="结束日期" required>
            <Input aria-label="结束日期" type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
          </Field>
          <TextareaField label="请假事由" value={reason} onChange={setReason} placeholder="请输入请假事由" />
          <div className="flex items-end">
            <ActionButton label="提交请假" busy={saving} onAction={submit} />
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="请假记录">
        <Table head={["请假单号", "人员", "类型", "开始日期", "结束日期", "事由", "状态", "操作"]}>
          {data.leaves.map((leave) => (
            <tr key={leave.id} className="border-t">
              <td className="p-2 font-mono text-xs">{leave.code}</td>
              <td className="p-2">{personName(leave.person_id, data.persons)}</td>
              <td className="p-2">{labelOf(LEAVE_TYPE_LABELS, leave.leave_type)}</td>
              <td className="p-2">{leave.start_date}</td>
              <td className="p-2">{leave.end_date}</td>
              <td className="p-2">{leave.reason || "-"}</td>
              <td className="p-2">{labelOf(RESULT_LABELS, leave.status)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ConfirmButton
                    label="审批"
                    confirmText="确认审批通过该请假申请？"
                    disabled={saving || leave.status !== "pending"}
                    onConfirm={() => approve(leave.id, "approved")}
                  />
                  <ConfirmButton
                    label="驳回"
                    confirmText="确认驳回该请假申请？"
                    disabled={saving || leave.status !== "pending"}
                    onConfirm={() => approve(leave.id, "rejected")}
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.leaves.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={8}>
                暂无请假记录。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}
