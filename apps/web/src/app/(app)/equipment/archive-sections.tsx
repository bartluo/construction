"use client";

/** 设备档案与预警：追加式档案时间线与可追溯预警（每条预警带来源单据与触发规则）。 */

import { useEffect, useState } from "react";

import {
  getEquipmentArchive,
  listEquipmentArchive,
  type EquipmentArchive,
  type EquipmentArchiveEntry,
} from "@/lib/api-client";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  Field,
  Pill,
  Select,
  Table,
  TextInput,
  actionErrorText,
} from "./ui";
import {
  ARCHIVE_KINDS,
  ARCHIVE_KIND_LABELS,
  RECORD_STATUS_LABELS,
  RECORD_STATUS_TONES,
  SEVERITY_LABELS,
  SEVERITY_TONES,
  STATUS_LABELS,
  STATUS_TONES,
  WARNING_SEVERITY_TONES,
  WARNING_TYPE_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  type DataSectionProps,
} from "./types";

export function EquipmentWarningSection({ projectId, data, saving, run }: DataSectionProps) {
  const [kind, setKind] = useState("");
  const [keyword, setKeyword] = useState("");
  const [detail, setDetail] = useState<EquipmentArchive | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const [entries, setEntries] = useState<EquipmentArchiveEntry[]>([]);
  const [entriesLoading, setEntriesLoading] = useState(false);
  const [entriesError, setEntriesError] = useState<unknown>(null);
  const [entriesRefresh, setEntriesRefresh] = useState(0);

  // 档案条目由后端 /archive 汇总接口提供；筛选变化时重新查询，前端不做业务聚合。
  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setEntriesLoading(true);
    setEntriesError(null);
    listEquipmentArchive(projectId, { kind: kind || undefined, keyword: keyword || undefined })
      .then((response) => {
        if (current) setEntries(response.data);
      })
      .catch((cause: unknown) => {
        if (current) setEntriesError(cause);
      })
      .finally(() => {
        if (current) setEntriesLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, kind, keyword, entriesRefresh]);

  const warnings = data.warnings.filter((item) => !typeFilter || item.type === typeFilter);

  async function openArchive(equipmentId: string) {
    await run(async () => {
      const response = await getEquipmentArchive(projectId, equipmentId);
      setDetail(response.data);
    });
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <h3 className="font-medium">设备预警</h3>
        <p className="text-xs text-muted-foreground">
          每条预警均标注触发规则与来源单据，可追溯到具体保养计划、检查计划、故障单或维修单。
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="预警类型">
            <Select
              aria-label="预警类型筛选"
              includeEmpty="全部类型"
              value={typeFilter}
              options={Object.entries(WARNING_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
              onChange={(event) => setTypeFilter(event.target.value)}
            />
          </Field>
          <span className="text-sm text-muted-foreground">共 {warnings.length} 条预警</span>
        </div>
        <Table head={["预警类型", "设备", "来源", "触发规则", "触发原因", "截止日期", "逾期天数", "严重程度", "操作"]}>
          {warnings.map((warning) => (
            <tr key={`${warning.type}-${warning.source_kind}-${warning.source_id}-${warning.equipment_id}`} className="border-t">
              <td className="p-2">
                <Pill labelMap={WARNING_TYPE_LABELS} toneMap={WARNING_SEVERITY_TONES} status={warning.type} />
              </td>
              <td className="p-2">
                {warning.equipment_code} {warning.equipment_name}
              </td>
              <td className="p-2">
                {warning.source_kind} {warning.source_code || warning.source_id}
              </td>
              <td className="p-2 text-xs">{warning.rule}</td>
              <td className="p-2 text-xs">{warning.trigger}</td>
              <td className="p-2">{formatDate(warning.due_date)}</td>
              <td className="p-2">{warning.overdue_days || "-"}</td>
              <td className="p-2">
                <Pill labelMap={SEVERITY_LABELS} toneMap={SEVERITY_TONES} status={warning.severity} />
              </td>
              <td className="p-2">
                <button
                  type="button"
                  className="text-sm underline"
                  onClick={() => void openArchive(warning.equipment_id)}
                >
                  查看档案
                </button>
              </td>
            </tr>
          ))}
          {warnings.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={9}>
                当前无设备预警。
              </td>
            </tr>
          ) : null}
        </Table>
      </div>

      <div className="space-y-2">
        <h3 className="font-medium">设备档案条目</h3>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="档案类型">
            <Select
              aria-label="档案类型筛选"
              value={kind}
              options={ARCHIVE_KINDS}
              onChange={(event) => setKind(event.target.value)}
            />
          </Field>
          <Field label="关键字">
            <TextInput aria-label="档案关键字" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </Field>
          <span className="text-sm text-muted-foreground">
            {entriesLoading ? "正在加载档案条目…" : `共 ${entries.length} 条`}
          </span>
        </div>
        {entriesError ? (
          <p role="alert" className="text-sm text-destructive">
            档案条目加载失败：{actionErrorText(entriesError)}
            <button type="button" className="ml-2 underline" onClick={() => setEntriesRefresh((value) => value + 1)}>
              重新加载
            </button>
          </p>
        ) : null}
        <Table head={["类型", "单号", "设备", "标题", "状态", "发生日期"]}>
          {entries.map((entry) => (
            <tr key={`${entry.kind}-${entry.id}`} className="border-t">
              <td className="p-2">{ARCHIVE_KIND_LABELS[entry.kind] ?? entry.kind}</td>
              <td className="p-2 font-mono text-xs">{entry.code}</td>
              <td className="p-2">{entry.equipment_code}</td>
              <td className="p-2">{entry.title}</td>
              <td className="p-2">
                <Pill labelMap={RECORD_STATUS_LABELS} toneMap={RECORD_STATUS_TONES} status={entry.status} />
              </td>
              <td className="p-2">{formatDate(entry.occurred_on)}</td>
            </tr>
          ))}
          {entries.length === 0 ? (
            <tr>
              <td className="p-2 text-muted-foreground" colSpan={6}>
                暂无档案条目。
              </td>
            </tr>
          ) : null}
        </Table>
      </div>

      {detail ? (
        <DetailPanel title={`设备档案 ${detail.equipment.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="设备名称">{detail.equipment.name}</DetailRow>
          <DetailRow label="当前状态">
            <Pill labelMap={STATUS_LABELS} toneMap={STATUS_TONES} status={detail.equipment.status} />
          </DetailRow>
          <DetailRow label="累计费用">{formatMoney(detail.total_cost)}</DetailRow>
          <DetailRow label="进场记录">{detail.entries.length} 条</DetailRow>
          <DetailRow label="使用记录">{detail.usages.length} 条</DetailRow>
          <DetailRow label="检查记录">{detail.checks.length} 条</DetailRow>
          <DetailRow label="保养记录">{detail.maintenances.length} 条</DetailRow>
          <DetailRow label="故障 / 维修">{detail.faults.length} / {detail.repairs.length}</DetailRow>
          <DetailRow label="调拨 / 退场">{detail.transfers.length} / {detail.exits.length}</DetailRow>
          <DetailRow label="最近更新">{formatDateTime(detail.equipment.updated_at)}</DetailRow>
          <h4 className="font-medium">设备状态事件</h4>
          <EventTimeline events={detail.equipment.status_events} />
        </DetailPanel>
      ) : null}
    </div>
  );
}
