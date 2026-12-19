"use client";

/** 人员档案、班组、人员进退场与工种证书分区。 */

import { useEffect, useState } from "react";

import {
  acceptLaborEntry,
  acceptLaborExit,
  assignTeamMember,
  changeTeamLeader,
  createLaborCertificate,
  createLaborEntry,
  createLaborExit,
  createLaborPerson,
  createLaborTeam,
  disableLaborPerson,
  getLaborTeam,
  listTeamHistory,
  listTeamMembers,
  transferOutTeamMember,
  updateLaborCertificate,
  updateLaborPerson,
  updateLaborTeam,
  verifyLaborCertificate,
  type LaborCertificateInput,
  type LaborCertificateType,
  type LaborEntryInput,
  type LaborExitInput,
  type LaborPersonInput,
  type LaborTeamInput,
  type SiteLogLaborUsage,
} from "@/lib/api-client";

import {
  CERTIFICATE_TYPE_OPTIONS,
  companyName,
  labelOf,
  maskedValue,
  personName,
  personStatusLabel,
  TEAM_STATUS_LABELS,
  teamName,
  textValue,
  uniquePersonOptions,
  VERIFY_STATUS_LABELS,
  RESULT_LABELS,
  type DataSectionProps,
} from "./types";
import {
  ActionButton,
  ConfirmButton,
  ErrorText,
  Field,
  Input,
  MaskedText,
  Panel,
  SelectField,
  SuccessText,
  Table,
} from "./ui";

const EMPTY_PERSON: LaborPersonInput = {
  name: "",
  gender: "other",
  phone: "",
  id_number: "",
  unit: "",
  company_id: null,
  team_id: null,
  trade: "",
  position: "",
  skill_level: "",
  contact: "",
  emergency_phone: "",
  note: "",
  attachments: [],
  idempotency_key: "",
};

const EMPTY_TEAM: LaborTeamInput = {
  name: "",
  company_id: null,
  leader: "",
  trade: "",
  work_area: "",
  planned_count: 0,
  note: "",
  idempotency_key: "",
};

const EMPTY_CERTIFICATE: LaborCertificateInput = {
  person_id: "",
  name: "",
  number: "",
  issuer: "",
  type: "other",
  level: "",
  issued_date: "",
  expiry_date: "",
  note: "",
  attachments: [],
  idempotency_key: "",
};

export function LaborPersonSection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<LaborPersonInput>(EMPTY_PERSON);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  function update<K extends keyof LaborPersonInput>(key: K, value: LaborPersonInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    setError(null);
    setSuccess("");
    if (!form.name.trim()) {
      setError(new Error("姓名不能为空"));
      return;
    }
    const ok = await run(async () => {
      if (editingId) {
        await updateLaborPerson(projectId, editingId, {
          name: form.name.trim(),
          phone: form.phone,
          id_number: form.id_number,
          unit: form.unit,
          company_id: form.company_id,
          trade: form.trade,
          position: form.position,
          skill_level: form.skill_level,
          contact: form.contact,
          emergency_phone: form.emergency_phone,
          note: form.note,
        });
      } else {
        await createLaborPerson(projectId, {
          ...form,
          name: form.name.trim(),
          idempotency_key: `person-${Date.now()}`,
        });
      }
    }, editingId ? "人员档案已更新" : "人员档案已创建");
    if (ok) {
      setForm(EMPTY_PERSON);
      setEditingId(null);
      setSuccess(editingId ? "人员档案已更新" : "人员档案已创建");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="人员档案" description="身份证号与手机号由后端脱敏，表格不会展示原始值。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
          <Field label="姓名" required>
            <Input aria-label="姓名" value={form.name} onChange={(event) => update("name", event.target.value)} />
          </Field>
          <Field label="身份证号">
            <Input
              aria-label="身份证号"
              value={form.id_number}
              placeholder={editingId ? "如需修改请重新输入" : ""}
              onChange={(event) => update("id_number", event.target.value)}
            />
          </Field>
          <Field label="手机号">
            <Input
              aria-label="手机号"
              value={form.phone}
              placeholder={editingId ? "如需修改请重新输入" : ""}
              onChange={(event) => update("phone", event.target.value)}
            />
          </Field>
          <Field label="工种">
            <Input aria-label="工种" value={form.trade} onChange={(event) => update("trade", event.target.value)} />
          </Field>
          <SelectField
            label="劳务公司"
            ariaLabel="劳务公司"
            value={form.company_id ?? ""}
            includeEmpty="未分配"
            options={data.companies.map((company) => ({ value: company.id, label: company.name }))}
            onChange={(value) => update("company_id", value || null)}
          />
          <div className="flex items-end gap-2">
            <ActionButton label={editingId ? "更新人员" : "创建人员"} busy={saving} onAction={submit} />
            {editingId ? (
              <ActionButton
                label="取消编辑"
                busyLabel="取消编辑"
                variant="outline"
                onAction={() => {
                  setEditingId(null);
                  setForm(EMPTY_PERSON);
                }}
              />
            ) : null}
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="人员清单">
        <Table head={["人员编码", "姓名", "身份证号", "手机号", "工种", "劳务公司", "班组", "状态", "操作"]}>
          {data.persons.map((person) => (
            <tr key={person.id} className="border-t">
              <td className="p-2 font-mono text-xs">{person.code}</td>
              <td className="p-2">{person.name}</td>
              <td className="p-2">
                <MaskedText value={person.id_number} />
              </td>
              <td className="p-2">
                <MaskedText value={person.phone} />
              </td>
              <td className="p-2">{person.trade || "-"}</td>
              <td className="p-2">{companyName(person.company_id, data.companies)}</td>
              <td className="p-2">{teamName(person.team_id, data.teams)}</td>
              <td className="p-2">{personStatusLabel(person.status)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ActionButton
                    label="编辑"
                    busyLabel="编辑"
                    variant="outline"
                    disabled={saving}
                    onAction={() => {
                      setEditingId(person.id);
                      setForm({
                        ...EMPTY_PERSON,
                        name: person.name,
                        gender: person.gender,
                        unit: person.unit,
                        company_id: person.company_id,
                        team_id: person.team_id,
                        trade: person.trade,
                        position: person.position,
                        skill_level: person.skill_level,
                        contact: person.contact,
                        emergency_phone: "",
                        note: person.note,
                      });
                    }}
                  />
                  <ConfirmButton
                    label="停用"
                    confirmText="确认停用该人员？"
                    disabled={saving || person.status === "disabled"}
                    onConfirm={() =>
                      run(() => disableLaborPerson(projectId, person.id, { reason: "人员停用" }), "人员已停用")
                    }
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.persons.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={9}>
                暂无人员档案。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

type TeamOperation = "assign" | "transfer" | "leader";

export function LaborTeamSection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<LaborTeamInput>(EMPTY_TEAM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [activeTeamId, setActiveTeamId] = useState("");
  const [operation, setOperation] = useState<TeamOperation | null>(null);
  const [personId, setPersonId] = useState("");
  const [leader, setLeader] = useState("");
  const [members, setMembers] = useState<unknown[]>([]);
  const [history, setHistory] = useState<unknown[]>([]);
  const [usages, setUsages] = useState<SiteLogLaborUsage[]>([]);
  const [detailError, setDetailError] = useState<unknown>(null);
  const [detailRefresh, setDetailRefresh] = useState(0);
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  useEffect(() => {
    if (!activeTeamId) return;
    let current = true;
    setDetailError(null);
    Promise.all([
      listTeamMembers(projectId, activeTeamId),
      listTeamHistory(projectId, activeTeamId),
      getLaborTeam(projectId, activeTeamId),
    ])
      .then(([memberResponse, historyResponse, teamResponse]) => {
        if (!current) return;
        setMembers(memberResponse.data);
        setHistory(historyResponse.data as unknown[]);
        setUsages(teamResponse.data.site_log_usages ?? []);
      })
      .catch((cause: unknown) => {
        if (current) setDetailError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId, activeTeamId, detailRefresh]);

  function update<K extends keyof LaborTeamInput>(key: K, value: LaborTeamInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    setError(null);
    setSuccess("");
    if (!form.name.trim()) {
      setError(new Error("班组名称不能为空"));
      return;
    }
    const ok = await run(async () => {
      if (editingId) {
        await updateLaborTeam(projectId, editingId, {
          name: form.name.trim(),
          company_id: form.company_id,
          leader: form.leader,
          trade: form.trade,
          work_area: form.work_area,
          planned_count: form.planned_count,
          note: form.note,
        });
      } else {
        await createLaborTeam(projectId, {
          ...form,
          name: form.name.trim(),
          idempotency_key: `team-${Date.now()}`,
        });
      }
    }, editingId ? "班组已更新" : "班组已创建");
    if (ok) {
      setForm(EMPTY_TEAM);
      setEditingId(null);
      setSuccess(editingId ? "班组已更新" : "班组已创建");
    }
  }

  function openOperation(teamId: string, next: TeamOperation) {
    setActiveTeamId(teamId);
    setOperation(next);
    setPersonId("");
    setLeader("");
    setError(null);
    setSuccess("");
  }

  async function submitOperation() {
    setError(null);
    setSuccess("");
    if (!activeTeamId || !operation) return;
    if (operation !== "leader" && !personId) {
      setError(new Error("请选择人员"));
      return;
    }
    if (operation === "leader" && !leader.trim()) {
      setError(new Error("请输入新班组长"));
      return;
    }
    let message = "班组操作已提交";
    const ok = await run(async () => {
      if (operation === "assign") {
        await assignTeamMember(projectId, activeTeamId, { person_id: personId, operator: "项目管理员", note: "" });
        message = "人员已分配";
      } else if (operation === "transfer") {
        await transferOutTeamMember(projectId, activeTeamId, {
          person_id: personId,
          note: "项目调出",
          operator: "项目管理员",
        });
        message = "人员已调出";
      } else {
        await changeTeamLeader(projectId, activeTeamId, {
          leader: leader.trim(),
          note: "班组长调整",
          operator: "项目管理员",
        });
        message = "班组长已更换";
      }
      setDetailRefresh((value) => value + 1);
    }, message);
    if (ok) {
      setSuccess(message);
      setOperation(null);
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="班组管理" description="班组人数与状态由后端维护；班组变更以追加式历史记录保存。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
          <Field label="班组名称" required>
            <Input aria-label="班组名称" value={form.name} onChange={(event) => update("name", event.target.value)} />
          </Field>
          <Field label="班组长">
            <Input aria-label="班组长" value={form.leader} onChange={(event) => update("leader", event.target.value)} />
          </Field>
          <SelectField
            label="所属公司"
            value={form.company_id ?? ""}
            includeEmpty="未分配"
            options={data.companies.map((company) => ({ value: company.id, label: company.name }))}
            onChange={(value) => update("company_id", value || null)}
          />
          <Field label="工种">
            <Input aria-label="工种" value={form.trade} onChange={(event) => update("trade", event.target.value)} />
          </Field>
          <div className="flex items-end gap-2">
            <ActionButton label={editingId ? "更新班组" : "创建班组"} busy={saving} onAction={submit} />
            {editingId ? (
              <ActionButton
                label="取消编辑"
                busyLabel="取消编辑"
                variant="outline"
                onAction={() => {
                  setEditingId(null);
                  setForm(EMPTY_TEAM);
                }}
              />
            ) : null}
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      {operation ? (
        <Panel title="班组人员操作" description={`当前班组：${teamName(activeTeamId, data.teams)}`}>
          <div className="flex flex-wrap items-end gap-3 rounded-lg border p-3">
            {operation === "leader" ? (
              <Field label="新班组长" required>
                <Input aria-label="新班组长" value={leader} onChange={(event) => setLeader(event.target.value)} />
              </Field>
            ) : (
              <SelectField
                label="人员"
                value={personId}
                includeEmpty="请选择人员"
                options={uniquePersonOptions(data.persons)}
                onChange={setPersonId}
              />
            )}
            <ActionButton label="确认提交" busy={saving} onAction={submitOperation} />
            <ActionButton
              label="取消"
              busyLabel="取消"
              variant="outline"
              onAction={() => setOperation(null)}
            />
          </div>
          <ErrorText error={error} />
          <SuccessText>{success}</SuccessText>
        </Panel>
      ) : null}

      <Panel title="班组清单">
        <Table head={["班组编码", "班组名称", "所属公司", "班组长", "现有人数", "状态", "操作"]}>
          {data.teams.map((team) => (
            <tr key={team.id} className="border-t">
              <td className="p-2 font-mono text-xs">{team.code}</td>
              <td className="p-2">{team.name}</td>
              <td className="p-2">{companyName(team.company_id, data.companies)}</td>
              <td className="p-2">{team.leader || "-"}</td>
              <td className="p-2">{team.current_count}</td>
              <td className="p-2">{labelOf(TEAM_STATUS_LABELS, team.status)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ActionButton
                    label="分配人员"
                    busyLabel="分配人员"
                    variant="outline"
                    disabled={saving}
                    onAction={() => openOperation(team.id, "assign")}
                  />
                  <ActionButton
                    label="调出"
                    busyLabel="调出"
                    variant="outline"
                    disabled={saving}
                    onAction={() => openOperation(team.id, "transfer")}
                  />
                  <ActionButton
                    label="更换班组长"
                    busyLabel="更换班组长"
                    variant="outline"
                    disabled={saving}
                    onAction={() => openOperation(team.id, "leader")}
                  />
                  <ActionButton
                    label="编辑"
                    busyLabel="编辑"
                    variant="outline"
                    disabled={saving}
                    onAction={() => {
                      setEditingId(team.id);
                      setForm({
                        ...EMPTY_TEAM,
                        name: team.name,
                        company_id: team.company_id,
                        leader: team.leader,
                        trade: team.trade,
                        work_area: team.work_area,
                        planned_count: team.planned_count,
                        note: team.note,
                      });
                    }}
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.teams.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={7}>
                暂无班组。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>

      {activeTeamId ? (
        <Panel title="班组详情" description="成员与调拨历史由后端按班组实时返回。">
          <ErrorText error={detailError} prefix="班组详情加载失败：" />
          <div className="grid gap-3 md:grid-cols-2">
            <Table head={["成员编码", "姓名"]}>
              {members.map((member, index) => {
                const row = member as Record<string, unknown>;
                return (
                  <tr key={`${textValue(row.id)}-${index}`} className="border-t">
                    <td className="p-2 font-mono text-xs">{textValue(row.code)}</td>
                    <td className="p-2">{textValue(row.person_name ?? row.name)}</td>
                  </tr>
                );
              })}
              {members.length === 0 ? (
                <tr>
                  <td className="p-2 text-muted-foreground" colSpan={2}>
                    暂无成员。
                  </td>
                </tr>
              ) : null}
            </Table>
            <Table head={["变更类型", "人员", "时间"]}>
              {history.map((item, index) => {
                const row = item as Record<string, unknown>;
                return (
                  <tr key={`${textValue(row.id)}-${index}`} className="border-t">
                    <td className="p-2">{textValue(row.change_type)}</td>
                    <td className="p-2">{textValue(row.person_name)}</td>
                    <td className="p-2">{textValue(row.created_at)}</td>
                  </tr>
                );
              })}
              {history.length === 0 ? (
                <tr>
                  <td className="p-2 text-muted-foreground" colSpan={3}>
                    暂无变更历史。
                  </td>
                </tr>
              ) : null}
            </Table>
          </div>
          <div className="mt-4">
            <h4 className="mb-2 text-sm font-semibold">施工日志投入记录</h4>
            <Table
              head={[
                "日期",
                "日志编号",
                "施工地点",
                "工种",
                "出勤人数",
                "实际作业人数",
                "缺勤人数",
                "工作内容",
                "来源日志",
              ]}
            >
              {usages.map((usage) => (
                <tr key={`usage-${usage.log_id}`} className="border-t">
                  <td className="p-2">{textValue(usage.log_date)}</td>
                  <td className="p-2">{textValue(usage.log_no)}</td>
                  <td className="p-2">{textValue(usage.construction_location)}</td>
                  <td className="p-2">{textValue(usage.trade)}</td>
                  <td className="p-2">{usage.attendance_count}</td>
                  <td className="p-2">{usage.working_count}</td>
                  <td className="p-2">{usage.absence_count}</td>
                  <td className="p-2">{textValue(usage.work_content)}</td>
                  <td className="p-2">
                    <a
                      href={`/site-logs?logId=${encodeURIComponent(usage.log_id)}`}
                      className="text-xs text-blue-700 underline"
                    >
                      查看来源日志
                    </a>
                  </td>
                </tr>
              ))}
              {usages.length === 0 ? (
                <tr>
                  <td className="p-2 text-muted-foreground" colSpan={9}>
                    暂无关联的施工日志投入记录。
                  </td>
                </tr>
              ) : null}
            </Table>
          </div>
        </Panel>
      ) : null}
    </div>
  );
}

export function LaborEntrySection({ projectId, data, saving, run }: DataSectionProps) {
  const [personId, setPersonId] = useState("");
  const [entryDate, setEntryDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [trade, setTrade] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  async function submit() {
    setError(null);
    setSuccess("");
    if (!personId || !entryDate) {
      setError(new Error("请选择进场人员与进场日期"));
      return;
    }
    const input: LaborEntryInput = {
      person_id: personId,
      company_id: data.persons.find((item) => item.id === personId)?.company_id ?? null,
      team_id: data.persons.find((item) => item.id === personId)?.team_id ?? null,
      trade,
      position: "",
      entry_date: entryDate,
      id_checked: false,
      id_check_status: "unchecked",
      materials: [],
      safety_education: "pending",
      certificate_check: "pending",
      note,
      idempotency_key: `entry-${Date.now()}`,
    };
    const ok = await run(() => createLaborEntry(projectId, input), "进场登记已提交");
    if (ok) {
      setSuccess("进场登记已提交");
      setPersonId("");
      setNote("");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="人员进场" description="进场验收前人员状态为待进场；验收结果由后端状态机控制。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-4">
          <SelectField
            label="进场人员"
            value={personId}
            includeEmpty="请选择人员"
            options={uniquePersonOptions(data.persons)}
            onChange={setPersonId}
          />
          <Field label="进场日期" required>
            <Input aria-label="进场日期" type="date" value={entryDate} onChange={(event) => setEntryDate(event.target.value)} />
          </Field>
          <Field label="工种">
            <Input aria-label="工种" value={trade} onChange={(event) => setTrade(event.target.value)} />
          </Field>
          <Field label="备注">
            <Input aria-label="备注" value={note} onChange={(event) => setNote(event.target.value)} />
          </Field>
          <div className="flex items-end">
            <ActionButton label="登记进场" busy={saving} onAction={submit} />
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="进场记录">
        <Table head={["单号", "人员", "公司", "班组", "进场日期", "状态", "操作"]}>
          {data.entries.map((entry) => (
            <tr key={entry.id} className="border-t">
              <td className="p-2 font-mono text-xs">{entry.code}</td>
              <td className="p-2">{entry.person_name || personName(entry.person_id, data.persons)}</td>
              <td className="p-2">{companyName(entry.company_id, data.companies)}</td>
              <td className="p-2">{teamName(entry.team_id, data.teams)}</td>
              <td className="p-2">{entry.entry_date}</td>
              <td className="p-2">{labelOf(RESULT_LABELS, entry.result)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ConfirmButton
                    label="验收"
                    confirmText="确认验收通过该进场记录？"
                    disabled={saving || entry.result !== "pending"}
                    onConfirm={() =>
                      run(
                        () =>
                          acceptLaborEntry(projectId, entry.id, {
                            result: "passed",
                            acceptor: "现场验收人",
                            opinion: "验收通过",
                          }),
                        "进场记录已验收",
                      )
                    }
                  />
                  <ConfirmButton
                    label="驳回"
                    confirmText="确认驳回该进场记录？"
                    disabled={saving || entry.result !== "pending"}
                    onConfirm={() =>
                      run(
                        () =>
                          acceptLaborEntry(projectId, entry.id, {
                            result: "rejected",
                            acceptor: "现场验收人",
                            opinion: "验收未通过",
                          }),
                        "进场记录已驳回",
                      )
                    }
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.entries.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={7}>
                暂无进场记录。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborExitSection({ projectId, data, saving, run }: DataSectionProps) {
  const [personId, setPersonId] = useState("");
  const [exitDate, setExitDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reason, setReason] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  async function submit() {
    setError(null);
    setSuccess("");
    if (!personId || !exitDate) {
      setError(new Error("请选择退场人员与退场日期"));
      return;
    }
    const input: LaborExitInput = {
      person_id: personId,
      exit_date: exitDate,
      reason,
      team_handling: "",
      materials: [],
      note: "",
      idempotency_key: `exit-${Date.now()}`,
    };
    const ok = await run(() => createLaborExit(projectId, input), "退场申请已提交");
    if (ok) {
      setSuccess("退场申请已提交");
      setPersonId("");
      setReason("");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="人员退场" description="退场申请需验收；后端会检查未结工资与待处理考勤。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-4">
          <SelectField
            label="退场人员"
            value={personId}
            includeEmpty="请选择人员"
            options={uniquePersonOptions(data.persons)}
            onChange={setPersonId}
          />
          <Field label="退场日期" required>
            <Input aria-label="退场日期" type="date" value={exitDate} onChange={(event) => setExitDate(event.target.value)} />
          </Field>
          <Field label="退场原因">
            <Input aria-label="退场原因" value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          <div className="flex items-end">
            <ActionButton label="提交退场申请" busy={saving} onAction={submit} />
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="退场记录">
        <Table head={["单号", "人员", "退场日期", "退场原因", "未结工资", "状态", "操作"]}>
          {data.exits.map((exit) => (
            <tr key={exit.id} className="border-t">
              <td className="p-2 font-mono text-xs">{exit.code}</td>
              <td className="p-2">{exit.person_name || personName(exit.person_id, data.persons)}</td>
              <td className="p-2">{exit.exit_date}</td>
              <td className="p-2">{exit.reason || "-"}</td>
              <td className="p-2">{exit.unpaid_wage_count}</td>
              <td className="p-2">{labelOf(RESULT_LABELS, exit.result)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ConfirmButton
                    label="验收"
                    confirmText="确认验收通过该退场申请？"
                    disabled={saving || exit.result !== "pending"}
                    onConfirm={() =>
                      run(
                        () =>
                          acceptLaborExit(projectId, exit.id, {
                            result: "passed",
                            acceptor: "项目管理员",
                            opinion: "退场验收通过",
                          }),
                        "退场申请已验收",
                      )
                    }
                  />
                  <ConfirmButton
                    label="驳回"
                    confirmText="确认驳回该退场申请？"
                    disabled={saving || exit.result !== "pending"}
                    onConfirm={() =>
                      run(
                        () =>
                          acceptLaborExit(projectId, exit.id, {
                            result: "rejected",
                            acceptor: "项目管理员",
                            opinion: "退场申请未通过",
                          }),
                        "退场申请已驳回",
                      )
                    }
                  />
                </div>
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
      </Panel>
    </div>
  );
}

export function LaborCertificateSection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<LaborCertificateInput>(EMPTY_CERTIFICATE);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  function update<K extends keyof LaborCertificateInput>(key: K, value: LaborCertificateInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    setError(null);
    setSuccess("");
    if (!form.person_id || !form.name.trim() || !form.number.trim() || !form.expiry_date) {
      setError(new Error("证书人员、证书名称、证书编号与到期日期不能为空"));
      return;
    }
    const ok = await run(async () => {
      if (editingId) {
        await updateLaborCertificate(projectId, editingId, {
          name: form.name.trim(),
          issuer: form.issuer,
          level: form.level,
          issued_date: form.issued_date || null,
          expiry_date: form.expiry_date,
          note: form.note,
        });
      } else {
        await createLaborCertificate(projectId, {
          ...form,
          name: form.name.trim(),
          number: form.number.trim(),
          idempotency_key: `certificate-${Date.now()}`,
        });
      }
    }, editingId ? "证书已更新" : "证书已登记");
    if (ok) {
      setForm(EMPTY_CERTIFICATE);
      setEditingId(null);
      setSuccess(editingId ? "证书已更新" : "证书已登记");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="工种与证书" description="证书核验仅为内部登记，不代表官方证书核验结果。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
          <SelectField
            label="证书人员"
            value={form.person_id}
            includeEmpty="请选择人员"
            options={uniquePersonOptions(data.persons)}
            onChange={(value) => update("person_id", value)}
            disabled={editingId !== null}
          />
          <Field label="证书名称" required>
            <Input aria-label="证书名称" value={form.name} onChange={(event) => update("name", event.target.value)} />
          </Field>
          <Field label="证书编号" required>
            <Input
              aria-label="证书编号"
              value={form.number}
              disabled={editingId !== null}
              onChange={(event) => update("number", event.target.value)}
            />
          </Field>
          <SelectField
            label="证书类型"
            value={form.type ?? "other"}
            options={CERTIFICATE_TYPE_OPTIONS}
            onChange={(value) => update("type", value as LaborCertificateType)}
          />
          <Field label="到期日期" required>
            <Input
              aria-label="到期日期"
              type="date"
              value={form.expiry_date}
              onChange={(event) => update("expiry_date", event.target.value)}
            />
          </Field>
          <div className="flex items-end gap-2">
            <ActionButton label={editingId ? "更新证书" : "登记证书"} busy={saving} onAction={submit} />
            {editingId ? (
              <ActionButton
                label="取消编辑"
                busyLabel="取消编辑"
                variant="outline"
                onAction={() => {
                  setEditingId(null);
                  setForm(EMPTY_CERTIFICATE);
                }}
              />
            ) : null}
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="证书清单">
        <Table head={["证书编码", "人员", "证书名称", "编号", "类型", "到期日期", "核验状态", "操作"]}>
          {data.certificates.map((certificate) => (
            <tr key={certificate.id} className="border-t">
              <td className="p-2 font-mono text-xs">{certificate.code}</td>
              <td className="p-2">{certificate.person_name || personName(certificate.person_id, data.persons)}</td>
              <td className="p-2">{certificate.name}</td>
              <td className="p-2 font-mono text-xs">{maskedValue(certificate.number)}</td>
              <td className="p-2">{labelOf(Object.fromEntries(CERTIFICATE_TYPE_OPTIONS.map((item) => [item.value, item.label])), certificate.type)}</td>
              <td className="p-2">{certificate.expiry_date}</td>
              <td className="p-2">{labelOf(VERIFY_STATUS_LABELS, certificate.verify_status)}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ActionButton
                    label="核验"
                    busyLabel="核验"
                    variant="outline"
                    disabled={saving || certificate.verify_status === "verified"}
                    onAction={() =>
                      run(
                        () =>
                          verifyLaborCertificate(projectId, certificate.id, {
                            status: "verified",
                            verifier: "项目管理员",
                            note: "内部核验登记",
                          }),
                        "证书已核验",
                      )
                    }
                  />
                  <ConfirmButton
                    label="驳回核验"
                    confirmText="确认驳回该证书核验？"
                    disabled={saving || certificate.verify_status === "verified"}
                    onConfirm={() =>
                      run(
                        () =>
                          verifyLaborCertificate(projectId, certificate.id, {
                            status: "rejected",
                            verifier: "项目管理员",
                            note: "内部核验驳回",
                          }),
                        "证书核验已驳回",
                      )
                    }
                  />
                  <ActionButton
                    label="编辑"
                    busyLabel="编辑"
                    variant="outline"
                    disabled={saving}
                    onAction={() => {
                      setEditingId(certificate.id);
                      setForm({
                        ...EMPTY_CERTIFICATE,
                        person_id: certificate.person_id,
                        name: certificate.name,
                        number: certificate.number,
                        issuer: certificate.issuer,
                        type: certificate.type,
                        level: certificate.level,
                        issued_date: certificate.issued_date ?? "",
                        expiry_date: certificate.expiry_date,
                        note: certificate.note,
                      });
                    }}
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.certificates.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={8}>
                暂无证书记录。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}
