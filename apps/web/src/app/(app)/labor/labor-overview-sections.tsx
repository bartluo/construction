"use client";

/** 劳务总览、劳务公司、预警与人员档案聚合分区。所有数值与记录均来自后端接口。 */

import { useEffect, useState } from "react";

import {
  createLaborCompany,
  disableLaborCompany,
  getLaborArchive,
  listLaborArchive,
  updateLaborCompany,
  type LaborArchive,
  type LaborCompanyInput,
} from "@/lib/api-client";

import {
  companyName,
  moneyOrZero,
  personName,
  sourceCode,
  textValue,
  warningLabel,
  type DataSectionProps,
} from "./types";
import {
  ActionButton,
  ConfirmButton,
  EmptyState,
  ErrorText,
  Field,
  Input,
  MaskedText,
  Panel,
  Stat,
  SuccessText,
  Table,
  formatMoney,
} from "./ui";

const EMPTY_COMPANY: LaborCompanyInput = {
  name: "",
  credit_code: "",
  legal_representative: "",
  contact: "",
  phone: "",
  qualification_level: "",
  qualification_expiry: "",
  note: "",
  idempotency_key: "",
};

function dateText(value: unknown): string {
  const text = textValue(value);
  return text === "-" ? "-" : text.slice(0, 10);
}

export function LaborOverviewSection({ data }: DataSectionProps) {
  const overview = data.overview;
  const statistics = data.statistics;
  if (!overview) {
    return <EmptyState text="暂无劳务总览数据。" />;
  }

  const tiles: { label: string; value: string }[] = [
    { label: "人员总数", value: String(overview.total_persons) },
    { label: "在场人员", value: String(overview.active_persons) },
    { label: "已退场人员", value: String(overview.exited_persons) },
    { label: "待进场人员", value: String(overview.pending_entry_persons) },
    { label: "班组数量", value: String(overview.team_count) },
    { label: "今日考勤", value: String(overview.today_attendance) },
    { label: "缺勤人数", value: String(overview.absent_count) },
    { label: "迟到人数", value: String(overview.late_count) },
    { label: "早退人数", value: String(overview.early_leave_count) },
    { label: "证书即将到期", value: String(overview.cert_expiring_count) },
    { label: "证书已过期", value: String(overview.cert_expired_count) },
    { label: "培训待完成", value: String(overview.training_pending_count) },
    { label: "工资总额", value: formatMoney(moneyOrZero(overview.wage_total_amount)) },
    { label: "待确认工资", value: String(overview.wage_pending_count) },
  ];

  return (
    <div className="space-y-4">
      <Panel title="劳务总览" description="指标由后端按当前项目实时计算，前端不构造任何统计数据。">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
          {tiles.map((tile) => (
            <Stat key={tile.label} label={tile.label} value={tile.value} />
          ))}
        </div>
      </Panel>

      <div className="grid gap-3 md:grid-cols-2">
        <Panel title="工种分布">
          <Table head={["工种", "人数"]}>
            {overview.trade_distribution.map((row) => (
              <tr key={`trade-${row.name}`} className="border-t">
                <td className="p-2">{textValue(row.name)}</td>
                <td className="p-2">{row.count}</td>
              </tr>
            ))}
            {overview.trade_distribution.length === 0 ? (
              <tr>
                <td className="p-2 text-muted-foreground" colSpan={2}>
                  暂无工种分布。
                </td>
              </tr>
            ) : null}
          </Table>
        </Panel>
        <Panel title="班组分布">
          <Table head={["班组", "人数"]}>
            {overview.team_distribution.map((row) => (
              <tr key={`team-${row.name}`} className="border-t">
                <td className="p-2">{textValue(row.name)}</td>
                <td className="p-2">{row.count}</td>
              </tr>
            ))}
            {overview.team_distribution.length === 0 ? (
              <tr>
                <td className="p-2 text-muted-foreground" colSpan={2}>
                  暂无班组分布。
                </td>
              </tr>
            ) : null}
          </Table>
        </Panel>
      </div>

      <Panel title="月度进退场趋势">
        <Table head={["月份", "进场人数", "退场人数"]}>
          {overview.entry_exit_trend.map((row) => (
            <tr key={row.month} className="border-t">
              <td className="p-2">{row.month}</td>
              <td className="p-2">{row.entries}</td>
              <td className="p-2">{row.exits}</td>
            </tr>
          ))}
          {overview.entry_exit_trend.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={3}>
                暂无趋势数据。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>

      <Panel title="月度考勤统计" description={statistics ? `统计月份：${statistics.month}` : undefined}>
        <Table head={["分组", "名称", "考勤数", "正常", "迟到", "早退", "缺勤", "请假", "加班"]}>
          {(statistics?.by_team ?? []).map((row) => (
            <tr key={`stat-team-${row.name}`} className="border-t">
              <td className="p-2">班组</td>
              <td className="p-2">{textValue(row.name)}</td>
              <td className="p-2">{statistics?.attendance_total ?? 0}</td>
              <td className="p-2">{statistics?.normal_count ?? 0}</td>
              <td className="p-2">{statistics?.late_count ?? 0}</td>
              <td className="p-2">{statistics?.early_leave_count ?? 0}</td>
              <td className="p-2">{statistics?.absent_count ?? 0}</td>
              <td className="p-2">{statistics?.leave_count ?? 0}</td>
              <td className="p-2">{statistics?.overtime_count ?? 0}</td>
            </tr>
          ))}
          {(statistics?.by_trade ?? []).map((row) => (
            <tr key={`stat-trade-${row.name}`} className="border-t">
              <td className="p-2">工种</td>
              <td className="p-2">{textValue(row.name)}</td>
              <td className="p-2">{statistics?.attendance_total ?? 0}</td>
              <td className="p-2">{statistics?.normal_count ?? 0}</td>
              <td className="p-2">{statistics?.late_count ?? 0}</td>
              <td className="p-2">{statistics?.early_leave_count ?? 0}</td>
              <td className="p-2">{statistics?.absent_count ?? 0}</td>
              <td className="p-2">{statistics?.leave_count ?? 0}</td>
              <td className="p-2">{statistics?.overtime_count ?? 0}</td>
            </tr>
          ))}
          {(statistics?.by_team.length ?? 0) + (statistics?.by_trade.length ?? 0) === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={9}>
                暂无月度统计分组。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborCompanySection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<LaborCompanyInput>(EMPTY_COMPANY);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");

  function update<K extends keyof LaborCompanyInput>(key: K, value: LaborCompanyInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    setError(null);
    setSuccess("");
    if (!form.name.trim() || !form.credit_code.trim()) {
      setError(new Error("公司名称与统一社会信用代码不能为空"));
      return;
    }
    const ok = await run(async () => {
      if (editingId) {
        await updateLaborCompany(projectId, editingId, {
          name: form.name.trim(),
          legal_representative: form.legal_representative,
          contact: form.contact,
          phone: form.phone,
          qualification_level: form.qualification_level,
          qualification_expiry: form.qualification_expiry || null,
          note: form.note,
        });
      } else {
        await createLaborCompany(projectId, {
          ...form,
          name: form.name.trim(),
          credit_code: form.credit_code.trim(),
          idempotency_key: `company-${Date.now()}`,
        });
      }
    }, editingId ? "劳务公司已更新" : "劳务公司已创建");
    if (ok) {
      setForm(EMPTY_COMPANY);
      setEditingId(null);
      setSuccess(editingId ? "劳务公司已更新" : "劳务公司已创建");
    }
  }

  return (
    <div className="space-y-4">
      <Panel title="劳务公司" description="公司编码、状态与编码唯一性由后端生成并校验；手机号仅脱敏展示。">
        <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-4">
          <Field label="公司名称" required>
            <Input aria-label="公司名称" value={form.name} onChange={(event) => update("name", event.target.value)} />
          </Field>
          <Field label="统一社会信用代码" required>
            <Input
              aria-label="统一社会信用代码"
              value={form.credit_code}
              disabled={editingId !== null}
              onChange={(event) => update("credit_code", event.target.value)}
            />
          </Field>
          <Field label="联系人">
            <Input aria-label="联系人" value={form.contact} onChange={(event) => update("contact", event.target.value)} />
          </Field>
          <Field label="联系电话">
            <Input aria-label="联系电话" value={form.phone} onChange={(event) => update("phone", event.target.value)} />
          </Field>
          <Field label="资质等级">
            <Input
              aria-label="资质等级"
              value={form.qualification_level}
              onChange={(event) => update("qualification_level", event.target.value)}
            />
          </Field>
          <Field label="资质有效期">
            <Input
              aria-label="资质有效期"
              type="date"
              value={form.qualification_expiry ?? ""}
              onChange={(event) => update("qualification_expiry", event.target.value)}
            />
          </Field>
          <div className="flex items-end gap-2">
            <ActionButton label={editingId ? "更新公司" : "创建公司"} busy={saving} onAction={submit} />
            {editingId ? (
              <ActionButton
                label="取消编辑"
                busyLabel="取消编辑"
                variant="outline"
                onAction={() => {
                  setEditingId(null);
                  setForm(EMPTY_COMPANY);
                }}
              />
            ) : null}
          </div>
        </div>
        <ErrorText error={error} />
        <SuccessText>{success}</SuccessText>
      </Panel>

      <Panel title="劳务公司清单">
        <Table head={["公司编码", "公司名称", "统一社会信用代码", "联系人", "电话", "状态", "操作"]}>
          {data.companies.map((company) => (
            <tr key={company.id} className="border-t">
              <td className="p-2 font-mono text-xs">{company.code}</td>
              <td className="p-2">{company.name}</td>
              <td className="p-2">
                <MaskedText value={company.credit_code} />
              </td>
              <td className="p-2">{company.contact || "-"}</td>
              <td className="p-2">
                <MaskedText value={company.phone} />
              </td>
              <td className="p-2">{company.status === "active" ? "启用" : "停用"}</td>
              <td className="p-2">
                <div className="flex flex-wrap gap-2">
                  <ActionButton
                    label="编辑"
                    busyLabel="编辑"
                    variant="outline"
                    disabled={saving}
                    onAction={() => {
                      setEditingId(company.id);
                      setForm({
                        name: company.name,
                        credit_code: company.credit_code,
                        legal_representative: company.legal_representative,
                        contact: company.contact,
                        phone: "",
                        qualification_level: company.qualification_level,
                        qualification_expiry: company.qualification_expiry ?? "",
                        note: company.note,
                        idempotency_key: "",
                      });
                    }}
                  />
                  <ConfirmButton
                    label="停用"
                    confirmText="确认停用该劳务公司？"
                    disabled={saving || company.status !== "active"}
                    onConfirm={() =>
                      run(() => disableLaborCompany(projectId, company.id, { reason: "停用登记" }), "劳务公司已停用")
                    }
                  />
                </div>
              </td>
            </tr>
          ))}
          {data.companies.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={7}>
                暂无劳务公司。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>
    </div>
  );
}

export function LaborWarningArchiveSection({ projectId, data, saving }: DataSectionProps) {
  const [personId, setPersonId] = useState("");
  const [keyword, setKeyword] = useState("");
  const [detail, setDetail] = useState<LaborArchive | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [success, setSuccess] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [archives, setArchives] = useState(data.archives);

  useEffect(() => {
    let current = true;
    listLaborArchive(projectId, {
      person_id: personId || undefined,
      keyword: keyword || undefined,
    })
      .then((response) => {
        if (current) setArchives(response.data);
      })
      .catch((cause: unknown) => {
        if (current) setError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId, personId, keyword, refresh]);

  async function openArchive(id: string) {
    setError(null);
    setSuccess("");
    try {
      const response = await getLaborArchive(projectId, id);
      setDetail(response.data);
      setSuccess(`人员档案 ${id} 已加载`);
    } catch (cause) {
      setError(cause);
    }
  }

  const detailRecord = detail as unknown as Record<string, unknown>;

  return (
    <div className="space-y-4">
      <Panel title="预警清单" description="每条预警保留来源 id、单据编码与触发原因，可追溯到具体业务记录。">
        <Table ariaLabel="预警清单" head={["预警类型", "来源ID", "单据编码", "人员", "详情", "截止日期", "操作"]}>
          {data.warnings.map((warning, index) => (
            <tr key={`${warning.type}-${warning.target_id}-${index}`} className="border-t">
              <td className="p-2">{warningLabel(warning.type)}</td>
              <td className="p-2 font-mono text-xs">{textValue(warning.target_id)}</td>
              <td className="p-2 font-mono text-xs">{sourceCode(warning.target_id, data)}</td>
              <td className="p-2">{warning.person_id ? personName(warning.person_id, data.persons) : "-"}</td>
              <td className="p-2">{textValue(warning.detail)}</td>
              <td className="p-2">{dateText(warning.due_date)}</td>
              <td className="p-2">
                <ActionButton
                  label="查看档案"
                  busyLabel="加载中…"
                  variant="outline"
                  disabled={saving || !warning.person_id}
                  onAction={() => openArchive(warning.person_id ?? warning.target_id)}
                />
              </td>
            </tr>
          ))}
          {data.warnings.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={7}>
                当前无劳务预警。
              </td>
            </tr>
          ) : null}
        </Table>
      </Panel>

      <Panel title="人员档案条目">
        <div className="flex flex-wrap items-end gap-3 rounded-lg border p-3">
          <Field label="档案人员">
            <select
              aria-label="档案人员"
              className="rounded border px-2 py-1 text-sm"
              value={personId}
              onChange={(event) => setPersonId(event.target.value)}
            >
              <option value="">全部人员</option>
              {data.persons.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}（{person.code}）
                </option>
              ))}
            </select>
          </Field>
          <Field label="档案关键字">
            <Input aria-label="档案关键字" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </Field>
          <ActionButton
            label="重新加载档案"
            busyLabel="加载中…"
            variant="outline"
            onAction={() => setRefresh((value) => value + 1)}
          />
        </div>
        <ErrorText error={error} prefix="档案加载失败：" />
        <SuccessText>{success}</SuccessText>
        <Table ariaLabel="人员档案清单" head={["类型", "单据编码", "人员", "关联公司", "标题", "发生日期"]}>
          {archives.map((entry, index) => {
            const row = entry as unknown as Record<string, unknown>;
            return (
              <tr key={`${textValue(row.kind)}-${textValue(row.code)}-${index}`} className="border-t">
                <td className="p-2">{textValue(row.kind)}</td>
                <td className="p-2 font-mono text-xs">{textValue(row.code)}</td>
                <td className="p-2">{textValue(row.person_name) || personName(textValue(row.person_id), data.persons)}</td>
                <td className="p-2">{companyName(textValue(row.company_id), data.companies)}</td>
                <td className="p-2">{textValue(row.title)}</td>
                <td className="p-2">{dateText(row.occurred_on ?? row.created_at)}</td>
              </tr>
            );
          })}
          {archives.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={6}>
                暂无档案条目。
              </td>
            </tr>
          ) : null}
        </Table>
        {detail ? (
          <div className="rounded-lg border p-3 text-sm">
            <div className="font-medium">档案详情：{textValue(detailRecord.code ?? detailRecord.person_code)}</div>
            <div className="text-muted-foreground">
              记录数：{Array.isArray(detailRecord.events) ? detailRecord.events.length : 0} 条状态事件；
              {Array.isArray(detailRecord.certificates) ? detailRecord.certificates.length : 0} 条证书记录
            </div>
          </div>
        ) : null}
      </Panel>
    </div>
  );
}
