"use client";

/** 设备总览、设备分类、设备档案分区。统计数值全部来自后端，前端只做展示。 */

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  createEquipment,
  createEquipmentCategory,
  disableEquipment,
  getEquipmentArchive,
  updateEquipment,
  updateEquipmentCategory,
  type Equipment,
  type EquipmentArchive,
  type EquipmentInput,
} from "@/lib/api-client";

import {
  ConfirmButton,
  DetailPanel,
  DetailRow,
  EventTimeline,
  Field,
  FormMessage,
  Pill,
  SectionShell,
  Select,
  StatCard,
  Table,
  TextArea,
  TextInput,
} from "./ui";
import {
  ARCHIVE_KIND_LABELS,
  CHECK_RESULT_LABELS,
  CHECK_RESULT_TONES,
  COST_CATEGORY_LABELS,
  DICTIONARY_KINDS,
  DICTIONARY_KIND_LABELS,
  RECORD_STATUS_LABELS,
  RECORD_STATUS_TONES,
  REPAIR_STATUS_LABELS,
  REPAIR_STATUS_TONES,
  SEVERITY_LABELS,
  SOURCE_LABELS,
  SOURCE_OPTIONS,
  STATUS_LABELS,
  STATUS_TONES,
  WARNING_SEVERITY_TONES,
  WARNING_TYPE_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  formatNumber,
  formatRate,
  type DataSectionProps,
} from "./types";

const EMPTY_FORM: EquipmentInput = {
  name: "",
  category: "",
  model: "",
  specification: "",
  brand: "",
  manufacturer: "",
  serial_number: "",
  purchase_date: null,
  original_value: null,
  source: "owned",
  owner_unit: "",
  responsible_person: "",
  technical_params: "",
  unit: "台",
  equipment_type: "",
  usage: "",
  note: "",
};

export function EquipmentOverviewSection({ data, loading, error, onRetry }: DataSectionProps) {
  const overview = data.overview;
  const statistics = data.statistics;
  if (!overview) {
    return <SectionShell loading={loading} error={error} empty emptyText="暂未获取到设备总览数据。" onRetry={onRetry}>{null}</SectionShell>;
  }

  const tiles: { label: string; value: string }[] = [
    { label: "设备总数", value: String(overview.total) },
    { label: "在场设备", value: String(overview.on_site) },
    { label: "已退场设备", value: String(overview.returned) },
    { label: "待验收设备", value: String(overview.pending_acceptance) },
    { label: "使用中设备", value: String(overview.in_use) },
    { label: "闲置设备", value: String(overview.idle) },
    { label: "故障设备", value: String(overview.fault) },
    { label: "保养中设备", value: String(overview.maintenance) },
    { label: "待保养设备", value: String(overview.maintenance_due) },
    { label: "逾期未保养", value: String(overview.maintenance_overdue) },
    { label: "待维修数量", value: String(overview.pending_repair) },
    { label: "设备利用率", value: formatRate(overview.utilization_rate) },
    { label: "设备故障率", value: formatRate(overview.fault_rate) },
    { label: "维修次数", value: String(overview.repair_count) },
    { label: "维修费用", value: formatMoney(overview.repair_cost) },
    { label: "保养费用", value: formatMoney(overview.maintenance_cost) },
    { label: "租赁费用", value: formatMoney(overview.lease_cost) },
    { label: "设备总费用", value: formatMoney(overview.total_cost) },
  ];

  return (
    <SectionShell loading={false} error={error} onRetry={onRetry}>
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">数据截止：{overview.as_of}</p>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-6">
          {tiles.map((tile) => (
            <StatCard key={tile.label} label={tile.label} value={tile.value} />
          ))}
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-lg border p-3">
            <h3 className="mb-2 font-medium">设备分类统计</h3>
            <ul className="space-y-1 text-sm">
              {overview.by_category.length === 0 ? <li className="text-muted-foreground">暂无分类数据。</li> : null}
              {overview.by_category.map((row) => (
                <li key={row.key}>
                  {row.label || row.key}：{row.count}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-lg border p-3">
            <h3 className="mb-2 font-medium">设备状态分布</h3>
            <ul className="space-y-1 text-sm">
              {Object.entries(overview.by_status).map(([key, value]) => (
                <li key={key}>
                  {STATUS_LABELS[key] ?? key}：{value}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="设备进退场趋势" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">月份</th>
                <th className="p-2">进场数</th>
                <th className="p-2">退场数</th>
                <th className="p-2">期末使用中</th>
              </tr>
            </thead>
            <tbody>
              {(statistics?.monthly_trend ?? []).map((row) => (
                <tr key={row.month} className="border-t">
                  <td className="p-2">{row.month}</td>
                  <td className="p-2">{row.entries}</td>
                  <td className="p-2">{row.exits}</td>
                  <td className="p-2">{row.in_use}</td>
                </tr>
              ))}
              {(statistics?.monthly_trend ?? []).length === 0 ? (
                <tr>
                  <td className="p-2 text-muted-foreground" colSpan={4}>
                    暂无趋势数据。
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground">
          全部指标由后端按当前项目实时计算；演示环境使用进程内存存储，服务重启后数据清空。
        </p>
      </div>
    </SectionShell>
  );
}

export function EquipmentCategorySection({ projectId, data, saving, run }: DataSectionProps) {
  const [kind, setKind] = useState("category");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<unknown>(null);

  const rows = data.categories.filter((item) => item.kind === kind);

  async function submit() {
    setError(null);
    if (!code.trim() || !name.trim()) {
      setError(new Error("字典编码与名称不能为空"));
      return;
    }
    const ok = await run(
      () =>
        createEquipmentCategory(projectId, {
          kind,
          code: code.trim(),
          name: name.trim(),
          description,
          idempotency_key: `cat-${kind}-${code.trim()}-${Date.now()}`,
        }),
      "设备字典已创建",
    );
    if (ok) {
      setCode("");
      setName("");
      setDescription("");
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 rounded-lg border p-3 md:grid-cols-5">
        <Field label="字典类型" required>
          <Select
            aria-label="字典类型"
            value={kind}
            options={DICTIONARY_KINDS}
            onChange={(event) => setKind(event.target.value)}
          />
        </Field>
        <Field label="编码" required>
          <TextInput aria-label="字典编码" value={code} onChange={(event) => setCode(event.target.value)} />
        </Field>
        <Field label="名称" required>
          <TextInput aria-label="字典名称" value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="说明">
          <TextInput aria-label="字典说明" value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <div className="flex items-end">
          <Button type="button" disabled={saving} onClick={() => void submit()}>
            {saving ? "提交中…" : "新增字典项"}
          </Button>
        </div>
      </div>
      <FormMessage error={error} />
      <Table head={["类型", "编码", "名称", "说明", "状态", "系统默认", "操作"]}>
        {rows.map((item) => (
          <tr key={item.id} className="border-t">
            <td className="p-2">{DICTIONARY_KIND_LABELS[item.kind] ?? item.kind}</td>
            <td className="p-2">{item.code}</td>
            <td className="p-2">{item.name}</td>
            <td className="p-2">{item.description || "-"}</td>
            <td className="p-2">{item.enabled ? "启用" : "停用"}</td>
            <td className="p-2">{item.system ? "是" : "否"}</td>
            <td className="p-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={saving || item.system}
                title={item.system ? "系统默认字典项不可停用" : undefined}
                onClick={() =>
                  void run(
                    () =>
                      updateEquipmentCategory(projectId, item.id, { enabled: !item.enabled }),
                    item.enabled ? "字典项已停用" : "字典项已启用",
                  )
                }
              >
                {item.enabled ? "停用" : "启用"}
              </Button>
            </td>
          </tr>
        ))}
        {rows.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={7}>
              该类型暂无字典项。
            </td>
          </tr>
        ) : null}
      </Table>
      <p className="text-xs text-muted-foreground">
        系统默认字典项由后端初始化，项目可扩展自定义字典；停用只影响新单据可选范围，历史记录保留。
      </p>
    </div>
  );
}

export function EquipmentArchiveSection({ projectId, data, saving, run }: DataSectionProps) {
  const [form, setForm] = useState<EquipmentInput>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [detail, setDetail] = useState<EquipmentArchive | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [detailError, setDetailError] = useState<unknown>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [keyword, setKeyword] = useState("");

  const rows = data.equipment.filter(
    (item) =>
      (!statusFilter || item.status === statusFilter) &&
      (!keyword ||
        `${item.code} ${item.name} ${item.model} ${item.brand} ${item.serial_number}`
          .toLowerCase()
          .includes(keyword.toLowerCase())),
  );

  function patch(next: Partial<EquipmentInput>) {
    setForm((value) => ({ ...value, ...next }));
  }

  async function submit() {
    setError(null);
    if (!form.name.trim() || !form.category.trim()) {
      setError(new Error("设备名称与设备分类不能为空"));
      return;
    }
    const payload: EquipmentInput = {
      ...form,
      original_value: form.original_value ? form.original_value : null,
      idempotency_key: `eq-${editingId ?? "new"}-${Date.now()}`,
    };
    const ok = await run(
      () => (editingId ? updateEquipment(projectId, editingId, payload) : createEquipment(projectId, payload)),
      editingId ? "设备档案已更新" : "设备档案已创建",
    );
    if (ok) {
      setForm(EMPTY_FORM);
      setEditingId(null);
    }
  }

  async function openArchive(item: Equipment) {
    setError(null);
    setDetailError(null);
    setDetail(null);
    try {
      const response = await getEquipmentArchive(projectId, item.id);
      setDetail(response.data);
    } catch (cause) {
      setDetailError(cause);
    }
  }

  const categoryOptions = data.categories
    .filter((item) => item.kind === "category" && item.enabled)
    .map((item) => ({ value: item.code, label: item.name }));

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-3">
        <h3 className="font-medium">{editingId ? "编辑设备档案" : "新建设备档案"}</h3>
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="设备名称" required>
            <TextInput aria-label="设备名称" value={form.name} onChange={(event) => patch({ name: event.target.value })} />
          </Field>
          <Field label="设备分类" required>
            <Select
              aria-label="设备分类"
              includeEmpty="请选择分类"
              value={form.category}
              options={
                categoryOptions.length
                  ? categoryOptions
                  : data.categories
                      .filter((item) => item.kind === "category")
                      .map((item) => ({ value: item.code, label: item.name }))
              }
              onChange={(event) => patch({ category: event.target.value })}
            />
          </Field>
          <Field label="设备型号">
            <TextInput aria-label="设备型号" value={form.model} onChange={(event) => patch({ model: event.target.value })} />
          </Field>
          <Field label="设备规格">
            <TextInput
              aria-label="设备规格"
              value={form.specification}
              onChange={(event) => patch({ specification: event.target.value })}
            />
          </Field>
          <Field label="设备品牌">
            <TextInput aria-label="设备品牌" value={form.brand} onChange={(event) => patch({ brand: event.target.value })} />
          </Field>
          <Field label="生产厂家">
            <TextInput
              aria-label="生产厂家"
              value={form.manufacturer}
              onChange={(event) => patch({ manufacturer: event.target.value })}
            />
          </Field>
          <Field label="出厂编号">
            <TextInput
              aria-label="出厂编号"
              value={form.serial_number}
              onChange={(event) => patch({ serial_number: event.target.value })}
            />
          </Field>
          <Field label="设备来源">
            <Select
              aria-label="设备来源"
              value={form.source}
              options={SOURCE_OPTIONS}
              onChange={(event) => patch({ source: event.target.value as EquipmentInput["source"] })}
            />
          </Field>
          <Field label="购置日期">
            <TextInput
              aria-label="购置日期"
              type="date"
              value={form.purchase_date ?? ""}
              onChange={(event) => patch({ purchase_date: event.target.value || null })}
            />
          </Field>
          <Field label="设备原值">
            <TextInput
              aria-label="设备原值"
              type="number"
              step="0.01"
              min="0"
              value={form.original_value ?? ""}
              onChange={(event) => patch({ original_value: event.target.value || null })}
            />
          </Field>
          <Field label="所属单位">
            <TextInput
              aria-label="所属单位"
              value={form.owner_unit}
              onChange={(event) => patch({ owner_unit: event.target.value })}
            />
          </Field>
          <Field label="设备责任人">
            <TextInput
              aria-label="设备责任人"
              value={form.responsible_person}
              onChange={(event) => patch({ responsible_person: event.target.value })}
            />
          </Field>
          <Field label="计量单位">
            <TextInput aria-label="计量单位" value={form.unit} onChange={(event) => patch({ unit: event.target.value })} />
          </Field>
          <Field label="技术参数">
            <TextInput
              aria-label="技术参数"
              value={form.technical_params}
              onChange={(event) => patch({ technical_params: event.target.value })}
            />
          </Field>
          <Field label="备注">
            <TextArea
              aria-label="设备备注"
              rows={2}
              value={form.note}
              onChange={(event) => patch({ note: event.target.value })}
            />
          </Field>
        </div>
        <div className="flex gap-2">
          <Button type="button" disabled={saving} onClick={() => void submit()}>
            {saving ? "提交中…" : editingId ? "保存修改" : "创建设备"}
          </Button>
          {editingId ? (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setEditingId(null);
                setForm(EMPTY_FORM);
              }}
            >
              取消编辑
            </Button>
          ) : null}
        </div>
        <FormMessage error={error} />
        <p className="text-xs text-muted-foreground">
          设备编号由后端在并发安全的前提下自动生成，前端不提交编号，也不允许手工修改。
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <Field label="状态筛选">
          <Select
            aria-label="设备状态筛选"
            includeEmpty="全部状态"
            value={statusFilter}
            options={Object.entries(STATUS_LABELS).map(([value, label]) => ({ value, label }))}
            onChange={(event) => setStatusFilter(event.target.value)}
          />
        </Field>
        <Field label="关键字">
          <TextInput
            aria-label="设备关键字"
            placeholder="编号/名称/型号/出厂编号"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
        </Field>
        <span className="text-sm text-muted-foreground">共 {rows.length} 台</span>
      </div>

      <Table head={["编号", "名称", "分类", "型号", "来源", "责任人", "状态", "原值", "操作"]}>
        {rows.map((item) => (
          <tr key={item.id} className="border-t">
            <td className="p-2 font-mono text-xs">{item.code}</td>
            <td className="p-2">{item.name}</td>
            <td className="p-2">{item.category}</td>
            <td className="p-2">{item.model || "-"}</td>
            <td className="p-2">{SOURCE_LABELS[item.source] ?? item.source}</td>
            <td className="p-2">{item.responsible_person || "-"}</td>
            <td className="p-2">
              <Pill labelMap={STATUS_LABELS} toneMap={STATUS_TONES} status={item.status} />
            </td>
            <td className="p-2">{formatMoney(item.original_value)}</td>
            <td className="space-x-2 p-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setEditingId(item.id);
                  setForm({
                    name: item.name,
                    category: item.category,
                    model: item.model,
                    specification: item.specification,
                    brand: item.brand,
                    manufacturer: item.manufacturer,
                    serial_number: item.serial_number,
                    purchase_date: item.purchase_date,
                    original_value: item.original_value,
                    source: item.source,
                    owner_unit: item.owner_unit,
                    responsible_person: item.responsible_person,
                    technical_params: item.technical_params,
                    unit: item.unit,
                    equipment_type: item.equipment_type,
                    usage: item.usage,
                    note: item.note,
                  });
                }}
              >
                编辑
              </Button>
              <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => void openArchive(item)}>
                完整档案
              </Button>
              {item.status !== "disabled" && item.status !== "returned" ? (
                <ConfirmButton
                  label="停用"
                  confirmText={`确认停用设备 ${item.code}？停用后不能继续分配使用，历史记录保留。`}
                  disabled={saving}
                  onConfirm={() =>
                    run(
                      () => disableEquipment(projectId, item.id, { operator: "设备管理员", note: "档案停用" }),
                      "设备已停用",
                    )
                  }
                />
              ) : null}
            </td>
          </tr>
        ))}
        {rows.length === 0 ? (
          <tr>
            <td className="p-2 text-muted-foreground" colSpan={9}>
              暂无设备档案。
            </td>
          </tr>
        ) : null}
      </Table>

      {detailError !== null ? <FormMessage error={detailError} /> : null}
      {detail ? (
        <DetailPanel title={`设备档案 ${detail.equipment.code}`} onClose={() => setDetail(null)}>
          <div className="grid gap-2 md:grid-cols-2">
            <DetailRow label="设备名称">{detail.equipment.name}</DetailRow>
            <DetailRow label="设备分类">{detail.equipment.category}</DetailRow>
            <DetailRow label="型号 / 规格">
              {detail.equipment.model || "-"} / {detail.equipment.specification || "-"}
            </DetailRow>
            <DetailRow label="品牌 / 厂家">
              {detail.equipment.brand || "-"} / {detail.equipment.manufacturer || "-"}
            </DetailRow>
            <DetailRow label="出厂编号">{detail.equipment.serial_number || "-"}</DetailRow>
            <DetailRow label="购置日期">{formatDate(detail.equipment.purchase_date)}</DetailRow>
            <DetailRow label="设备原值">{formatMoney(detail.equipment.original_value)}</DetailRow>
            <DetailRow label="设备来源">{SOURCE_LABELS[detail.equipment.source] ?? detail.equipment.source}</DetailRow>
            <DetailRow label="所属单位">{detail.equipment.owner_unit || "-"}</DetailRow>
            <DetailRow label="设备责任人">{detail.equipment.responsible_person || "-"}</DetailRow>
            <DetailRow label="技术参数">{detail.equipment.technical_params || "-"}</DetailRow>
            <DetailRow label="当前状态">
              <Pill labelMap={STATUS_LABELS} toneMap={STATUS_TONES} status={detail.equipment.status} />
            </DetailRow>
            <DetailRow label="当前位置 / 区域">
              {detail.equipment.current_location || "-"} / {detail.equipment.current_area || "-"}
            </DetailRow>
            <DetailRow label="累计费用">{formatMoney(detail.total_cost)}</DetailRow>
            <DetailRow label="备注">{detail.equipment.note || "-"}</DetailRow>
          </div>

          <h4 className="font-medium">状态事件</h4>
          <EventTimeline events={detail.equipment.status_events} />

          <h4 className="font-medium">施工日志投入记录</h4>
          {detail.equipment.site_log_usages?.length ? (
            <Table
              head={[
                "日期",
                "日志编号",
                "施工地点",
                "设备名称",
                "设备编号",
                "使用台班",
                "使用时长",
                "工作状态",
                "故障情况",
                "备注",
                "来源",
              ]}
            >
              {detail.equipment.site_log_usages.map((usage) => (
                <tr key={`${usage.site_log_id}:${usage.equipment_id}`}>
                  <td>{formatDate(usage.log_date)}</td>
                  <td>{usage.log_no || "-"}</td>
                  <td>{usage.construction_location || "-"}</td>
                  <td>{usage.equipment_name || "-"}</td>
                  <td>{usage.equipment_no || "-"}</td>
                  <td>{formatNumber(usage.machine_shift)}</td>
                  <td>{formatNumber(usage.usage_hours)}</td>
                  <td>{usage.work_status || "-"}</td>
                  <td>{usage.fault_status || "-"}</td>
                  <td>{usage.remark || "-"}</td>
                  <td>
                    <a
                      href={`/site-logs?logId=${encodeURIComponent(usage.site_log_id)}`}
                      className="text-primary underline"
                    >
                      查看来源日志
                    </a>
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <p className="text-sm text-muted-foreground">暂无关联的施工日志投入记录。</p>
          )}

          <h4 className="font-medium">进退场记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.entries.map((entry) => (
              <li key={entry.id}>
                {entry.code} · {formatDate(entry.entry_date)} · {SOURCE_LABELS[entry.source] ?? entry.source} ·{" "}
                {entry.result ? CHECK_RESULT_LABELS[entry.result === "passed" ? "qualified" : "unqualified"] : "待验收"}
                {entry.reason ? `（原因：${entry.reason}）` : ""}
              </li>
            ))}
            {detail.entries.length === 0 ? <li className="text-muted-foreground">暂无进场记录。</li> : null}
            {detail.exits.map((exit) => (
              <li key={exit.id}>
                {exit.code} · 退场 {formatDate(exit.exit_date)} · {RECORD_STATUS_LABELS[exit.status] ?? exit.status}
              </li>
            ))}
          </ul>

          <h4 className="font-medium">使用记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.usages.map((usage) => (
              <li key={usage.id}>
                {usage.code} · {formatDate(usage.start_date)} ~ {formatDate(usage.actual_end_date)} · {usage.area || "-"} ·
                WBS {usage.wbs_task_code || "-"} · {formatNumber(usage.total_hours)} 小时 / {formatNumber(usage.total_shifts)} 台班
              </li>
            ))}
            {detail.usages.length === 0 ? <li className="text-muted-foreground">暂无使用记录。</li> : null}
          </ul>

          <h4 className="font-medium">检查记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.checks.map((check) => (
              <li key={check.id}>
                {check.code} · {formatDateTime(check.checked_at)} · {check.inspector} ·{" "}
                <Pill labelMap={CHECK_RESULT_LABELS} toneMap={CHECK_RESULT_TONES} status={check.result} />
                {check.issue_description ? ` · 问题：${check.issue_description}` : ""}
              </li>
            ))}
            {detail.checks.length === 0 ? <li className="text-muted-foreground">暂无检查记录。</li> : null}
          </ul>

          <h4 className="font-medium">保养记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.maintenances.map((item) => (
              <li key={item.id}>
                {item.code} · 计划 {formatDate(item.planned_date)} · {RECORD_STATUS_LABELS[item.status] ?? item.status} · 费用{" "}
                {formatMoney(item.cost)}
                {item.next_planned_date ? ` · 下次 ${formatDate(item.next_planned_date)}` : ""}
              </li>
            ))}
            {detail.maintenances.length === 0 ? <li className="text-muted-foreground">暂无保养记录。</li> : null}
          </ul>

          <h4 className="font-medium">故障与维修记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.faults.map((fault) => (
              <li key={fault.id}>
                {fault.code} · {SEVERITY_LABELS[fault.severity] ?? fault.severity} · {formatDateTime(fault.discovered_at)} ·{" "}
                {fault.description}
              </li>
            ))}
            {detail.faults.length === 0 ? <li className="text-muted-foreground">暂无故障记录。</li> : null}
            {detail.repairs.map((repair) => (
              <li key={repair.id}>
                {repair.code} · <Pill labelMap={REPAIR_STATUS_LABELS} toneMap={REPAIR_STATUS_TONES} status={repair.status} />{" "}
                · 费用 {formatMoney(repair.cost)} · 验收{" "}
                {repair.acceptance_result ? (repair.acceptance_result === "passed" ? "通过" : "不通过") : "未验收"}
              </li>
            ))}
          </ul>

          <h4 className="font-medium">调拨记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.transfers.map((transfer) => (
              <li key={transfer.id}>
                {transfer.code} · {formatDate(transfer.transfer_date)} · {transfer.from_project_id} →{" "}
                {transfer.to_project_id} · {RECORD_STATUS_LABELS[transfer.status] ?? transfer.status}
              </li>
            ))}
            {detail.transfers.length === 0 ? <li className="text-muted-foreground">暂无调拨记录。</li> : null}
          </ul>

          <h4 className="font-medium">费用记录</h4>
          <ul className="space-y-1 text-sm">
            {detail.costs.map((cost) => (
              <li key={cost.id}>
                {cost.code} · {COST_CATEGORY_LABELS[cost.category] ?? cost.category} · {formatMoney(cost.amount)} ·{" "}
                {formatDate(cost.occurred_on)}
              </li>
            ))}
            {detail.costs.length === 0 ? <li className="text-muted-foreground">暂无费用记录。</li> : null}
          </ul>

          <h4 className="font-medium">档案预警</h4>
          <ul className="space-y-1 text-sm">
            {detail.warnings.map((warning) => (
              <li key={`${warning.source_kind}-${warning.source_id}-${warning.type}`}>
                <Pill
                  labelMap={WARNING_TYPE_LABELS}
                  toneMap={WARNING_SEVERITY_TONES}
                  status={warning.type}
                />{" "}
                {warning.rule}：{warning.trigger}（来源 {warning.source_kind} {warning.source_code || "-"}）
              </li>
            ))}
            {detail.warnings.length === 0 ? <li className="text-muted-foreground">当前无预警。</li> : null}
          </ul>
        </DetailPanel>
      ) : null}
      <p className="text-xs text-muted-foreground">
        档案中的历史记录均为后端追加式保存；停用或退场后历史使用、检查、保养与维修记录继续保留。档案条目类型包含
        {Object.values(ARCHIVE_KIND_LABELS).join("、")}。
      </p>
    </div>
  );
}
