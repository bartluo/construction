/** 质量标准与检验批分区。 */

"use client";

import { useState } from "react";

import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Button } from "@/components/ui/button";
import {
  changeQualityLotStatus,
  createQualityLot,
  createQualityStandard,
  disableQualityStandard,
  publishQualityStandardVersion,
  updateQualityStandard,
  type QualityLot,
  type QualityLotAction,
  type QualityStandard,
  type QualityStandardItemInput,
} from "@/lib/api-client";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  StatusPill,
  type SectionProps,
} from "./types";

const SPECIALTIES = [
  { value: "building", label: "建筑工程" },
  { value: "structure", label: "结构工程" },
  { value: "mep", label: "机电工程" },
  { value: "decoration", label: "装饰装修" },
  { value: "municipal", label: "市政工程" },
  { value: "other", label: "其他" },
];

const CATEGORIES = [
  { value: "size", label: "尺寸偏差" },
  { value: "material", label: "材料性能" },
  { value: "appearance", label: "外观质量" },
  { value: "functional", label: "功能试验" },
  { value: "safety", label: "安全性能" },
  { value: "other", label: "其他" },
];

const METHODS = [
  { value: "measure", label: "量测" },
  { value: "visual", label: "观感检查" },
  { value: "sample", label: "抽样" },
  { value: "test_report", label: "检测报告" },
  { value: "other", label: "其他" },
];

const STANDARD_STATUS_LABELS: Record<string, string> = {
  active: "启用",
  disabled: "已停用",
};
const STANDARD_STATUS_TONES = { active: "success", disabled: "neutral" } as const;

export const LOT_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  pending_inspection: "待检查",
  inspecting: "检查中",
  pending_acceptance: "待验收",
  qualified: "合格",
  unqualified: "不合格",
};
const LOT_STATUS_TONES = {
  draft: "neutral",
  pending_inspection: "info",
  inspecting: "info",
  pending_acceptance: "warning",
  qualified: "success",
  unqualified: "danger",
} as const;

/** 检验批当前状态下允许执行的动作，用于按钮可见性判断。 */
export const LOT_ACTIONS: Record<string, { action: QualityLotAction; label: string }[]> = {
  draft: [{ action: "submit", label: "提交待检查" }],
  pending_inspection: [{ action: "start_inspection", label: "开始检查" }],
  inspecting: [{ action: "submit_for_acceptance", label: "提交验收" }],
  pending_acceptance: [
    { action: "accept", label: "验收合格" },
    { action: "reject", label: "验收不合格" },
  ],
};

function itemsText(items: QualityStandardItemInput[]) {
  return items
    .map(
      (item, index) =>
        `${index + 1}. ${item.name}｜分类:${item.category}｜方法:${item.method}｜标准:${item.standard}`,
    )
    .join("\n");
}

function parseItems(text: string): QualityStandardItemInput[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, index) => {
      const [name, category, method, standard] = line.split("｜").map((part) => part.trim());
      return {
        name: name?.replace(/^\d+\.\s*/, "") ?? "",
        category: (category?.split(":")[1] ?? "other").trim(),
        method: (method?.split(":")[1] ?? "visual").trim(),
        standard: standard?.split(":")[1]?.trim() ?? "按规范要求",
        acceptance_requirement: "",
        sort_order: index,
      };
    });
}

export function QualityStandardsSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [name, setName] = useState("");
  const [specialty, setSpecialty] = useState("building");
  const [subdivision, setSubdivision] = useState("");
  const [subitem, setSubitem] = useState("");
  const [version, setVersion] = useState("V1");
  const [items, setItems] = useState("钢筋间距｜分类:size｜方法:measure｜标准:间距偏差不超过 ±10mm");
  const [formError, setFormError] = useState("");
  const [editing, setEditing] = useState<QualityStandard | null>(null);
  const [disableTarget, setDisableTarget] = useState<QualityStandard | null>(null);
  const [versionTarget, setVersionTarget] = useState<QualityStandard | null>(null);
  const [nextVersion, setNextVersion] = useState("");

  const resetForm = () => {
    setEditing(null);
    setName("");
    setSubdivision("");
    setSubitem("");
    setVersion("V1");
    setItems("");
    setFormError("");
  };

  const submit = async () => {
    setFormError("");
    if (!name.trim()) {
      setFormError("请填写质量标准名称。");
      return;
    }
    const parsed = parseItems(items);
    const ok = await run(async () => {
      if (editing) {
        await updateQualityStandard(projectId, editing.id, {
          name: name.trim(),
          specialty,
          subdivision,
          subitem,
          items: parsed,
        });
      } else {
        await createQualityStandard(projectId, {
          name: name.trim(),
          specialty,
          subdivision,
          subitem,
          version,
          items: parsed,
        });
      }
      resetForm();
      onReload();
    }, editing ? "质量标准已更新" : "质量标准已创建");
    if (ok) {
      setEditing(null);
    }
  };

  const startEdit = (standard: QualityStandard) => {
    setEditing(standard);
    setName(standard.name);
    setSpecialty(standard.specialty);
    setSubdivision(standard.subdivision);
    setSubitem(standard.subitem);
    setItems(itemsText(standard.items));
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">{editing ? `编辑质量标准 ${editing.code}` : "新增质量标准"}</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">标准名称</span>
            <input
              aria-label="标准名称"
              className="w-full rounded border px-2 py-1"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">专业</span>
            <select
              aria-label="标准专业"
              className="w-full rounded border px-2 py-1"
              value={specialty}
              onChange={(event) => setSpecialty(event.target.value)}
            >
              {SPECIALTIES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">版本号</span>
            <input
              aria-label="标准版本"
              className="w-full rounded border px-2 py-1"
              value={version}
              disabled={Boolean(editing)}
              onChange={(event) => setVersion(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">分部工程</span>
            <input
              aria-label="标准分部工程"
              className="w-full rounded border px-2 py-1"
              value={subdivision}
              onChange={(event) => setSubdivision(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">分项工程</span>
            <input
              aria-label="标准分项工程"
              className="w-full rounded border px-2 py-1"
              value={subitem}
              onChange={(event) => setSubitem(event.target.value)}
            />
          </label>
        </div>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">
            检查项目（每行：名称｜分类:size｜方法:measure｜检查标准）
          </span>
          <textarea
            aria-label="检查项目"
            className="h-24 w-full rounded border px-2 py-1"
            value={items}
            onChange={(event) => setItems(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <div className="flex gap-2">
          <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
            {saving ? "提交中…" : editing ? "保存修改" : "创建标准"}
          </Button>
          {editing ? (
            <Button type="button" variant="outline" size="sm" onClick={resetForm}>
              取消编辑
            </Button>
          ) : null}
        </div>
      </div>

      {loading && data.standards.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载质量标准…</p>
      ) : data.standards.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有质量标准档案。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="质量标准列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">专业</th>
                <th className="p-2">分部/分项</th>
                <th className="p-2">版本</th>
                <th className="p-2">检查项目</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.standards.map((standard) => (
                <tr key={standard.id} className="border-t">
                  <td className="p-2">{standard.code}</td>
                  <td className="p-2">{standard.name}</td>
                  <td className="p-2">{specialtyLabel(standard.specialty)}</td>
                  <td className="p-2">
                    {standard.subdivision || "-"} / {standard.subitem || "-"}
                  </td>
                  <td className="p-2">{standard.version}</td>
                  <td className="p-2">{standard.items.length}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={STANDARD_STATUS_TONES}
                      labelMap={STANDARD_STATUS_LABELS}
                      status={standard.status}
                    />
                  </td>
                  <td className="space-x-2 p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={standard.status === "disabled"}
                      onClick={() => startEdit(standard)}
                    >
                      编辑
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={standard.status === "disabled"}
                      onClick={() => {
                        setVersionTarget(standard);
                        setNextVersion(`${standard.version}-r2`);
                      }}
                    >
                      新版本
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={standard.status === "disabled"}
                      onClick={() => setDisableTarget(standard)}
                    >
                      停用
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={disableTarget !== null}
        title="停用质量标准"
        description={`停用后 ${disableTarget?.code ?? ""} 不能用于新的检验批，已有检查记录保留原标准版本。`}
        confirmText="确认停用"
        isConfirming={saving}
        tone="danger"
        onCancel={() => setDisableTarget(null)}
        onConfirm={() => {
          const target = disableTarget;
          if (!target) return;
          void run(async () => {
            await disableQualityStandard(projectId, target.id);
            setDisableTarget(null);
            onReload();
          }, "质量标准已停用");
        }}
      />
      <ConfirmDialog
        open={versionTarget !== null}
        title="发布新版本"
        description={`将 ${versionTarget?.code ?? ""} 发布为新版本，历史检验批仍引用原版本。`}
        confirmText="发布新版本"
        isConfirming={saving}
        onCancel={() => setVersionTarget(null)}
        onConfirm={() => {
          const target = versionTarget;
          if (!target) return;
          if (!nextVersion.trim()) return;
          void run(async () => {
            await publishQualityStandardVersion(projectId, target.id, {
              version: nextVersion.trim(),
            });
            setVersionTarget(null);
            onReload();
          }, "质量标准已发布新版本");
        }}
      >
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">新版本号</span>
          <input
            aria-label="新版本号"
            className="w-full rounded border px-2 py-1"
            value={nextVersion}
            onChange={(event) => setNextVersion(event.target.value)}
          />
        </label>
      </ConfirmDialog>
    </div>
  );
}

function specialtyLabel(value: string) {
  return SPECIALTIES.find((item) => item.value === value)?.label ?? value;
}

export function QualityLotsSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [name, setName] = useState("");
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [subdivision, setSubdivision] = useState("");
  const [subitem, setSubitem] = useState("");
  const [specialty, setSpecialty] = useState("building");
  const [location, setLocation] = useState("");
  const [team, setTeam] = useState("");
  const [constructionUnit, setConstructionUnit] = useState("");
  const [constructionDate, setConstructionDate] = useState("");
  const [standardIds, setStandardIds] = useState<string[]>([]);
  const [detail, setDetail] = useState<QualityLot | null>(null);
  const [formError, setFormError] = useState("");
  const [pendingAction, setPendingAction] = useState<{
    lot: QualityLot;
    action: QualityLotAction;
    label: string;
  } | null>(null);

  const activeStandards = data.standards.filter((standard) => standard.status === "active");

  const reset = () => {
    setName("");
    setWbsTaskId("");
    setSubdivision("");
    setSubitem("");
    setLocation("");
    setTeam("");
    setConstructionUnit("");
    setConstructionDate("");
    setStandardIds([]);
    setFormError("");
  };

  const submit = async () => {
    setFormError("");
    if (!name.trim() || !constructionDate) {
      setFormError("请填写检验批名称与施工日期。");
      return;
    }
    if (standardIds.length === 0) {
      setFormError("请至少引用一项启用的质量标准。");
      return;
    }
    const ok = await run(async () => {
      await createQualityLot(projectId, {
        name: name.trim(),
        wbs_task_id: wbsTaskId || null,
        subdivision,
        subitem,
        specialty,
        location,
        team,
        construction_unit: constructionUnit,
        construction_date: constructionDate,
        standard_ids: standardIds,
      });
      reset();
      onReload();
    }, "检验批已创建");
    if (ok) {
      setStandardIds([]);
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">新增检验批</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检验批名称</span>
            <input
              aria-label="检验批名称"
              className="w-full rounded border px-2 py-1"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">施工日期</span>
            <input
              aria-label="施工日期"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={constructionDate}
              onChange={(event) => setConstructionDate(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">关联 WBS 任务</span>
            <select
              aria-label="关联 WBS 任务"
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
            <span className="mb-1 block text-muted-foreground">专业</span>
            <select
              aria-label="检验批专业"
              className="w-full rounded border px-2 py-1"
              value={specialty}
              onChange={(event) => setSpecialty(event.target.value)}
            >
              {SPECIALTIES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">分部工程</span>
            <input
              aria-label="检验批分部工程"
              className="w-full rounded border px-2 py-1"
              value={subdivision}
              onChange={(event) => setSubdivision(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">分项工程</span>
            <input
              aria-label="检验批分项工程"
              className="w-full rounded border px-2 py-1"
              value={subitem}
              onChange={(event) => setSubitem(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">施工部位</span>
            <input
              aria-label="施工部位"
              className="w-full rounded border px-2 py-1"
              value={location}
              onChange={(event) => setLocation(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">施工班组</span>
            <input
              aria-label="施工班组"
              className="w-full rounded border px-2 py-1"
              value={team}
              onChange={(event) => setTeam(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">施工单位</span>
            <input
              aria-label="施工单位"
              className="w-full rounded border px-2 py-1"
              value={constructionUnit}
              onChange={(event) => setConstructionUnit(event.target.value)}
            />
          </label>
        </div>
        <fieldset className="text-sm">
          <legend className="mb-1 text-muted-foreground">引用质量标准（仅启用的标准可选）</legend>
          <div className="flex flex-wrap gap-3">
            {activeStandards.length === 0 ? (
              <span className="text-muted-foreground">暂无启用的质量标准，请先在质量标准中创建。</span>
            ) : (
              activeStandards.map((standard) => (
                <label key={standard.id} className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    aria-label={`引用标准 ${standard.code}`}
                    checked={standardIds.includes(standard.id)}
                    onChange={(event) =>
                      setStandardIds((current) =>
                        event.target.checked
                          ? [...current, standard.id]
                          : current.filter((id) => id !== standard.id),
                      )
                    }
                  />
                  {standard.code} {standard.name}（{standard.version}）
                </label>
              ))
            )}
          </div>
        </fieldset>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "创建检验批"}
        </Button>
      </div>

      {loading && data.lots.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载检验批…</p>
      ) : data.lots.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有检验批。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="检验批列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">施工部位</th>
                <th className="p-2">施工日期</th>
                <th className="p-2">检查项目</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.lots.map((lot) => (
                <tr key={lot.id} className="border-t">
                  <td className="p-2">{lot.code}</td>
                  <td className="p-2">{lot.name}</td>
                  <td className="p-2">{lot.location || "-"}</td>
                  <td className="p-2">{lot.construction_date}</td>
                  <td className="p-2">{lot.check_items.length}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={LOT_STATUS_TONES}
                      labelMap={LOT_STATUS_LABELS}
                      status={lot.status}
                    />
                  </td>
                  <td className="space-x-2 p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDetail(lot)}
                    >
                      详情
                    </Button>
                    {(LOT_ACTIONS[lot.status] ?? []).map((item) => (
                      <Button
                        key={item.action}
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={saving}
                        onClick={() => setPendingAction({ lot, ...item })}
                      >
                        {item.label}
                      </Button>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {detail ? (
        <DetailPanel title={`检验批详情 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="名称">{detail.name}</DetailRow>
          <DetailRow label="状态">
            <StatusPill toneMap={LOT_STATUS_TONES} labelMap={LOT_STATUS_LABELS} status={detail.status} />
          </DetailRow>
          <DetailRow label="施工部位">{detail.location || "-"}</DetailRow>
          <DetailRow label="施工班组">{detail.team || "-"}</DetailRow>
          <DetailRow label="关联 WBS 任务">
            {detail.wbs_task_id
              ? (() => {
                  const task = data.wbsTasks.find((item) => item.id === detail.wbs_task_id);
                  return task
                    ? `${task.code} ${task.name}（${detail.wbs_task_id}）`
                    : `${detail.wbs_task_id}（任务信息不可用）`;
                })()
              : "未关联"}
          </DetailRow>
          <DetailRow label="引用标准">
            {detail.standards.map((ref) => `${ref.standard_code}（${ref.standard_version}）`).join("、") ||
              "-"}
          </DetailRow>
          <div>
            <h4 className="mb-1 text-sm font-medium">检查项目</h4>
            {detail.check_items.length === 0 ? (
              <p className="text-sm text-muted-foreground">无检查项目。</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {detail.check_items.map((item) => (
                  <li key={item.id} className="rounded border p-2">
                    <div className="font-medium">{item.name}</div>
                    <div className="text-muted-foreground">
                      分类：{CATEGORIES.find((c) => c.value === item.category)?.label ?? item.category}
                      ｜方法：{METHODS.find((m) => m.value === item.method)?.label ?? item.method}
                    </div>
                    <div className="text-muted-foreground">检查标准：{item.standard}</div>
                    {item.acceptance_requirement ? (
                      <div className="text-muted-foreground">验收要求：{item.acceptance_requirement}</div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <h4 className="mb-1 text-sm font-medium">状态流转</h4>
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
        open={pendingAction !== null}
        title={pendingAction ? `${pendingAction.label}` : ""}
        description={
          pendingAction
            ? `确认对检验批 ${pendingAction.lot.code} 执行「${pendingAction.label}」？该操作会写入状态事件且不可撤销。`
            : undefined
        }
        confirmText="确认执行"
        isConfirming={saving}
        onCancel={() => setPendingAction(null)}
        onConfirm={() => {
          const target = pendingAction;
          if (!target) return;
          void run(async () => {
            const updated = await changeQualityLotStatus(projectId, target.lot.id, {
              action: target.action,
              operator: "质量员",
            });
            setPendingAction(null);
            setDetail(updated);
            onReload();
          }, "检验批状态已更新");
        }}
      />
    </div>
  );
}
