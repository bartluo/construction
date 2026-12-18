/** 质量检查与质量问题分区。 */

"use client";

import { useState } from "react";

import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Button } from "@/components/ui/button";
import {
  createQualityCheck,
  createQualityIssue,
  deleteQualityIssue,
  escalateQualityIssue,
  getQualityIssueTimeline,
  linkQualityIssueSiteLogs,
  unlinkQualityIssueSiteLog,
  updateQualityIssue,
  type QualityCheckRecord,
  type QualityIssue,
  type QualitySiteLogBrief,
  type QualityTimelineEvent,
} from "@/lib/api-client";
import { listSiteLogs, type SiteLog } from "@/lib/site-log-api";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  IssueTimeline,
  StatusPill,
  type SectionProps,
} from "./types";
import { LOT_STATUS_LABELS } from "./standards-lots-sections";

const CHECK_TYPES = [
  { value: "daily", label: "日常检查" },
  { value: "special", label: "专项检查" },
  { value: "process", label: "工序检查" },
  { value: "material", label: "材料质量检查" },
];

const ITEM_RESULTS = [
  { value: "qualified", label: "合格" },
  { value: "unqualified", label: "不合格" },
  { value: "not_applicable", label: "不适用" },
];

const CHECK_RESULT_LABELS: Record<string, string> = {
  qualified: "合格",
  unqualified: "不合格",
};
const CHECK_RESULT_TONES = { qualified: "success", unqualified: "danger" } as const;

const ISSUE_TYPES = [
  { value: "workmanship", label: "施工工艺" },
  { value: "material", label: "材料质量" },
  { value: "size_deviation", label: "尺寸偏差" },
  { value: "process", label: "工序问题" },
  { value: "document", label: "资料问题" },
  { value: "safety", label: "安全问题" },
  { value: "other", label: "其他" },
];

export const ISSUE_SEVERITY_LABELS: Record<string, string> = {
  minor: "一般",
  major: "较严重",
  critical: "严重",
};
const ISSUE_SEVERITY_TONES = {
  minor: "neutral",
  major: "warning",
  critical: "danger",
} as const;

export const ISSUE_STATUS_LABELS: Record<string, string> = {
  pending_rectification: "待整改",
  rectifying: "整改中",
  pending_review: "待复查",
  closed: "已关闭",
  escalated: "已升级",
};
export const ISSUE_STATUS_TONES = {
  pending_rectification: "warning",
  rectifying: "info",
  pending_review: "info",
  closed: "success",
  escalated: "danger",
} as const;

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

export function QualityChecksSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [lotId, setLotId] = useState("");
  const [type, setType] = useState("daily");
  const [inspector, setInspector] = useState("");
  const [checkedAt, setCheckedAt] = useState(todayIso());
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");
  const [results, setResults] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [detail, setDetail] = useState<QualityCheckRecord | null>(null);

  const lot = data.lots.find((item) => item.id === lotId) ?? null;
  const inspectableLots = data.lots.filter((item) =>
    ["pending_inspection", "inspecting"].includes(item.status),
  );

  const submit = async () => {
    setFormError("");
    if (!lot) {
      setFormError("请选择要检查的检验批。");
      return;
    }
    if (!inspector.trim()) {
      setFormError("请填写检查人员。");
      return;
    }
    const missing = lot.check_items.filter((item) => !results[item.id]);
    if (missing.length > 0) {
      setFormError(`还有 ${missing.length} 个检查项目未记录结果。`);
      return;
    }
    const ok = await run(async () => {
      const created = await createQualityCheck(projectId, {
        lot_id: lot.id,
        type,
        inspector: inspector.trim(),
        checked_at: checkedAt,
        location: location || lot.location,
        description,
        items: lot.check_items.map((item) => ({
          check_item_id: item.id,
          result: results[item.id] ?? "qualified",
        })),
      });
      setDetail(created);
      setResults({});
      setDescription("");
      onReload();
    }, "质量检查已提交，记录不可覆盖");
    if (ok) {
      setResults({});
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">发起质量检查</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检验批（待检查/检查中）</span>
            <select
              aria-label="检查检验批"
              className="w-full rounded border px-2 py-1"
              value={lotId}
              onChange={(event) => {
                setLotId(event.target.value);
                setResults({});
              }}
            >
              <option value="">请选择</option>
              {inspectableLots.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} {item.name}（{LOT_STATUS_LABELS[item.status]}）
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检查类型</span>
            <select
              aria-label="检查类型"
              className="w-full rounded border px-2 py-1"
              value={type}
              onChange={(event) => setType(event.target.value)}
            >
              {CHECK_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检查人员</span>
            <input
              aria-label="检查人员"
              className="w-full rounded border px-2 py-1"
              value={inspector}
              onChange={(event) => setInspector(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检查日期</span>
            <input
              aria-label="检查日期"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={checkedAt}
              onChange={(event) => setCheckedAt(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检查部位</span>
            <input
              aria-label="检查部位"
              className="w-full rounded border px-2 py-1"
              value={location}
              onChange={(event) => setLocation(event.target.value)}
              placeholder={lot?.location ?? "如：三层柱"}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检查说明</span>
            <input
              aria-label="检查说明"
              className="w-full rounded border px-2 py-1"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
        </div>

        {lot ? (
          <div className="space-y-2">
            <h4 className="text-sm font-medium">逐项记录检查结果</h4>
            <ul className="space-y-2">
              {lot.check_items.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="min-w-40 font-medium">{item.name}</span>
                  <span className="text-muted-foreground">{item.standard}</span>
                  <select
                    aria-label={`检查结果 ${item.name}`}
                    className="rounded border px-2 py-1"
                    value={results[item.id] ?? ""}
                    onChange={(event) =>
                      setResults((current) => ({ ...current, [item.id]: event.target.value }))
                    }
                  >
                    <option value="">请选择</option>
                    {ITEM_RESULTS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            选择检验批后在此逐项记录检查结果；提交后记录不可覆盖。
          </p>
        )}

        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "提交检查记录"}
        </Button>
      </div>

      {detail ? (
        <DetailPanel title={`检查记录详情 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="检验批">{detail.lot_code}</DetailRow>
          <DetailRow label="检查类型">
            {CHECK_TYPES.find((item) => item.value === detail.type)?.label ?? detail.type}
          </DetailRow>
          <DetailRow label="检查人员">{detail.inspector}</DetailRow>
          <DetailRow label="检查部位">{detail.location || "-"}</DetailRow>
          <DetailRow label="检查结果">
            <StatusPill
              toneMap={CHECK_RESULT_TONES}
              labelMap={CHECK_RESULT_LABELS}
              status={detail.result}
            />
            （不合格项 {detail.unqualified_count}）
          </DetailRow>
          <ul className="space-y-1 text-sm">
            {detail.items.map((item) => (
              <li key={item.check_item_id} className="rounded border p-2">
                <span className="font-medium">{item.name}</span>：
                {ITEM_RESULTS.find((r) => r.value === item.result)?.label ?? item.result}
              </li>
            ))}
          </ul>
        </DetailPanel>
      ) : null}

      {loading && data.checks.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载检查记录…</p>
      ) : data.checks.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有质量检查记录。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="质量检查记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">检验批</th>
                <th className="p-2">类型</th>
                <th className="p-2">检查人员</th>
                <th className="p-2">检查时间</th>
                <th className="p-2">结果</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.checks.map((check) => (
                <tr key={check.id} className="border-t">
                  <td className="p-2">{check.code}</td>
                  <td className="p-2">{check.lot_code}</td>
                  <td className="p-2">
                    {CHECK_TYPES.find((item) => item.value === check.type)?.label ?? check.type}
                  </td>
                  <td className="p-2">{check.inspector}</td>
                  <td className="p-2">{check.checked_at}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={CHECK_RESULT_TONES}
                      labelMap={CHECK_RESULT_LABELS}
                      status={check.result}
                    />
                  </td>
                  <td className="p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDetail(check)}
                    >
                      详情
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function QualityIssuesSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [title, setTitle] = useState("");
  const [type, setType] = useState("workmanship");
  const [severity, setSeverity] = useState("minor");
  const [discoveredAt, setDiscoveredAt] = useState(todayIso());
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");
  const [lotId, setLotId] = useState("");
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [responsibleUnit, setResponsibleUnit] = useState("");
  const [responsiblePerson, setResponsiblePerson] = useState("");
  const [deadline, setDeadline] = useState("");
  const [formError, setFormError] = useState("");
  const [detail, setDetail] = useState<QualityIssue | null>(null);
  const [timeline, setTimeline] = useState<QualityTimelineEvent[] | null>(null);
  const [timelineError, setTimelineError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<QualityIssue | null>(null);
  const [escalateTarget, setEscalateTarget] = useState<QualityIssue | null>(null);
  const [escalateNote, setEscalateNote] = useState("");
  const [siteLogOptions, setSiteLogOptions] = useState<SiteLog[]>([]);
  const [selectedLogId, setSelectedLogId] = useState("");

  const wbsLabel = (taskId: string) => {
    const task = data.wbsTasks.find((item) => item.id === taskId);
    return task ? `${task.code} ${task.name}（${taskId}）` : `${taskId}（任务信息不可用）`;
  };

  const submit = async () => {
    setFormError("");
    if (!title.trim() || !location.trim() || !responsibleUnit.trim() || !deadline) {
      setFormError("请填写问题标题、发现位置、责任单位与整改期限。");
      return;
    }
    const ok = await run(async () => {
      await createQualityIssue(projectId, {
        title: title.trim(),
        type,
        severity,
        discovered_at: discoveredAt,
        location: location.trim(),
        description,
        lot_id: lotId || null,
        wbs_task_id: wbsTaskId || null,
        responsible_unit: responsibleUnit.trim(),
        responsible_person: responsiblePerson,
        rectification_deadline: deadline,
      });
      setTitle("");
      setLocation("");
      setDescription("");
      setDeadline("");
      onReload();
    }, "质量问题已登记");
    if (ok) {
      setTitle("");
    }
  };

  const openDetail = async (issue: QualityIssue) => {
    setDetail(issue);
    setTimeline(null);
    setTimelineError("");
    await run(async () => {
      try {
        const response = await getQualityIssueTimeline(projectId, issue.id);
        setTimeline(response.data);
      } catch (error) {
        setTimelineError(error instanceof Error ? error.message : "时间线加载失败");
        throw error;
      }
    });
  };

  const updateSeverity = (issue: QualityIssue, next: string) => {
    void run(async () => {
      await updateQualityIssue(projectId, issue.id, { severity: next });
      onReload();
    }, "问题等级已更新");
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">登记质量问题</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">问题标题</span>
            <input
              aria-label="问题标题"
              className="w-full rounded border px-2 py-1"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">问题类型</span>
            <select
              aria-label="问题类型"
              className="w-full rounded border px-2 py-1"
              value={type}
              onChange={(event) => setType(event.target.value)}
            >
              {ISSUE_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">问题等级</span>
            <select
              aria-label="问题等级"
              className="w-full rounded border px-2 py-1"
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
            >
              {Object.entries(ISSUE_SEVERITY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">发现时间</span>
            <input
              aria-label="发现时间"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={discoveredAt}
              onChange={(event) => setDiscoveredAt(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">发现位置</span>
            <input
              aria-label="发现位置"
              className="w-full rounded border px-2 py-1"
              value={location}
              onChange={(event) => setLocation(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">关联检验批</span>
            <select
              aria-label="关联检验批"
              className="w-full rounded border px-2 py-1"
              value={lotId}
              onChange={(event) => setLotId(event.target.value)}
            >
              <option value="">不关联</option>
              {data.lots.map((lot) => (
                <option key={lot.id} value={lot.id}>
                  {lot.code} {lot.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">关联 WBS 任务</span>
            <select
              aria-label="问题关联 WBS 任务"
              className="w-full rounded border px-2 py-1"
              value={wbsTaskId}
              onChange={(event) => setWbsTaskId(event.target.value)}
            >
              <option value="">不关联</option>
              {data.wbsTasks.map((task) => (
                <option key={task.id} value={task.id}>
                  {task.code} {task.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">责任单位</span>
            <input
              aria-label="责任单位"
              className="w-full rounded border px-2 py-1"
              value={responsibleUnit}
              onChange={(event) => setResponsibleUnit(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">责任人</span>
            <input
              aria-label="责任人"
              className="w-full rounded border px-2 py-1"
              value={responsiblePerson}
              onChange={(event) => setResponsiblePerson(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">整改期限</span>
            <input
              aria-label="整改期限"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={deadline}
              onChange={(event) => setDeadline(event.target.value)}
            />
          </label>
        </div>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">问题说明</span>
          <textarea
            aria-label="问题说明"
            className="h-16 w-full rounded border px-2 py-1"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "登记问题"}
        </Button>
      </div>

      {loading && data.issues.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载质量问题…</p>
      ) : data.issues.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有质量问题。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="质量问题列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">标题</th>
                <th className="p-2">等级</th>
                <th className="p-2">责任单位</th>
                <th className="p-2">整改期限</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.issues.map((issue) => (
                <tr key={issue.id} className="border-t">
                  <td className="p-2">{issue.code}</td>
                  <td className="p-2">{issue.title}</td>
                  <td className="p-2">
                    <select
                      aria-label={`调整等级 ${issue.code}`}
                      className="rounded border px-1 py-0.5"
                      value={issue.severity}
                      disabled={issue.status === "closed"}
                      onChange={(event) => updateSeverity(issue, event.target.value)}
                    >
                      {Object.entries(ISSUE_SEVERITY_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="p-2">{issue.responsible_unit}</td>
                  <td className="p-2">{issue.rectification_deadline}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={ISSUE_STATUS_TONES}
                      labelMap={ISSUE_STATUS_LABELS}
                      status={issue.status}
                    />
                  </td>
                  <td className="space-x-2 p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void openDetail(issue)}
                    >
                      详情
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={issue.status === "closed" || saving}
                      onClick={() => {
                        setEscalateTarget(issue);
                        setEscalateNote("");
                      }}
                    >
                      升级
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={issue.status === "closed"}
                      onClick={() => setDeleteTarget(issue)}
                    >
                      删除
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {detail ? (
        <DetailPanel title={`质量问题详情 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="标题">{detail.title}</DetailRow>
          <DetailRow label="类型">
            {ISSUE_TYPES.find((item) => item.value === detail.type)?.label ?? detail.type}
          </DetailRow>
          <DetailRow label="等级">
            <StatusPill
              toneMap={ISSUE_SEVERITY_TONES}
              labelMap={ISSUE_SEVERITY_LABELS}
              status={detail.severity}
            />
          </DetailRow>
          <DetailRow label="状态">
            <StatusPill
              toneMap={ISSUE_STATUS_TONES}
              labelMap={ISSUE_STATUS_LABELS}
              status={detail.status}
            />
          </DetailRow>
          <DetailRow label="发现时间">{detail.discovered_at}</DetailRow>
          <DetailRow label="发现位置">{detail.location}</DetailRow>
          <DetailRow label="说明">{detail.description || "-"}</DetailRow>
          <DetailRow label="责任单位">
            {detail.responsible_unit} / {detail.responsible_person || "-"}
          </DetailRow>
          <DetailRow label="整改期限">{detail.rectification_deadline}</DetailRow>
          <DetailRow label="关联检验批">{detail.lot_id ?? "未关联"}</DetailRow>
          <DetailRow label="关联 WBS 任务">
            {detail.wbs_task_id ? wbsLabel(detail.wbs_task_id) : "未关联"}
          </DetailRow>
          <div>
            <h4 className="mb-1 text-sm font-medium">整改时间线</h4>
            {timelineError ? (
              <p role="alert" className="text-sm text-red-600">
                时间线加载失败：{timelineError}
              </p>
            ) : timeline === null ? (
              <p className="text-sm text-muted-foreground">正在加载时间线…</p>
            ) : (
              <IssueTimeline events={timeline} />
            )}
          </div>
          <div>
            <h4 className="mb-1 text-sm font-medium">关联施工日志</h4>
            {detail.site_logs.length === 0 ? (
              <p className="text-sm text-muted-foreground">尚未关联施工日志。</p>
            ) : (
              <ul className="mb-2 space-y-1" data-testid="linked-site-logs">
                {detail.site_logs.map((log: QualitySiteLogBrief) => (
                  <li
                    key={log.id}
                    className="flex items-center justify-between rounded border px-2 py-1 text-sm"
                  >
                    <span>
                      {log.log_date} {log.log_no} · {log.construction_location} · {log.title}
                    </span>
                    {detail.status !== "closed" ? (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={saving}
                        onClick={() =>
                          void run(async () => {
                            const updated = await unlinkQualityIssueSiteLog(
                              projectId,
                              detail.id,
                              log.id,
                            );
                            setDetail(updated);
                            onReload();
                          }, "已解除施工日志关联")
                        }
                      >
                        解除
                      </Button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
            {detail.status !== "closed" ? (
              <div className="flex items-center gap-2">
                <select
                  aria-label="选择施工日志"
                  className="min-w-0 flex-1 rounded border px-2 py-1 text-sm"
                  value={selectedLogId}
                  onChange={(event) => setSelectedLogId(event.target.value)}
                  onClick={() => {
                    if (siteLogOptions.length === 0) {
                      void run(async () => {
                        const result = await listSiteLogs(projectId, { limit: 200 });
                        setSiteLogOptions(result.data.items ?? []);
                      }, "施工日志已加载");
                    }
                  }}
                >
                  <option value="">选择当前项目施工日志…</option>
                  {siteLogOptions.map((log) => (
                    <option key={log.id} value={log.id}>
                      {log.log_date} {log.log_no} · {log.construction_location} · {log.title}
                    </option>
                  ))}
                </select>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={saving || !selectedLogId}
                  onClick={() =>
                    void run(async () => {
                      const updated = await linkQualityIssueSiteLogs(projectId, detail.id, [
                        selectedLogId,
                      ]);
                      setSelectedLogId("");
                      setDetail(updated);
                      onReload();
                    }, "已关联施工日志")
                  }
                >
                  关联
                </Button>
              </div>
            ) : null}
          </div>
          <div>
            <h4 className="mb-1 text-sm font-medium">状态事件</h4>
            <EventTimeline
              events={detail.status_events.map((event, index) => ({
                key: `${event.created_at}-${index}`,
                action: event.action,
                from: event.from_status,
                to: event.to_status,
                operator: event.operator,
                note: event.note,
                at: event.created_at,
              }))}
            />
          </div>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="删除质量问题"
        description={`确认删除 ${deleteTarget?.code ?? ""}？已关闭的问题不允许删除。`}
        confirmText="确认删除"
        tone="danger"
        isConfirming={saving}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          const target = deleteTarget;
          if (!target) return;
          void run(async () => {
            await deleteQualityIssue(projectId, target.id);
            setDeleteTarget(null);
            onReload();
          }, "质量问题已删除");
        }}
      />

      <ConfirmDialog
        open={escalateTarget !== null}
        title="升级质量问题"
        description={`将 ${escalateTarget?.code ?? ""} 标记为已升级，并通知上级责任人。`}
        confirmText="确认升级"
        tone="danger"
        isConfirming={saving}
        onCancel={() => setEscalateTarget(null)}
        onConfirm={() => {
          const target = escalateTarget;
          if (!target) return;
          void run(async () => {
            await escalateQualityIssue(projectId, target.id, escalateNote);
            setEscalateTarget(null);
            onReload();
          }, "质量问题已升级");
        }}
      >
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">升级说明</span>
          <textarea
            aria-label="升级说明"
            className="h-16 w-full rounded border px-2 py-1"
            value={escalateNote}
            onChange={(event) => setEscalateNote(event.target.value)}
          />
        </label>
      </ConfirmDialog>
    </div>
  );
}
