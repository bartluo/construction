/** 安全检查、安全隐患、整改通知、整改处理、复查验收分区。 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  convertSafetyInspection,
  createSafetyInspection,
  createSafetyInspectionPlan,
  createSafetyIssue,
  createSafetyRectification,
  createSafetyReview,
  deleteSafetyIssue,
  escalateSafetyIssue,
  getSafetyInspection,
  getSafetyIssue,
  getSafetyIssueTimeline,
  markSafetyRectificationsOverdue,
  returnSafetyRectification,
  submitSafetyRectification,
  updateSafetyInspection,
  updateSafetyIssue,
  type SafetyInspection,
  type SafetyInspectionItemInput,
  type SafetyIssue,
  type SafetyTimelineEvent,
} from "@/lib/api-client";
import type { SiteLog } from "@/lib/site-log-api";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  INSPECTION_TYPES,
  INSPECTION_TYPE_LABELS,
  ISSUE_SEVERITY_LABELS,
  ISSUE_SEVERITY_TONES,
  ISSUE_STATUS_LABELS,
  ISSUE_STATUS_TONES,
  ISSUE_TYPE_LABELS,
  ITEM_RESULT_LABELS,
  ITEM_RESULT_TONES,
  IssueTimeline,
  RECTIFICATION_STATUS_LABELS,
  RECTIFICATION_STATUS_TONES,
  REVIEW_RESULT_LABELS,
  REVIEW_RESULT_TONES,
  StatusPill,
  formatDateTime,
  nowLocalInput,
  sectionError,
  todayIso,
  type DataSectionProps,
} from "./types";

const FIELD = "rounded border px-2 py-1 text-sm";

function errorText(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause);
}

function isoDateTime(value: string): string {
  return value.length === 16 ? `${value}:00Z` : value;
}

function siteLogLabel(log: SiteLog): string {
  return `${log.log_no}｜${log.log_date}｜${log.title}`;
}

/* ------------------------------ 安全检查 ------------------------------ */

interface DraftItem {
  key: string;
  name: string;
  result: string;
  standard: string;
}

export function SafetyInspectionsSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
  initialInspectionId,
}: DataSectionProps & { initialInspectionId?: string | null }) {
  const [title, setTitle] = useState("");
  const [type, setType] = useState("daily");
  const [area, setArea] = useState("");
  const [location, setLocation] = useState("");
  const [inspector, setInspector] = useState("");
  const [inspectedAt, setInspectedAt] = useState(nowLocalInput());
  const [hazardId, setHazardId] = useState("");
  const [siteLogId, setSiteLogId] = useState("");
  const [items, setItems] = useState<DraftItem[]>([
    { key: "1", name: "", result: "qualified", standard: "" },
  ]);
  const [formError, setFormError] = useState("");

  const [planTitle, setPlanTitle] = useState("");
  const [planType, setPlanType] = useState("daily");
  const [planDate, setPlanDate] = useState(todayIso());
  const [planInspector, setPlanInspector] = useState("");

  const [selected, setSelected] = useState<SafetyInspection | null>(null);
  const [detailSiteLogId, setDetailSiteLogId] = useState("");
  const [detailError, setDetailError] = useState("");
  const focusHandled = useRef<string | null>(null);

  const [convertIds, setConvertIds] = useState<string[]>([]);
  const [convertTitle, setConvertTitle] = useState("");
  const [convertSeverity, setConvertSeverity] = useState("minor");
  const [convertUnit, setConvertUnit] = useState("");
  const [convertPerson, setConvertPerson] = useState("");
  const [convertDeadline, setConvertDeadline] = useState(todayIso());
  const [convertError, setConvertError] = useState("");

  function addItem() {
    setItems((value) => [
      ...value,
      { key: String(Date.now()), name: "", result: "qualified", standard: "" },
    ]);
  }

  function updateItem(key: string, patch: Partial<DraftItem>) {
    setItems((value) => value.map((item) => (item.key === key ? { ...item, ...patch } : item)));
  }

  async function submitCreate() {
    if (!title.trim() || !inspector.trim()) {
      setFormError("检查主题与检查人不能为空");
      return;
    }
    const payload: SafetyInspectionItemInput[] = items
      .filter((item) => item.name.trim())
      .map((item) => ({ name: item.name.trim(), result: item.result, standard: item.standard }));
    if (payload.length === 0) {
      setFormError("至少需要填写一个检查项");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyInspection(projectId, {
          title: title.trim(),
          type,
          area,
          location,
          inspector: inspector.trim(),
          inspected_at: isoDateTime(inspectedAt),
          items: payload,
          hazard_id: hazardId || null,
          site_log_id: siteLogId || null,
        }),
      "安全检查已提交",
    );
    if (ok) {
      setTitle("");
      setSiteLogId("");
      setItems([{ key: String(Date.now()), name: "", result: "qualified", standard: "" }]);
      onReload();
    }
  }

  async function submitPlan() {
    if (!planTitle.trim()) {
      setFormError("检查计划标题不能为空");
      return;
    }
    const ok = await run(
      () =>
        createSafetyInspectionPlan(projectId, {
          title: planTitle.trim(),
          type: planType,
          planned_date: planDate,
          inspector: planInspector,
        }),
      "检查计划已登记",
    );
    if (ok) {
      setPlanTitle("");
      onReload();
    }
  }

  const openDetail = useCallback(async (inspectionId: string) => {
    setDetailError("");
    try {
      const response = await getSafetyInspection(projectId, inspectionId);
      setSelected(response.data);
      setDetailSiteLogId(response.data.site_log_id ?? "");
      setConvertIds(response.data.items.filter((item) => item.result === "unqualified").map((item) => item.id));
      setConvertTitle(`${response.data.title} 不合格项整改`);
      setConvertUnit(response.data.items[0]?.name ? "" : "");
    } catch (cause) {
      setDetailError(errorText(cause));
    }
  }, [projectId]);

  useEffect(() => {
    if (!initialInspectionId || focusHandled.current === initialInspectionId) return;
    focusHandled.current = initialInspectionId;
    void openDetail(initialInspectionId);
  }, [initialInspectionId, openDetail]);

  async function saveDescription() {
    if (!selected) return;
    const ok = await run(
      () => updateSafetyInspection(projectId, selected.id, { description: selected.description }),
      "检查说明已更新",
    );
    if (ok) {
      onReload();
      void openDetail(selected.id);
    }
  }

  async function saveSiteLogLink() {
    if (!selected) return;
    const ok = await run(
      () =>
        updateSafetyInspection(projectId, selected.id, {
          site_log_id: detailSiteLogId || null,
        }),
      "施工日志关联已更新",
    );
    if (ok) {
      onReload();
      void openDetail(selected.id);
    }
  }

  async function submitConvert() {
    if (!selected) return;
    if (convertIds.length === 0) {
      setConvertError("请选择至少一个不合格项");
      return;
    }
    if (!convertTitle.trim() || !convertUnit.trim() || !convertPerson.trim()) {
      setConvertError("隐患标题、责任单位与责任人不能为空");
      return;
    }
    setConvertError("");
    const ok = await run(
      () =>
        convertSafetyInspection(projectId, selected.id, {
          title: convertTitle.trim(),
          item_ids: convertIds,
          type: "other",
          severity: convertSeverity,
          location: selected.location,
          responsible_unit: convertUnit.trim(),
          responsible_person: convertPerson.trim(),
          rectification_deadline: convertDeadline,
          hazard_id: selected.hazard_id,
        }),
      "不合格项已转为安全隐患",
    );
    if (ok) {
      onReload();
      void openDetail(selected.id);
    }
  }

  const unqualifiedItems = selected?.items.filter((item) => item.result === "unqualified") ?? [];

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-3">
        <div className="space-y-2 rounded-lg border p-3 md:col-span-2">
          <h3 className="font-medium">录入安全检查</h3>
          <div className="grid gap-2 md:grid-cols-2">
            <label className="block text-sm">
              检查主题
              <input aria-label="检查主题" className={`${FIELD} mt-1 w-full`} value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <label className="block text-sm">
              检查类型
              <select aria-label="检查类型" className={`${FIELD} mt-1 w-full`} value={type} onChange={(e) => setType(e.target.value)}>
                {INSPECTION_TYPES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              区域
              <input aria-label="检查区域" className={`${FIELD} mt-1 w-full`} value={area} onChange={(e) => setArea(e.target.value)} />
            </label>
            <label className="block text-sm">
              部位
              <input aria-label="检查部位" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
            </label>
            <label className="block text-sm">
              检查人
              <input aria-label="检查人" className={`${FIELD} mt-1 w-full`} value={inspector} onChange={(e) => setInspector(e.target.value)} />
            </label>
            <label className="block text-sm">
              检查时间
              <input aria-label="检查时间" type="datetime-local" className={`${FIELD} mt-1 w-full`} value={inspectedAt} onChange={(e) => setInspectedAt(e.target.value)} />
            </label>
            <label className="block text-sm md:col-span-2">
              关联危险源
              <select aria-label="关联危险源（检查）" className={`${FIELD} mt-1 w-full`} value={hazardId} onChange={(e) => setHazardId(e.target.value)}>
                <option value="">不关联</option>
                {data.hazards.map((hazard) => (
                  <option key={hazard.id} value={hazard.id}>
                    {hazard.code} {hazard.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm md:col-span-2">
              关联施工日志
              <select aria-label="关联施工日志（检查）" className={`${FIELD} mt-1 w-full`} value={siteLogId} onChange={(e) => setSiteLogId(e.target.value)}>
                <option value="">不关联</option>
                {data.siteLogs.map((log) => (
                  <option key={log.id} value={log.id}>
                    {siteLogLabel(log)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <h4 className="text-sm font-medium">检查项（提交后结果不可覆盖）</h4>
          {items.map((item, index) => (
            <div key={item.key} className="grid gap-2 md:grid-cols-3">
              <label className="block text-sm">
                {`检查项 ${index + 1}`}
                <input
                  aria-label={`检查项 ${index + 1}`}
                  className={`${FIELD} mt-1 w-full`}
                  value={item.name}
                  onChange={(e) => updateItem(item.key, { name: e.target.value })}
                />
              </label>
              <label className="block text-sm">
                结果
                <select
                  aria-label={`检查项 ${index + 1} 结果`}
                  className={`${FIELD} mt-1 w-full`}
                  value={item.result}
                  onChange={(e) => updateItem(item.key, { result: e.target.value })}
                >
                  {Object.entries(ITEM_RESULT_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                标准要求
                <input
                  aria-label={`检查项 ${index + 1} 标准`}
                  className={`${FIELD} mt-1 w-full`}
                  value={item.standard}
                  onChange={(e) => updateItem(item.key, { standard: e.target.value })}
                />
              </label>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" onClick={addItem}>
              添加检查项
            </Button>
            <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
              {saving ? "提交中…" : "提交检查记录"}
            </Button>
          </div>
          {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        </div>

        <div className="space-y-2 rounded-lg border p-3">
          <h3 className="font-medium">检查计划</h3>
          <label className="block text-sm">
            计划标题
            <input aria-label="检查计划标题" className={`${FIELD} mt-1 w-full`} value={planTitle} onChange={(e) => setPlanTitle(e.target.value)} />
          </label>
          <label className="block text-sm">
            检查类型
            <select aria-label="计划检查类型" className={`${FIELD} mt-1 w-full`} value={planType} onChange={(e) => setPlanType(e.target.value)}>
              {INSPECTION_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            计划日期
            <input aria-label="计划日期" type="date" className={`${FIELD} mt-1 w-full`} value={planDate} onChange={(e) => setPlanDate(e.target.value)} />
          </label>
          <label className="block text-sm">
            检查人
            <input aria-label="计划检查人" className={`${FIELD} mt-1 w-full`} value={planInspector} onChange={(e) => setPlanInspector(e.target.value)} />
          </label>
          <Button type="button" size="sm" disabled={saving} onClick={() => void submitPlan()}>
            登记计划
          </Button>
          <h4 className="pt-2 text-sm font-medium">计划列表</h4>
          {data.inspectionPlans.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无检查计划。</p>
          ) : (
            <ul aria-label="检查计划列表" className="space-y-1 text-sm">
              {data.inspectionPlans.map((plan) => (
                <li key={plan.id} className="rounded border p-2">
                  <div className="font-medium">
                    {plan.code} {plan.title}
                  </div>
                  <div className="text-muted-foreground">
                    {INSPECTION_TYPE_LABELS[plan.type] ?? plan.type} · {plan.planned_date} · 已执行{" "}
                    {plan.executed_count} 次
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
      {loading && data.inspections.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载安全检查记录…</p>
      ) : data.inspections.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无安全检查记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="安全检查记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">主题</th>
                <th className="p-2">类型</th>
                <th className="p-2">检查人</th>
                <th className="p-2">检查时间</th>
                <th className="p-2">结果</th>
                <th className="p-2">不合格项</th>
                <th className="p-2">转隐患</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.inspections.map((inspection) => (
                <tr key={inspection.id} className="border-t">
                  <td className="p-2">{inspection.code}</td>
                  <td className="p-2">{inspection.title}</td>
                  <td className="p-2">{INSPECTION_TYPE_LABELS[inspection.type] ?? inspection.type}</td>
                  <td className="p-2">{inspection.inspector}</td>
                  <td className="p-2">{formatDateTime(inspection.inspected_at)}</td>
                  <td className="p-2">
                    <StatusPill toneMap={ITEM_RESULT_TONES} labelMap={ITEM_RESULT_LABELS} status={inspection.result} />
                  </td>
                  <td className="p-2">
                    {inspection.items.filter((item) => item.result === "unqualified").length}
                  </td>
                  <td className="p-2">{inspection.issue_count}</td>
                  <td className="p-2">
                    <button type="button" className="underline" onClick={() => void openDetail(inspection.id)}>
                      详情
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected ? (
        <DetailPanel title={`安全检查详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="主题">{selected.title}</DetailRow>
          <DetailRow label="类型">{INSPECTION_TYPE_LABELS[selected.type] ?? selected.type}</DetailRow>
          <DetailRow label="区域 / 部位">{`${selected.area || "-"} / ${selected.location || "-"}`}</DetailRow>
          <DetailRow label="检查人">{selected.inspector}</DetailRow>
          <DetailRow label="检查时间">{formatDateTime(selected.inspected_at)}</DetailRow>
          <DetailRow label="结果">
            <StatusPill toneMap={ITEM_RESULT_TONES} labelMap={ITEM_RESULT_LABELS} status={selected.result} />
          </DetailRow>
          <DetailRow label="来源施工日志">
            {selected.site_log_id ? (
              <div className="space-y-1">
                <span>
                  {(() => {
                    const linked = data.siteLogs.find((log) => log.id === selected.site_log_id);
                    return linked ? siteLogLabel(linked) : selected.site_log_id;
                  })()}
                </span>
                <Link
                  className="block text-blue-600 underline"
                  href={`/site-logs?projectId=${encodeURIComponent(projectId)}&logId=${encodeURIComponent(selected.site_log_id)}`}
                >
                  查看施工日志详情
                </Link>
              </div>
            ) : (
              <span>未关联施工日志</span>
            )}
          </DetailRow>
          <table aria-label="检查项明细" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">检查项</th>
                <th className="p-2">标准</th>
                <th className="p-2">结果</th>
              </tr>
            </thead>
            <tbody>
              {selected.items.map((item) => (
                <tr key={item.id} className="border-t">
                  <td className="p-2">{item.name}</td>
                  <td className="p-2">{item.standard || "-"}</td>
                  <td className="p-2">
                    <StatusPill toneMap={ITEM_RESULT_TONES} labelMap={ITEM_RESULT_LABELS} status={item.result} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <label className="block text-sm">
            检查说明（提交后仍可补充说明，结果不可修改）
            <textarea
              aria-label="检查说明"
              className={`${FIELD} mt-1 w-full`}
              rows={2}
              value={selected.description}
              onChange={(e) => setSelected({ ...selected, description: e.target.value })}
            />
          </label>
          <Button type="button" size="sm" disabled={saving} onClick={() => void saveDescription()}>
            保存说明
          </Button>

          <div className="space-y-2 rounded border p-3">
            <h4 className="text-sm font-medium">施工日志关联（仅改变显式关联，不改变检查结论）</h4>
            <label className="block text-sm">
              关联施工日志
              <select
                aria-label="编辑关联施工日志"
                className={`${FIELD} mt-1 w-full`}
                value={detailSiteLogId}
                onChange={(e) => setDetailSiteLogId(e.target.value)}
              >
                <option value="">不关联（解除关联）</option>
                {data.siteLogs.map((log) => (
                  <option key={log.id} value={log.id}>
                    {siteLogLabel(log)}
                  </option>
                ))}
              </select>
            </label>
            <Button type="button" size="sm" disabled={saving} onClick={() => void saveSiteLogLink()}>
              保存关联
            </Button>
          </div>

          {unqualifiedItems.length > 0 ? (
            <div className="space-y-2 rounded border border-amber-500 p-3">
              <h4 className="font-medium">不合格项转安全隐患</h4>
              {unqualifiedItems.map((item) => (
                <label key={item.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    aria-label={`转隐患 ${item.name}`}
                    checked={convertIds.includes(item.id)}
                    onChange={(e) =>
                      setConvertIds((value) =>
                        e.target.checked ? [...value, item.id] : value.filter((id) => id !== item.id),
                      )
                    }
                  />
                  {item.name}
                </label>
              ))}
              <div className="grid gap-2 md:grid-cols-2">
                <label className="block text-sm">
                  隐患标题
                  <input aria-label="隐患标题" className={`${FIELD} mt-1 w-full`} value={convertTitle} onChange={(e) => setConvertTitle(e.target.value)} />
                </label>
                <label className="block text-sm">
                  严重程度
                  <select aria-label="隐患严重程度" className={`${FIELD} mt-1 w-full`} value={convertSeverity} onChange={(e) => setConvertSeverity(e.target.value)}>
                    {Object.entries(ISSUE_SEVERITY_LABELS).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm">
                  责任单位
                  <input aria-label="隐患责任单位" className={`${FIELD} mt-1 w-full`} value={convertUnit} onChange={(e) => setConvertUnit(e.target.value)} />
                </label>
                <label className="block text-sm">
                  责任人
                  <input aria-label="隐患责任人" className={`${FIELD} mt-1 w-full`} value={convertPerson} onChange={(e) => setConvertPerson(e.target.value)} />
                </label>
                <label className="block text-sm">
                  整改期限
                  <input aria-label="隐患整改期限" type="date" className={`${FIELD} mt-1 w-full`} value={convertDeadline} onChange={(e) => setConvertDeadline(e.target.value)} />
                </label>
              </div>
              {convertError ? <p role="alert" className="text-sm text-red-600">{convertError}</p> : null}
              <Button type="button" size="sm" disabled={saving} onClick={() => void submitConvert()}>
                生成安全隐患
              </Button>
            </div>
          ) : null}
        </DetailPanel>
      ) : null}
    </div>
  );
}

/* ------------------------------ 安全隐患 ------------------------------ */

export function SafetyIssuesSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
  initialIssueId,
}: DataSectionProps & { initialIssueId?: string | null }) {
  const [title, setTitle] = useState("");
  const [type, setType] = useState("other");
  const [severity, setSeverity] = useState("minor");
  const [location, setLocation] = useState("");
  const [responsibleUnit, setResponsibleUnit] = useState("");
  const [responsiblePerson, setResponsiblePerson] = useState("");
  const [deadline, setDeadline] = useState(todayIso());
  const [hazardId, setHazardId] = useState("");
  const [inspectionId, setInspectionId] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState("");

  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [keyword, setKeyword] = useState("");

  const [selected, setSelected] = useState<SafetyIssue | null>(null);
  const [timeline, setTimeline] = useState<SafetyTimelineEvent[]>([]);
  const [detailError, setDetailError] = useState("");
  const [escalateReason, setEscalateReason] = useState("");
  const focusIssueHandled = useRef<string | null>(null);

  const filtered = data.issues.filter((issue) => {
    if (statusFilter && issue.status !== statusFilter) return false;
    if (severityFilter && issue.severity !== severityFilter) return false;
    if (keyword && !`${issue.code} ${issue.title} ${issue.location}`.includes(keyword)) return false;
    return true;
  });

  async function submitCreate() {
    if (!title.trim() || !location.trim() || !responsibleUnit.trim() || !responsiblePerson.trim()) {
      setFormError("标题、部位、责任单位与责任人不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyIssue(projectId, {
          title: title.trim(),
          type,
          severity,
          location: location.trim(),
          description,
          responsible_unit: responsibleUnit.trim(),
          responsible_person: responsiblePerson.trim(),
          rectification_deadline: deadline,
          hazard_id: hazardId || null,
          inspection_id: inspectionId || null,
        }),
      "安全隐患已登记",
    );
    if (ok) {
      setTitle("");
      onReload();
    }
  }

  async function openDetail(issueId: string) {
    setDetailError("");
    try {
      const [issue, events] = await Promise.all([
        getSafetyIssue(projectId, issueId),
        getSafetyIssueTimeline(projectId, issueId),
      ]);
      setSelected(issue.data);
      setTimeline(events.data);
    } catch (cause) {
      setDetailError(errorText(cause));
    }
  }

  // 来源施工日志深链：项目就绪后，携带 issueId 时直接打开对应隐患详情。
  useEffect(() => {
    if (!initialIssueId || focusIssueHandled.current === initialIssueId) return;
    focusIssueHandled.current = initialIssueId;
    void openDetail(initialIssueId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialIssueId]);

  async function saveIssue() {
    if (!selected) return;
    const ok = await run(
      () => updateSafetyIssue(projectId, selected.id, { description: selected.description }),
      "隐患说明已更新",
    );
    if (ok) {
      onReload();
      void openDetail(selected.id);
    }
  }

  async function submitEscalate() {
    if (!selected) return;
    if (!escalateReason.trim()) {
      setDetailError("升级原因不能为空");
      return;
    }
    const ok = await run(
      () =>
        escalateSafetyIssue(projectId, selected.id, {
          reason: escalateReason.trim(),
          operator: responsiblePerson,
        }),
      "隐患已升级",
    );
    if (ok) {
      setEscalateReason("");
      onReload();
      void openDetail(selected.id);
    }
  }

  async function submitDelete(issue: SafetyIssue) {
    if (!window.confirm(`确认删除安全隐患 ${issue.code}？已关闭隐患与存在活动整改任务的隐患无法删除。`)) {
      return;
    }
    const ok = await run(() => deleteSafetyIssue(projectId, issue.id), "安全隐患已删除");
    if (ok) {
      if (selected?.id === issue.id) setSelected(null);
      onReload();
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记安全隐患</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm md:col-span-2">
            隐患标题
            <input aria-label="安全隐患标题" className={`${FIELD} mt-1 w-full`} value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="block text-sm">
            隐患类型
            <select aria-label="安全隐患类型" className={`${FIELD} mt-1 w-full`} value={type} onChange={(e) => setType(e.target.value)}>
              {Object.entries(ISSUE_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            严重程度
            <select aria-label="安全隐患严重程度" className={`${FIELD} mt-1 w-full`} value={severity} onChange={(e) => setSeverity(e.target.value)}>
              {Object.entries(ISSUE_SEVERITY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            部位
            <input aria-label="安全隐患部位" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
          <label className="block text-sm">
            整改期限
            <input aria-label="整改期限" type="date" className={`${FIELD} mt-1 w-full`} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </label>
          <label className="block text-sm">
            责任单位
            <input aria-label="安全隐患责任单位" className={`${FIELD} mt-1 w-full`} value={responsibleUnit} onChange={(e) => setResponsibleUnit(e.target.value)} />
          </label>
          <label className="block text-sm">
            责任人
            <input aria-label="安全隐患责任人" className={`${FIELD} mt-1 w-full`} value={responsiblePerson} onChange={(e) => setResponsiblePerson(e.target.value)} />
          </label>
          <label className="block text-sm">
            关联危险源
            <select aria-label="隐患关联危险源" className={`${FIELD} mt-1 w-full`} value={hazardId} onChange={(e) => setHazardId(e.target.value)}>
              <option value="">不关联</option>
              {data.hazards.map((hazard) => (
                <option key={hazard.id} value={hazard.id}>
                  {hazard.code} {hazard.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            关联检查记录
            <select aria-label="隐患关联检查" className={`${FIELD} mt-1 w-full`} value={inspectionId} onChange={(e) => setInspectionId(e.target.value)}>
              <option value="">不关联</option>
              {data.inspections.map((inspection) => (
                <option key={inspection.id} value={inspection.id}>
                  {inspection.code} {inspection.title}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm md:col-span-3">
            隐患描述
            <textarea aria-label="隐患描述" className={`${FIELD} mt-1 w-full`} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "登记隐患"}
        </Button>
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">状态</span>
          <select aria-label="隐患状态筛选" className={FIELD} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(ISSUE_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">严重程度</span>
          <select aria-label="隐患严重程度筛选" className={FIELD} value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(ISSUE_SEVERITY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">关键字</span>
          <input aria-label="隐患关键字" className={FIELD} value={keyword} onChange={(e) => setKeyword(e.target.value)} />
        </label>
        <Button type="button" variant="outline" size="sm" disabled={loading} onClick={onReload}>
          {loading ? "加载中…" : "刷新列表"}
        </Button>
      </div>

      {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
      {loading && data.issues.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载安全隐患…</p>
      ) : filtered.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无安全隐患记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="安全隐患列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">标题</th>
                <th className="p-2">严重程度</th>
                <th className="p-2">部位</th>
                <th className="p-2">责任单位</th>
                <th className="p-2">整改期限</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((issue) => (
                <tr key={issue.id} className="border-t">
                  <td className="p-2">{issue.code}</td>
                  <td className="p-2">{issue.title}</td>
                  <td className="p-2">
                    <StatusPill toneMap={ISSUE_SEVERITY_TONES} labelMap={ISSUE_SEVERITY_LABELS} status={issue.severity} />
                  </td>
                  <td className="p-2">{issue.location}</td>
                  <td className="p-2">{issue.responsible_unit}</td>
                  <td className="p-2">{issue.rectification_deadline}</td>
                  <td className="p-2">
                    <StatusPill toneMap={ISSUE_STATUS_TONES} labelMap={ISSUE_STATUS_LABELS} status={issue.status} />
                  </td>
                  <td className="p-2">
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="underline" onClick={() => void openDetail(issue.id)}>
                        详情
                      </button>
                      <button type="button" className="underline" disabled={saving || issue.status === "closed"} onClick={() => void submitDelete(issue)}>
                        删除
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected ? (
        <DetailPanel title={`安全隐患详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="标题">{selected.title}</DetailRow>
          <DetailRow label="类型">{ISSUE_TYPE_LABELS[selected.type] ?? selected.type}</DetailRow>
          <DetailRow label="严重程度">
            <StatusPill toneMap={ISSUE_SEVERITY_TONES} labelMap={ISSUE_SEVERITY_LABELS} status={selected.severity} />
          </DetailRow>
          <DetailRow label="部位">{selected.location}</DetailRow>
          <DetailRow label="责任单位 / 责任人">{`${selected.responsible_unit} / ${selected.responsible_person}`}</DetailRow>
          <DetailRow label="整改期限">{selected.rectification_deadline}</DetailRow>
          <DetailRow label="状态">
            <StatusPill toneMap={ISSUE_STATUS_TONES} labelMap={ISSUE_STATUS_LABELS} status={selected.status} />
          </DetailRow>
          <DetailRow label="是否升级">{selected.escalated ? `是（${selected.escalate_reason}）` : "否"}</DetailRow>
          <DetailRow label="来源检查">
            {selected.inspection_id ? (
              (() => {
                const sourceInspection = data.inspections.find(
                  (item) => item.id === selected.inspection_id,
                );
                const sourceLogId = sourceInspection?.site_log_id ?? null;
                const sourceLog = sourceLogId
                  ? data.siteLogs.find((log) => log.id === sourceLogId)
                  : null;
                return (
                  <span className="space-x-2">
                    <Link
                      aria-label={`查看来源检查 ${sourceInspection?.code ?? selected.inspection_id}`}
                      className="font-mono text-blue-600 underline"
                      href={`/safety?inspectionId=${encodeURIComponent(selected.inspection_id)}`}
                    >
                      {sourceInspection?.code ?? selected.inspection_id}
                    </Link>
                    {sourceLogId ? (
                      <Link
                        aria-label="查看施工日志详情"
                        className="text-blue-600 underline"
                        href={`/site-logs?projectId=${encodeURIComponent(projectId)}&logId=${encodeURIComponent(sourceLogId)}`}
                      >
                        查看施工日志详情
                      </Link>
                    ) : null}
                    {sourceLog ? <span className="text-muted-foreground">{sourceLog.log_no}｜{sourceLog.log_date}｜{sourceLog.title}</span> : null}
                  </span>
                );
              })()
            ) : (
              "未关联检查记录"
            )}
          </DetailRow>
          <DetailRow label="关闭时间">{formatDateTime(selected.closed_at)}</DetailRow>
          <label className="block text-sm">
            隐患描述
            <textarea
              aria-label="隐患详情描述"
              className={`${FIELD} mt-1 w-full`}
              rows={2}
              value={selected.description}
              onChange={(e) => setSelected({ ...selected, description: e.target.value })}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => void saveIssue()}>
              保存描述
            </Button>
          </div>
          {selected.status !== "closed" ? (
            <div className="space-y-2 rounded border p-2">
              <h4 className="font-medium">隐患升级</h4>
              <input
                aria-label="升级原因"
                className={`${FIELD} w-full`}
                placeholder="升级原因（必填）"
                value={escalateReason}
                onChange={(e) => setEscalateReason(e.target.value)}
              />
              <Button type="button" size="sm" disabled={saving} onClick={() => void submitEscalate()}>
                提交升级
              </Button>
            </div>
          ) : null}
          <h4 className="font-medium">完整时间线（追加式历史）</h4>
          <IssueTimeline events={timeline} />
          <h4 className="font-medium">状态事件</h4>
          <EventTimeline events={selected.status_events} />
        </DetailPanel>
      ) : null}
    </div>
  );
}

/* ------------------------------ 整改通知 ------------------------------ */

export function SafetyRectificationNoticeSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [issueId, setIssueId] = useState("");
  const [responsibleUnit, setResponsibleUnit] = useState("");
  const [responsiblePerson, setResponsiblePerson] = useState("");
  const [deadline, setDeadline] = useState(todayIso());
  const [requirement, setRequirement] = useState("");
  const [formError, setFormError] = useState("");

  const openIssues = data.issues.filter((issue) => issue.status !== "closed");
  const selectedIssue = data.issues.find((issue) => issue.id === issueId);

  async function submitCreate() {
    if (!issueId) {
      setFormError("请选择需要整改的隐患");
      return;
    }
    if (!responsibleUnit.trim() || !responsiblePerson.trim() || !requirement.trim()) {
      setFormError("责任单位、责任人与整改要求不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyRectification(projectId, issueId, {
          responsible_unit: responsibleUnit.trim(),
          responsible_person: responsiblePerson.trim(),
          deadline,
          requirement: requirement.trim(),
        }),
      "整改通知已生成",
    );
    if (ok) {
      setRequirement("");
      onReload();
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">生成整改通知</h3>
        <p className="text-xs text-muted-foreground">
          同一隐患存在活动整改任务时，后端禁止重复生成整改通知。
        </p>
        <div className="grid gap-2 md:grid-cols-2">
          <label className="block text-sm md:col-span-2">
            选择隐患
            <select
              aria-label="整改隐患"
              className={`${FIELD} mt-1 w-full`}
              value={issueId}
              onChange={(e) => {
                setIssueId(e.target.value);
                const issue = data.issues.find((item) => item.id === e.target.value);
                if (issue) {
                  setResponsibleUnit(issue.responsible_unit);
                  setResponsiblePerson(issue.responsible_person);
                  setDeadline(issue.rectification_deadline);
                }
              }}
            >
              <option value="">请选择未关闭隐患</option>
              {openIssues.map((issue) => (
                <option key={issue.id} value={issue.id}>
                  {issue.code} {issue.title}
                </option>
              ))}
            </select>
          </label>
          {selectedIssue ? (
            <p className="text-xs text-muted-foreground md:col-span-2">
              当前状态：{ISSUE_STATUS_LABELS[selectedIssue.status] ?? selectedIssue.status}
              ；活动整改任务：
              {data.rectifications.some(
                (item) =>
                  item.issue_id === selectedIssue.id &&
                  !["passed", "failed"].includes(item.status),
              )
                ? "存在（重复生成将被后端拒绝）"
                : "无"}
            </p>
          ) : null}
          <label className="block text-sm">
            责任单位
            <input aria-label="整改责任单位" className={`${FIELD} mt-1 w-full`} value={responsibleUnit} onChange={(e) => setResponsibleUnit(e.target.value)} />
          </label>
          <label className="block text-sm">
            责任人
            <input aria-label="整改责任人" className={`${FIELD} mt-1 w-full`} value={responsiblePerson} onChange={(e) => setResponsiblePerson(e.target.value)} />
          </label>
          <label className="block text-sm">
            整改期限
            <input aria-label="整改通知期限" type="date" className={`${FIELD} mt-1 w-full`} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </label>
          <label className="block text-sm">
            整改要求
            <input aria-label="整改要求" className={`${FIELD} mt-1 w-full`} value={requirement} onChange={(e) => setRequirement(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "生成整改通知"}
        </Button>
      </div>

      {loading && data.rectifications.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载整改任务…</p>
      ) : data.rectifications.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无整改通知。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="整改通知列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">整改单号</th>
                <th className="p-2">关联隐患</th>
                <th className="p-2">责任单位 / 责任人</th>
                <th className="p-2">整改期限</th>
                <th className="p-2">要求</th>
                <th className="p-2">状态</th>
                <th className="p-2">退回次数</th>
              </tr>
            </thead>
            <tbody>
              {data.rectifications.map((item) => (
                <tr key={item.id} className="border-t">
                  <td className="p-2">{item.code}</td>
                  <td className="p-2">{item.issue_code}</td>
                  <td className="p-2">{`${item.responsible_unit} / ${item.responsible_person}`}</td>
                  <td className="p-2">{item.deadline}</td>
                  <td className="p-2">{item.requirement}</td>
                  <td className="p-2">
                    <StatusPill toneMap={RECTIFICATION_STATUS_TONES} labelMap={RECTIFICATION_STATUS_LABELS} status={item.status} />
                  </td>
                  <td className="p-2">{item.returned_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/* ------------------------------ 整改处理 ------------------------------ */

export function SafetyRectificationHandlingSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [selectedId, setSelectedId] = useState("");
  const [operator, setOperator] = useState("");
  const [completion, setCompletion] = useState("");
  const [result, setResult] = useState("");
  const [formError, setFormError] = useState("");
  const [message, setMessage] = useState("");

  const active = data.rectifications.filter((item) =>
    ["pending", "processing", "returned", "overdue"].includes(item.status),
  );
  const selected = data.rectifications.find((item) => item.id === selectedId);

  async function submitCompletion() {
    if (!selected) {
      setFormError("请选择整改任务");
      return;
    }
    if (!operator.trim() || !completion.trim() || !result.trim()) {
      setFormError("处理人、整改完成情况与整改结果不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        submitSafetyRectification(projectId, selected.id, {
          operator: operator.trim(),
          completion_description: completion.trim(),
          completion_result: result.trim(),
        }),
      "整改完成申请已提交",
    );
    if (ok) {
      setCompletion("");
      setResult("");
      onReload();
    }
  }

  async function submitReturn(itemId: string, reason: string) {
    if (!reason.trim()) {
      setMessage("退回原因不能为空");
      return;
    }
    const ok = await run(
      () => returnSafetyRectification(projectId, itemId, { operator: operator || "检查人", reason: reason.trim() }),
      "整改已退回",
    );
    if (ok) onReload();
  }

  async function markOverdue() {
    const ok = await run(() => markSafetyRectificationsOverdue(projectId), "逾期整改已标记");
    if (ok) onReload();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => void markOverdue()}>
          标记逾期整改
        </Button>
        <span className="text-xs text-muted-foreground">
          逾期判定与状态变更全部由后端按当前时间计算并追加事件，前端不自行改写状态。
        </span>
      </div>
      {message ? <p className="text-sm text-amber-700">{message}</p> : null}
      {active.length === 0 ? (
        <p className="text-sm text-muted-foreground">当前没有待处理的整改任务。</p>
      ) : (
        <ul aria-label="待处理整改任务" className="space-y-2">
          {active.map((item) => (
            <li key={item.id} className="space-y-2 rounded-lg border p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">
                  {item.code} · 隐患 {item.issue_code}
                </span>
                <StatusPill toneMap={RECTIFICATION_STATUS_TONES} labelMap={RECTIFICATION_STATUS_LABELS} status={item.status} />
              </div>
              <div className="text-muted-foreground">
                责任单位：{item.responsible_unit}；责任人：{item.responsible_person}；期限：{item.deadline}
              </div>
              <div>整改要求：{item.requirement}</div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="underline"
                  onClick={() => {
                    setSelectedId(item.id);
                    setOperator(item.responsible_person);
                  }}
                >
                  处理此任务
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">提交整改完成申请</h3>
        <p className="text-xs text-muted-foreground">
          提交后进入待复查；复查不通过时后端会退回整改，历史记录只追加不覆盖。
        </p>
        <label className="block text-sm">
          当前整改任务
          <select aria-label="整改任务" className={`${FIELD} mt-1 w-full`} value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
            <option value="">请选择</option>
            {active.map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} · {item.issue_code}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          处理人
          <input aria-label="整改处理人" className={`${FIELD} mt-1 w-full`} value={operator} onChange={(e) => setOperator(e.target.value)} />
        </label>
        <label className="block text-sm">
          整改完成情况
          <textarea aria-label="整改完成情况" className={`${FIELD} mt-1 w-full`} rows={2} value={completion} onChange={(e) => setCompletion(e.target.value)} />
        </label>
        <label className="block text-sm">
          整改结果
          <input aria-label="整改结果" className={`${FIELD} mt-1 w-full`} value={result} onChange={(e) => setResult(e.target.value)} />
        </label>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCompletion()}>
          {saving ? "提交中…" : "提交完成申请"}
        </Button>
      </div>

      <div className="space-y-2">
        <h3 className="font-medium">已提交待复查的整改</h3>
        {data.rectifications.filter((item) => item.status === "submitted").length === 0 ? (
          <p className="text-sm text-muted-foreground">暂无待复查整改。</p>
        ) : (
          data.rectifications
            .filter((item) => item.status === "submitted")
            .map((item) => (
              <RectificationReturnForm key={item.id} code={item.code} saving={saving} onReturn={(reason) => submitReturn(item.id, reason)} />
            ))
        )}
      </div>

      <div className="space-y-2">
        <h3 className="font-medium">全部整改任务</h3>
        {loading && data.rectifications.length === 0 ? (
          <p className="text-sm text-muted-foreground">正在加载整改任务…</p>
        ) : data.rectifications.length === 0 ? (
          <p className="text-sm text-muted-foreground">暂无整改任务。</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border">
            <table aria-label="整改任务处理记录" className="w-full text-sm">
              <thead className="bg-muted text-left">
                <tr>
                  <th className="p-2">整改单号</th>
                  <th className="p-2">状态</th>
                  <th className="p-2">完成时间</th>
                  <th className="p-2">完成情况</th>
                  <th className="p-2">退回次数</th>
                  <th className="p-2">事件</th>
                </tr>
              </thead>
              <tbody>
                {data.rectifications.map((item) => (
                  <tr key={item.id} className="border-t align-top">
                    <td className="p-2">{item.code}</td>
                    <td className="p-2">
                      <StatusPill toneMap={RECTIFICATION_STATUS_TONES} labelMap={RECTIFICATION_STATUS_LABELS} status={item.status} />
                    </td>
                    <td className="p-2">{formatDateTime(item.completed_at)}</td>
                    <td className="p-2">{item.completion_description || "-"}</td>
                    <td className="p-2">{item.returned_count}</td>
                    <td className="p-2">
                      <ul className="space-y-1">
                        {item.events.map((event, index) => (
                          <li key={`${event.created_at}-${index}`} className="text-xs">
                            {event.action} · {event.operator}
                            {event.note ? `（${event.note}）` : ""}
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function RectificationReturnForm({
  code,
  saving,
  onReturn,
}: {
  code: string;
  saving: boolean;
  onReturn: (reason: string) => Promise<void>;
}) {
  const [reason, setReason] = useState("");
  return (
    <div className="space-y-2 rounded-lg border p-3 text-sm">
      <div className="font-medium">{code}</div>
      <input
        aria-label={`退回原因 ${code}`}
        className={`${FIELD} w-full`}
        placeholder="退回原因"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => void onReturn(reason)}>
        退回整改
      </Button>
    </div>
  );
}

/* ------------------------------ 复查验收 ------------------------------ */

export function SafetyReviewsSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [issueId, setIssueId] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [reviewedAt, setReviewedAt] = useState(todayIso());
  const [result, setResult] = useState("passed");
  const [opinion, setOpinion] = useState("");
  const [formError, setFormError] = useState("");

  const reviewable = data.issues.filter((issue) => issue.status === "pending_review");

  async function submitReview() {
    if (!issueId) {
      setFormError("请选择待复查隐患");
      return;
    }
    if (!reviewer.trim() || !opinion.trim()) {
      setFormError("复查人与复查意见不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyReview(projectId, issueId, {
          reviewer: reviewer.trim(),
          reviewed_at: reviewedAt,
          result,
          opinion: opinion.trim(),
        }),
      result === "passed" ? "复查通过，隐患已关闭" : "复查不通过，已退回整改",
    );
    if (ok) {
      setOpinion("");
      onReload();
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">复查验收</h3>
        <p className="text-xs text-muted-foreground">
          只有已提交整改、处于待复查状态的隐患可以复查；通过后关闭隐患，不通过退回整改。
          不允许绕过整改直接关闭隐患。
        </p>
        <div className="grid gap-2 md:grid-cols-2">
          <label className="block text-sm md:col-span-2">
            待复查隐患
            <select aria-label="待复查隐患" className={`${FIELD} mt-1 w-full`} value={issueId} onChange={(e) => setIssueId(e.target.value)}>
              <option value="">请选择</option>
              {reviewable.map((issue) => (
                <option key={issue.id} value={issue.id}>
                  {issue.code} {issue.title}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            复查人
            <input aria-label="复查人" className={`${FIELD} mt-1 w-full`} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </label>
          <label className="block text-sm">
            复查日期
            <input aria-label="复查日期" type="date" className={`${FIELD} mt-1 w-full`} value={reviewedAt} onChange={(e) => setReviewedAt(e.target.value)} />
          </label>
          <label className="block text-sm">
            复查结论
            <select aria-label="复查结论" className={`${FIELD} mt-1 w-full`} value={result} onChange={(e) => setResult(e.target.value)}>
              {Object.entries(REVIEW_RESULT_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm md:col-span-2">
            复查意见
            <textarea aria-label="复查意见" className={`${FIELD} mt-1 w-full`} rows={2} value={opinion} onChange={(e) => setOpinion(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitReview()}>
          {saving ? "提交中…" : "提交复查"}
        </Button>
      </div>

      {loading && data.reviews.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载复查记录…</p>
      ) : data.reviews.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无复查记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="复查记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">复查单号</th>
                <th className="p-2">关联隐患</th>
                <th className="p-2">关联整改</th>
                <th className="p-2">复查人</th>
                <th className="p-2">复查日期</th>
                <th className="p-2">结论</th>
                <th className="p-2">意见</th>
              </tr>
            </thead>
            <tbody>
              {data.reviews.map((review) => (
                <tr key={review.id} className="border-t">
                  <td className="p-2">{review.code}</td>
                  <td className="p-2">{review.issue_code}</td>
                  <td className="p-2">{review.rectification_id}</td>
                  <td className="p-2">{review.reviewer}</td>
                  <td className="p-2">{review.reviewed_at}</td>
                  <td className="p-2">
                    <StatusPill toneMap={REVIEW_RESULT_TONES} labelMap={REVIEW_RESULT_LABELS} status={review.result} />
                  </td>
                  <td className="p-2">{review.opinion}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
