/** 整改通知、整改处理与复查验收分区。 */

"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  createQualityRectification,
  createQualityReview,
  linkQualityRectificationSiteLogs,
  markQualityRectificationsOverdue,
  returnQualityRectification,
  submitQualityRectification,
  unlinkQualityRectificationSiteLog,
  type QualityIssue,
  type QualityRectification,
  type QualityReview,
  type QualitySiteLogBrief,
} from "@/lib/api-client";
import { listSiteLogs, type SiteLog } from "@/lib/site-log-api";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  StatusPill,
  type SectionProps,
} from "./types";
import { ISSUE_STATUS_LABELS, ISSUE_STATUS_TONES } from "./checks-issues-sections";

export const RECTIFICATION_STATUS_LABELS: Record<string, string> = {
  pending: "待整改",
  processing: "整改中",
  submitted: "待复查",
  returned: "已退回",
  overdue: "逾期",
  passed: "复查通过",
  failed: "复查不通过",
  cancelled: "已取消",
};
const RECTIFICATION_STATUS_TONES = {
  pending: "warning",
  processing: "info",
  submitted: "info",
  returned: "warning",
  overdue: "danger",
  passed: "success",
  failed: "danger",
  cancelled: "neutral",
} as const;

const REVIEW_RESULT_LABELS: Record<string, string> = { passed: "通过", failed: "不通过" };
const REVIEW_RESULT_TONES = { passed: "success", failed: "danger" } as const;

/** 可生成整改通知的问题状态（与后端「一个问题只有一个有效整改任务」规则一致）。 */
const NOTIFIABLE_STATUSES = ["pending_rectification", "rectifying", "escalated"];

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function inDays(days: number) {
  const value = new Date();
  value.setDate(value.getDate() + days);
  return value.toISOString().slice(0, 10);
}

export function QualityRectificationNoticeSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const candidates = data.issues.filter(
    (issue) => NOTIFIABLE_STATUSES.includes(issue.status) && !issue.active_rectification_id,
  );
  const [issueId, setIssueId] = useState("");
  const [responsibleUnit, setResponsibleUnit] = useState("");
  const [responsiblePerson, setResponsiblePerson] = useState("");
  const [deadline, setDeadline] = useState(inDays(7));
  const [requirement, setRequirement] = useState("");
  const [measures, setMeasures] = useState("");
  const [formError, setFormError] = useState("");

  const issue: QualityIssue | undefined = candidates.find((item) => item.id === issueId);

  const submit = async () => {
    setFormError("");
    if (!issue) {
      setFormError("请选择需要整改的质量问题。");
      return;
    }
    if (!responsibleUnit.trim() || !deadline || !requirement.trim()) {
      setFormError("请填写整改责任单位、整改期限与整改要求。");
      return;
    }
    const ok = await run(async () => {
      await createQualityRectification(projectId, issue.id, {
        responsible_unit: responsibleUnit.trim(),
        responsible_person: responsiblePerson,
        deadline,
        requirement: requirement.trim(),
        measures,
      });
      setRequirement("");
      setMeasures("");
      onReload();
    }, "整改通知已生成");
    if (ok) {
      setRequirement("");
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">根据质量问题生成整改通知</h3>
        <p className="text-xs text-muted-foreground">
          同一质量问题只能存在一个有效整改任务；已关闭或已有进行中整改的问题不会出现在列表中。
        </p>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">质量问题</span>
            <select
              aria-label="整改质量问题"
              className="w-full rounded border px-2 py-1"
              value={issueId}
              onChange={(event) => {
                const next = event.target.value;
                setIssueId(next);
                const target = candidates.find((item) => item.id === next);
                if (target) {
                  setResponsibleUnit(target.responsible_unit);
                  setResponsiblePerson(target.responsible_person);
                  setDeadline(target.rectification_deadline);
                }
              }}
            >
              <option value="">请选择</option>
              {candidates.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} {item.title}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">整改责任单位</span>
            <input
              aria-label="整改责任单位"
              className="w-full rounded border px-2 py-1"
              value={responsibleUnit}
              onChange={(event) => setResponsibleUnit(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">整改责任人</span>
            <input
              aria-label="整改责任人"
              className="w-full rounded border px-2 py-1"
              value={responsiblePerson}
              onChange={(event) => setResponsiblePerson(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">整改期限</span>
            <input
              aria-label="整改通知期限"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={deadline}
              onChange={(event) => setDeadline(event.target.value)}
            />
          </label>
        </div>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">整改要求</span>
          <textarea
            aria-label="整改要求"
            className="h-16 w-full rounded border px-2 py-1"
            value={requirement}
            onChange={(event) => setRequirement(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">建议整改措施</span>
          <textarea
            aria-label="整改措施"
            className="h-16 w-full rounded border px-2 py-1"
            value={measures}
            onChange={(event) => setMeasures(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "生成整改通知"}
        </Button>
      </div>

      {loading && data.rectifications.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载整改通知…</p>
      ) : data.rectifications.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有整改任务。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="整改任务列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">整改单号</th>
                <th className="p-2">质量问题</th>
                <th className="p-2">责任单位</th>
                <th className="p-2">期限</th>
                <th className="p-2">退回次数</th>
                <th className="p-2">状态</th>
              </tr>
            </thead>
            <tbody>
              {data.rectifications.map((item) => (
                <tr key={item.id} className="border-t">
                  <td className="p-2">{item.code}</td>
                  <td className="p-2">{item.issue_code}</td>
                  <td className="p-2">
                    {item.responsible_unit} / {item.responsible_person || "-"}
                  </td>
                  <td className="p-2">{item.deadline}</td>
                  <td className="p-2">{item.returned_count}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={RECTIFICATION_STATUS_TONES}
                      labelMap={RECTIFICATION_STATUS_LABELS}
                      status={item.status}
                    />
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

export function QualityRectificationHandlingSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [detail, setDetail] = useState<QualityRectification | null>(null);
  const [submitTarget, setSubmitTarget] = useState<QualityRectification | null>(null);
  const [completedAt, setCompletedAt] = useState(todayIso());
  const [description, setDescription] = useState("");
  const [result, setResult] = useState("");
  const [formError, setFormError] = useState("");
  const [siteLogOptions, setSiteLogOptions] = useState<SiteLog[]>([]);
  const [selectedLogId, setSelectedLogId] = useState("");

  const openSubmit = (item: QualityRectification) => {
    setSubmitTarget(item);
    setCompletedAt(todayIso());
    setDescription("");
    setResult("");
    setFormError("");
  };

  const confirmSubmit = async () => {
    setFormError("");
    if (!submitTarget) return;
    if (!description.trim() || !result.trim()) {
      setFormError("请填写整改说明与整改结果。");
      return;
    }
    await run(async () => {
      const updated = await submitQualityRectification(projectId, submitTarget.id, {
        completed_at: completedAt,
        description: description.trim(),
        result: result.trim(),
        operator: submitTarget.responsible_person || "整改责任人",
      });
      setSubmitTarget(null);
      setDetail(updated);
      onReload();
    }, "整改完成申请已提交，等待复查");
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={saving}
          onClick={() =>
            void run(async () => {
              await markQualityRectificationsOverdue(projectId);
              onReload();
            }, "已按当前时间标记逾期整改")
          }
        >
          标记逾期整改
        </Button>
        <span className="text-xs text-muted-foreground">
          逾期未提交的整改会自动标记为「逾期」，并同步把对应问题置为已升级。
        </span>
      </div>

      {loading && data.rectifications.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载整改任务…</p>
      ) : data.rectifications.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有整改任务。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="整改处理列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">整改单号</th>
                <th className="p-2">整改要求</th>
                <th className="p-2">期限</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.rectifications.map((item) => (
                <tr key={item.id} className="border-t">
                  <td className="p-2">{item.code}</td>
                  <td className="p-2">{item.requirement}</td>
                  <td className="p-2">{item.deadline}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={RECTIFICATION_STATUS_TONES}
                      labelMap={RECTIFICATION_STATUS_LABELS}
                      status={item.status}
                    />
                  </td>
                  <td className="space-x-2 p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDetail(item)}
                    >
                      详情
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={
                        saving ||
                        !["pending", "processing", "returned", "overdue"].includes(item.status)
                      }
                      onClick={() => openSubmit(item)}
                    >
                      提交整改完成
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {detail ? (
        <DetailPanel title={`整改详情 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="关联问题">{detail.issue_code}</DetailRow>
          <DetailRow label="状态">
            <StatusPill
              toneMap={RECTIFICATION_STATUS_TONES}
              labelMap={RECTIFICATION_STATUS_LABELS}
              status={detail.status}
            />
          </DetailRow>
          <DetailRow label="责任单位">
            {detail.responsible_unit} / {detail.responsible_person || "-"}
          </DetailRow>
          <DetailRow label="整改期限">{detail.deadline}</DetailRow>
          <DetailRow label="整改要求">{detail.requirement}</DetailRow>
          <DetailRow label="建议措施">{detail.measures || "-"}</DetailRow>
          <DetailRow label="整改说明">{detail.completion_description || "-"}</DetailRow>
          <DetailRow label="整改结果">{detail.completion_result || "-"}</DetailRow>
          <DetailRow label="完成时间">{detail.completed_at ?? "-"}</DetailRow>
          <DetailRow label="退回原因">{detail.return_reason || "-"}</DetailRow>
          <div>
            <h4 className="mb-1 text-sm font-medium">整改过程施工日志</h4>
            {detail.site_logs.length === 0 ? (
              <p className="text-sm text-muted-foreground">尚未关联整改过程施工日志。</p>
            ) : (
              <ul className="mb-2 space-y-1" data-testid="rectification-site-logs">
                {detail.site_logs.map((log: QualitySiteLogBrief) => (
                  <li
                    key={log.id}
                    className="flex items-center justify-between rounded border px-2 py-1 text-sm"
                  >
                    <span>
                      {log.log_date} {log.log_no} · {log.construction_location} · {log.title}
                    </span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={saving}
                      onClick={() =>
                        void run(async () => {
                          const updated = await unlinkQualityRectificationSiteLog(
                            projectId,
                            detail.id,
                            log.id,
                          );
                          setDetail(updated);
                          onReload();
                        }, "已解除整改施工日志关联")
                      }
                    >
                      解除
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex items-center gap-2">
              <select
                aria-label="选择整改过程施工日志"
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
                    const updated = await linkQualityRectificationSiteLogs(
                      projectId,
                      detail.id,
                      [selectedLogId],
                    );
                    setSelectedLogId("");
                    setDetail(updated);
                    onReload();
                  }, "已关联整改过程施工日志")
                }
              >
                关联
              </Button>
            </div>
          </div>
          <div>
            <h4 className="mb-1 text-sm font-medium">整改历史</h4>
            <EventTimeline
              events={detail.events.map((event, index) => ({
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
        open={submitTarget !== null}
        title={`提交整改完成 ${submitTarget?.code ?? ""}`}
        description="提交后整改记录进入待复查，历史记录不可覆盖。"
        confirmText="确认提交"
        isConfirming={saving}
        onCancel={() => setSubmitTarget(null)}
        onConfirm={() => void confirmSubmit()}
      >
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">完成时间</span>
          <input
            aria-label="整改完成时间"
            type="date"
            className="w-full rounded border px-2 py-1"
            value={completedAt}
            onChange={(event) => setCompletedAt(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">整改说明</span>
          <textarea
            aria-label="整改完成说明"
            className="h-16 w-full rounded border px-2 py-1"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">整改结果</span>
          <textarea
            aria-label="整改完成结果"
            className="h-16 w-full rounded border px-2 py-1"
            value={result}
            onChange={(event) => setResult(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
      </ConfirmDialog>
    </div>
  );
}

export function QualityReviewsSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const reviewable = data.issues.filter((issue) => issue.status === "pending_review");
  const [issueId, setIssueId] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [reviewedAt, setReviewedAt] = useState(todayIso());
  const [result, setResult] = useState("passed");
  const [opinion, setOpinion] = useState("");
  const [formError, setFormError] = useState("");
  const [returnTarget, setReturnTarget] = useState<QualityRectification | null>(null);
  const [returnReason, setReturnReason] = useState("");
  const [historyIssue, setHistoryIssue] = useState<string>("");

  const issue = reviewable.find((item) => item.id === issueId);

  const submit = async () => {
    setFormError("");
    if (!issue) {
      setFormError("请选择待复查的质量问题。");
      return;
    }
    if (!reviewer.trim() || !opinion.trim()) {
      setFormError("请填写复查人员与复查意见。");
      return;
    }
    await run(async () => {
      await createQualityReview(projectId, issue.id, {
        reviewer: reviewer.trim(),
        reviewed_at: reviewedAt,
        result,
        opinion: opinion.trim(),
      });
      setOpinion("");
      setIssueId("");
      onReload();
    }, result === "passed" ? "复查通过，质量问题已关闭" : "复查不通过，已退回整改");
  };

  const issueReviews: QualityReview[] = historyIssue
    ? data.reviews.filter((item) => item.issue_id === historyIssue)
    : [];

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">整改复查</h3>
        <p className="text-xs text-muted-foreground">
          仅「待复查」问题可执行复查：通过后自动关闭问题，不通过则退回整改重新处理。每次复查追加历史记录，不覆盖上一次结果。
        </p>
        <div className="grid gap-3 md:grid-cols-4">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">待复查问题</span>
            <select
              aria-label="待复查问题"
              className="w-full rounded border px-2 py-1"
              value={issueId}
              onChange={(event) => setIssueId(event.target.value)}
            >
              <option value="">请选择</option>
              {reviewable.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} {item.title}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">复查人员</span>
            <input
              aria-label="复查人员"
              className="w-full rounded border px-2 py-1"
              value={reviewer}
              onChange={(event) => setReviewer(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">复查日期</span>
            <input
              aria-label="复查日期"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={reviewedAt}
              onChange={(event) => setReviewedAt(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">复查结果</span>
            <select
              aria-label="复查结果"
              className="w-full rounded border px-2 py-1"
              value={result}
              onChange={(event) => setResult(event.target.value)}
            >
              <option value="passed">通过</option>
              <option value="failed">不通过</option>
            </select>
          </label>
        </div>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">复查意见（必填）</span>
          <textarea
            aria-label="复查意见"
            className="h-16 w-full rounded border px-2 py-1"
            value={opinion}
            onChange={(event) => setOpinion(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "提交复查结果"}
        </Button>
      </div>

      <div className="space-y-2">
        <h3 className="font-medium">待复查问题</h3>
        {reviewable.length === 0 ? (
          <p data-testid="empty-state" className="text-sm text-muted-foreground">
            当前没有待复查的质量问题。
          </p>
        ) : (
          <ul className="space-y-2 text-sm">
            {reviewable.map((item) => {
              const rectification = data.rectifications.find((r) => r.id === item.active_rectification_id);
              return (
                <li key={item.id} className="space-y-2 rounded border p-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">
                      {item.code} {item.title}
                    </span>
                    <StatusPill
                      toneMap={ISSUE_STATUS_TONES}
                      labelMap={ISSUE_STATUS_LABELS}
                      status={item.status}
                    />
                  </div>
                  {rectification ? (
                    <div className="text-muted-foreground">
                      整改说明：{rectification.completion_description || "-"}；整改结果：
                      {rectification.completion_result || "-"}
                    </div>
                  ) : null}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={saving || !rectification}
                    onClick={() => {
                      setReturnTarget(rectification ?? null);
                      setReturnReason("");
                    }}
                  >
                    退回整改
                  </Button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="space-y-2">
        <div className="flex flex-wrap items-end gap-3">
          <h3 className="font-medium">复查历史</h3>
          <label className="text-sm">
            <span className="mr-2 text-muted-foreground">按问题筛选</span>
            <select
              aria-label="复查历史问题筛选"
              className="rounded border px-2 py-1"
              value={historyIssue}
              onChange={(event) => setHistoryIssue(event.target.value)}
            >
              <option value="">全部问题</option>
              {data.issues.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} {item.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        {historyIssue ? (
          issueReviews.length === 0 ? (
            <p className="text-sm text-muted-foreground">该问题暂无复查记录。</p>
          ) : (
            <ol aria-label="复查记录" className="space-y-2 text-sm">
              {issueReviews.map((review) => (
                <li key={review.id} className="rounded border p-2">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{review.code}</span>
                    <StatusPill
                      toneMap={REVIEW_RESULT_TONES}
                      labelMap={REVIEW_RESULT_LABELS}
                      status={review.result}
                    />
                  </div>
                  <div className="text-muted-foreground">
                    复查人：{review.reviewer}；复查日期：{review.reviewed_at}
                  </div>
                  <div>意见：{review.opinion}</div>
                </li>
              ))}
            </ol>
          )
        ) : (
          <p className="text-sm text-muted-foreground">选择质量问题后查看其全部复查记录。</p>
        )}
      </div>

      {loading && data.reviews.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载复查记录…</p>
      ) : data.reviews.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有复查记录。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="复查记录列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">复查单号</th>
                <th className="p-2">质量问题</th>
                <th className="p-2">复查人员</th>
                <th className="p-2">复查日期</th>
                <th className="p-2">结果</th>
                <th className="p-2">意见</th>
              </tr>
            </thead>
            <tbody>
              {data.reviews.map((review) => (
                <tr key={review.id} className="border-t">
                  <td className="p-2">{review.code}</td>
                  <td className="p-2">{review.issue_code}</td>
                  <td className="p-2">{review.reviewer}</td>
                  <td className="p-2">{review.reviewed_at}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={REVIEW_RESULT_TONES}
                      labelMap={REVIEW_RESULT_LABELS}
                      status={review.result}
                    />
                  </td>
                  <td className="p-2">{review.opinion}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={returnTarget !== null}
        title={`退回整改 ${returnTarget?.code ?? ""}`}
        description="退回后整改记录保留历史，责任人需重新提交整改完成申请。"
        confirmText="确认退回"
        tone="danger"
        isConfirming={saving}
        onCancel={() => setReturnTarget(null)}
        onConfirm={() => {
          const target = returnTarget;
          if (!target) return;
          if (!returnReason.trim()) {
            setFormError("请填写退回原因。");
            return;
          }
          void run(async () => {
            await returnQualityRectification(projectId, target.id, {
              reason: returnReason.trim(),
              operator: reviewer || "复查人员",
            });
            setReturnTarget(null);
            onReload();
          }, "整改已退回，等待重新整改");
        }}
      >
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">退回原因</span>
          <textarea
            aria-label="退回原因"
            className="h-16 w-full rounded border px-2 py-1"
            value={returnReason}
            onChange={(event) => setReturnReason(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
      </ConfirmDialog>
    </div>
  );
}
