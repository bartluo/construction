/** 安全风险辨识与危险源台账分区。 */

"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  addSafetyControlRecord,
  assessSafetyRisk,
  changeSafetyHazardStatus,
  createSafetyHazard,
  createSafetyRisk,
  getSafetyHazard,
  getSafetyRisk,
  getSafetyRiskHistory,
  releaseSafetyRisk,
  updateSafetyHazard,
  updateSafetyRisk,
  type SafetyHazard,
  type SafetyRisk,
  type SafetyRiskHistoryEntry,
} from "@/lib/api-client";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  HAZARD_STATUS_LABELS,
  HAZARD_STATUS_TONES,
  RISK_CATEGORY_LABELS,
  RISK_LEVEL_LABELS,
  RISK_LEVEL_TONES,
  RISK_STATUS_LABELS,
  RISK_STATUS_TONES,
  StatusPill,
  formatDateTime,
  nowLocalInput,
  type DataSectionProps,
} from "./types";

const FIELD = "rounded border px-2 py-1 text-sm";

const LEVEL_OPTIONS = [
  { value: 1, label: "1 极低" },
  { value: 2, label: "2 较低" },
  { value: 3, label: "3 中等" },
  { value: 4, label: "4 较高" },
  { value: 5, label: "5 极高" },
];

const CATEGORY_OPTIONS = Object.entries(RISK_CATEGORY_LABELS);

function errorText(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause);
}

/* ------------------------------ 安全风险辨识 ------------------------------ */

export function SafetyRisksSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [name, setName] = useState("");
  const [category, setCategory] = useState("fall");
  const [area, setArea] = useState("");
  const [location, setLocation] = useState("");
  const [responsibleUnit, setResponsibleUnit] = useState("");
  const [responsiblePerson, setResponsiblePerson] = useState("");
  const [measures, setMeasures] = useState("");
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [withAssessment, setWithAssessment] = useState(true);
  const [likelihood, setLikelihood] = useState(3);
  const [impact, setImpact] = useState(3);
  const [consequence, setConsequence] = useState("");
  const [assessor, setAssessor] = useState("");
  const [formError, setFormError] = useState("");

  const [statusFilter, setStatusFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [keyword, setKeyword] = useState("");

  const [selected, setSelected] = useState<SafetyRisk | null>(null);
  const [history, setHistory] = useState<SafetyRiskHistoryEntry[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [detailError, setDetailError] = useState("");

  const [assessRiskId, setAssessRiskId] = useState("");
  const [assessLikelihood, setAssessLikelihood] = useState(3);
  const [assessImpact, setAssessImpact] = useState(3);
  const [assessConsequence, setAssessConsequence] = useState("");
  const [assessPerson, setAssessPerson] = useState("");

  const filtered = data.risks.filter((risk) => {
    if (statusFilter && risk.status !== statusFilter) return false;
    if (levelFilter && risk.level !== levelFilter) return false;
    if (keyword && !`${risk.code} ${risk.name} ${risk.area} ${risk.location}`.includes(keyword)) {
      return false;
    }
    return true;
  });

  async function openDetail(riskId: string) {
    setDetailError("");
    setHistoryLoading(true);
    try {
      const [risk, entries] = await Promise.all([
        getSafetyRisk(projectId, riskId),
        getSafetyRiskHistory(projectId, riskId),
      ]);
      setSelected(risk.data);
      setHistory(entries.data);
      setAssessRiskId(risk.data.id);
    } catch (cause) {
      setDetailError(errorText(cause));
    } finally {
      setHistoryLoading(false);
    }
  }

  async function submitCreate() {
    if (!name.trim()) {
      setFormError("风险名称不能为空");
      return;
    }
    if (withAssessment && (!consequence.trim() || !assessor.trim())) {
      setFormError("评估后果与评估人不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyRisk(projectId, {
          name: name.trim(),
          category,
          area,
          location,
          responsible_unit: responsibleUnit,
          responsible_person: responsiblePerson,
          measures,
          wbs_task_id: wbsTaskId || null,
          assessment: withAssessment
            ? {
                likelihood,
                impact,
                consequence: consequence.trim(),
                measures,
                assessor: assessor.trim(),
              }
            : null,
        }),
      "安全风险已登记",
    );
    if (ok) {
      setName("");
      setConsequence("");
      onReload();
    }
  }

  async function submitAssess() {
    if (!assessRiskId) {
      setFormError("请先选择要评估的风险");
      return;
    }
    if (!assessConsequence.trim() || !assessPerson.trim()) {
      setFormError("评估后果与评估人不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        assessSafetyRisk(projectId, assessRiskId, {
          likelihood: assessLikelihood,
          impact: assessImpact,
          consequence: assessConsequence.trim(),
          assessor: assessPerson.trim(),
        }),
      "风险评估已记录",
    );
    if (ok) {
      setAssessConsequence("");
      onReload();
      if (selected) void openDetail(selected.id);
    }
  }

  async function submitUpdate(risk: SafetyRisk) {
    const ok = await run(
      () =>
        updateSafetyRisk(projectId, risk.id, {
          measures,
          responsible_unit: responsibleUnit || risk.responsible_unit,
          responsible_person: responsiblePerson || risk.responsible_person,
        }),
      "风险信息已更新",
    );
    if (ok) onReload();
  }

  async function submitRelease(risk: SafetyRisk) {
    if (!window.confirm(`确认解除风险 ${risk.code}？解除后将记录状态事件且不可撤销。`)) return;
    const ok = await run(
      () => releaseSafetyRisk(projectId, risk.id, { operator: responsiblePerson, note: "现场确认风险已解除" }),
      "风险已解除",
    );
    if (ok) onReload();
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-2">
        <div className="space-y-2 rounded-lg border p-3">
          <h3 className="font-medium">登记安全风险</h3>
          <label className="block text-sm">
            风险名称
            <input aria-label="风险名称" className={`${FIELD} mt-1 w-full`} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-sm">
            风险类别
            <select aria-label="风险类别" className={`${FIELD} mt-1 w-full`} value={category} onChange={(e) => setCategory(e.target.value)}>
              {CATEGORY_OPTIONS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="block text-sm">
              区域
              <input aria-label="风险区域" className={`${FIELD} mt-1 w-full`} value={area} onChange={(e) => setArea(e.target.value)} />
            </label>
            <label className="block text-sm">
              具体部位
              <input aria-label="风险部位" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
            </label>
            <label className="block text-sm">
              责任单位
              <input aria-label="风险责任单位" className={`${FIELD} mt-1 w-full`} value={responsibleUnit} onChange={(e) => setResponsibleUnit(e.target.value)} />
            </label>
            <label className="block text-sm">
              责任人
              <input aria-label="风险责任人" className={`${FIELD} mt-1 w-full`} value={responsiblePerson} onChange={(e) => setResponsiblePerson(e.target.value)} />
            </label>
          </div>
          <label className="block text-sm">
            关联 WBS 任务
            <select aria-label="关联 WBS 任务" className={`${FIELD} mt-1 w-full`} value={wbsTaskId} onChange={(e) => setWbsTaskId(e.target.value)}>
              <option value="">不关联</option>
              {data.wbsTasks.map((task) => (
                <option key={task.id} value={task.id}>
                  {task.code} {task.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            控制措施
            <textarea aria-label="风险控制措施" className={`${FIELD} mt-1 w-full`} rows={2} value={measures} onChange={(e) => setMeasures(e.target.value)} />
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={withAssessment} onChange={(e) => setWithAssessment(e.target.checked)} />
            登记时同步评估
          </label>
          {withAssessment ? (
            <div className="grid grid-cols-2 gap-2 rounded border p-2">
              <label className="block text-sm">
                可能性
                <select aria-label="可能性" className={`${FIELD} mt-1 w-full`} value={likelihood} onChange={(e) => setLikelihood(Number(e.target.value))}>
                  {LEVEL_OPTIONS.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                影响
                <select aria-label="影响" className={`${FIELD} mt-1 w-full`} value={impact} onChange={(e) => setImpact(Number(e.target.value))}>
                  {LEVEL_OPTIONS.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <p className="col-span-2 text-xs text-muted-foreground">
                风险等级由后端按“可能性 × 影响”分值规则自动计算：≤4 低、≤9 中、≤15 高，其余重大。
              </p>
              <label className="col-span-2 block text-sm">
                可能后果
                <input aria-label="可能后果" className={`${FIELD} mt-1 w-full`} value={consequence} onChange={(e) => setConsequence(e.target.value)} />
              </label>
              <label className="col-span-2 block text-sm">
                评估人
                <input aria-label="评估人" className={`${FIELD} mt-1 w-full`} value={assessor} onChange={(e) => setAssessor(e.target.value)} />
              </label>
            </div>
          ) : null}
          {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
          <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
            {saving ? "提交中…" : "登记风险"}
          </Button>
        </div>

        <div className="space-y-2 rounded-lg border p-3">
          <h3 className="font-medium">风险复评与等级调整</h3>
          <label className="block text-sm">
            选择风险
            <select
              aria-label="复评风险"
              className={`${FIELD} mt-1 w-full`}
              value={assessRiskId}
              onChange={(e) => setAssessRiskId(e.target.value)}
            >
              <option value="">请选择</option>
              {data.risks.map((risk) => (
                <option key={risk.id} value={risk.id}>
                  {risk.code} {risk.name}
                </option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="block text-sm">
              可能性
              <select aria-label="复评可能性" className={`${FIELD} mt-1 w-full`} value={assessLikelihood} onChange={(e) => setAssessLikelihood(Number(e.target.value))}>
                {LEVEL_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              影响
              <select aria-label="复评影响" className={`${FIELD} mt-1 w-full`} value={assessImpact} onChange={(e) => setAssessImpact(Number(e.target.value))}>
                {LEVEL_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="block text-sm">
            评估后果
            <input aria-label="复评后果" className={`${FIELD} mt-1 w-full`} value={assessConsequence} onChange={(e) => setAssessConsequence(e.target.value)} />
          </label>
          <label className="block text-sm">
            评估人
            <input aria-label="复评评估人" className={`${FIELD} mt-1 w-full`} value={assessPerson} onChange={(e) => setAssessPerson(e.target.value)} />
          </label>
          <Button type="button" size="sm" disabled={saving} onClick={() => void submitAssess()}>
            提交复评
          </Button>
          <p className="text-xs text-muted-foreground">
            每次复评都会追加一条评估记录，等级调整历史不被覆盖。
          </p>
          {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">状态</span>
          <select aria-label="风险状态筛选" className={FIELD} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(RISK_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">等级</span>
          <select aria-label="风险等级筛选" className={FIELD} value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(RISK_LEVEL_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">关键字</span>
          <input aria-label="风险关键字" className={FIELD} value={keyword} onChange={(e) => setKeyword(e.target.value)} />
        </label>
        <Button type="button" variant="outline" size="sm" disabled={loading} onClick={onReload}>
          {loading ? "加载中…" : "刷新列表"}
        </Button>
      </div>

      {loading && data.risks.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载安全风险…</p>
      ) : filtered.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无安全风险记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="安全风险列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">类别</th>
                <th className="p-2">部位</th>
                <th className="p-2">等级</th>
                <th className="p-2">分值</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((risk) => (
                <tr key={risk.id} className="border-t">
                  <td className="p-2">{risk.code}</td>
                  <td className="p-2">{risk.name}</td>
                  <td className="p-2">{RISK_CATEGORY_LABELS[risk.category] ?? risk.category}</td>
                  <td className="p-2">{risk.area || risk.location || "-"}</td>
                  <td className="p-2">
                    <StatusPill toneMap={RISK_LEVEL_TONES} labelMap={RISK_LEVEL_LABELS} status={risk.level} />
                  </td>
                  <td className="p-2">{risk.score ?? "-"}</td>
                  <td className="p-2">
                    <StatusPill toneMap={RISK_STATUS_TONES} labelMap={RISK_STATUS_LABELS} status={risk.status} />
                  </td>
                  <td className="p-2">
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="underline" onClick={() => void openDetail(risk.id)}>
                        详情
                      </button>
                      <button
                        type="button"
                        className="underline"
                        disabled={saving || risk.status === "released"}
                        onClick={() => void submitUpdate(risk)}
                      >
                        保存措施
                      </button>
                      <button
                        type="button"
                        className="underline"
                        disabled={saving || risk.status === "released"}
                        onClick={() => void submitRelease(risk)}
                      >
                        解除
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
        <DetailPanel title={`安全风险详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          {historyLoading ? <p className="text-sm text-muted-foreground">正在加载历史…</p> : null}
          <DetailRow label="名称">{selected.name}</DetailRow>
          <DetailRow label="类别">{RISK_CATEGORY_LABELS[selected.category] ?? selected.category}</DetailRow>
          <DetailRow label="区域 / 部位">{`${selected.area || "-"} / ${selected.location || "-"}`}</DetailRow>
          <DetailRow label="责任单位">{selected.responsible_unit || "-"}</DetailRow>
          <DetailRow label="责任人">{selected.responsible_person || "-"}</DetailRow>
          <DetailRow label="当前等级">
            <StatusPill toneMap={RISK_LEVEL_TONES} labelMap={RISK_LEVEL_LABELS} status={selected.level} />
            （可能性 {selected.likelihood ?? "-"} × 影响 {selected.impact ?? "-"} = 分值 {selected.score ?? "-"}）
          </DetailRow>
          <DetailRow label="控制措施">{selected.measures || "-"}</DetailRow>
          <h4 className="font-medium">评估与状态历史（追加式，不覆盖）</h4>
          {history.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无历史记录。</p>
          ) : (
            <ol aria-label="风险评估历史" className="space-y-2 text-sm">
              {history.map((entry, index) => (
                <li key={`${entry.category}-${index}`} className="rounded border p-2">
                  {entry.category === "assessment" ? (
                    <>
                      <div className="font-medium">
                        评估：{entry.likelihood} × {entry.impact} = {entry.score}（
                        {RISK_LEVEL_LABELS[entry.level ?? ""] ?? entry.level}）
                      </div>
                      <div className="text-muted-foreground">评估人：{entry.assessor}</div>
                      <div className="text-muted-foreground">{formatDateTime(entry.assessed_at)}</div>
                    </>
                  ) : (
                    <>
                      <div className="font-medium">
                        状态：{entry.action}（{entry.from_status ? `${entry.from_status} → ` : ""}
                        {entry.to_status}）
                      </div>
                      {entry.operator ? (
                        <div className="text-muted-foreground">操作人：{entry.operator}</div>
                      ) : null}
                      <div className="text-xs text-muted-foreground">{formatDateTime(entry.created_at)}</div>
                    </>
                  )}
                </li>
              ))}
            </ol>
          )}
        </DetailPanel>
      ) : null}
    </div>
  );
}

/* ------------------------------ 危险源台账 ------------------------------ */

export function SafetyHazardsSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [name, setName] = useState("");
  const [category, setCategory] = useState("fall");
  const [level, setLevel] = useState("medium");
  const [area, setArea] = useState("");
  const [location, setLocation] = useState("");
  const [controlUnit, setControlUnit] = useState("");
  const [controlPerson, setControlPerson] = useState("");
  const [measures, setMeasures] = useState("");
  const [patrolFrequency, setPatrolFrequency] = useState("");
  const [riskId, setRiskId] = useState("");
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [formError, setFormError] = useState("");

  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");

  const [selected, setSelected] = useState<SafetyHazard | null>(null);
  const [recordType, setRecordType] = useState<"confirmation" | "patrol">("patrol");
  const [recordContent, setRecordContent] = useState("");
  const [recordBy, setRecordBy] = useState("");

  const filtered = data.hazards.filter((hazard) => {
    if (statusFilter && hazard.status !== statusFilter) return false;
    if (levelFilter && hazard.level !== levelFilter) return false;
    if (keyword && !`${hazard.code} ${hazard.name} ${hazard.area} ${hazard.location}`.includes(keyword)) {
      return false;
    }
    return true;
  });

  async function submitCreate() {
    if (!name.trim()) {
      setFormError("危险源名称不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyHazard(projectId, {
          name: name.trim(),
          category,
          level,
          area,
          location,
          control_unit: controlUnit,
          control_person: controlPerson,
          measures,
          patrol_frequency: patrolFrequency,
          risk_id: riskId || null,
          wbs_task_id: wbsTaskId || null,
        }),
      "危险源已登记",
    );
    if (ok) {
      setName("");
      onReload();
    }
  }

  async function openDetail(hazardId: string) {
    try {
      const response = await getSafetyHazard(projectId, hazardId);
      setSelected(response.data);
    } catch (cause) {
      setFormError(errorText(cause));
    }
  }

  async function changeStatus(hazard: SafetyHazard, action: "suspend" | "resume" | "disable") {
    const labels = { suspend: "暂停管控", resume: "恢复管控", disable: "停用" } as const;
    if (!window.confirm(`确认对危险源 ${hazard.code} 执行“${labels[action]}”？操作将追加状态历史。`)) {
      return;
    }
    const ok = await run(
      () => changeSafetyHazardStatus(projectId, hazard.id, { action, operator: controlPerson }),
      `危险源已${labels[action]}`,
    );
    if (ok) {
      onReload();
      if (selected?.id === hazard.id) void openDetail(hazard.id);
    }
  }

  async function submitUpdate(hazard: SafetyHazard) {
    const ok = await run(
      () =>
        updateSafetyHazard(projectId, hazard.id, {
          level: level || hazard.level,
          measures: measures || hazard.measures,
          patrol_frequency: patrolFrequency || hazard.patrol_frequency,
          control_person: controlPerson || hazard.control_person,
        }),
      "危险源台账已更新",
    );
    if (ok) {
      onReload();
      if (selected?.id === hazard.id) void openDetail(hazard.id);
    }
  }

  async function submitRecord() {
    if (!selected) return;
    if (!recordBy.trim()) {
      setFormError("确认人不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        addSafetyControlRecord(projectId, selected.id, {
          record_type: recordType,
          content: recordContent,
          confirmed_by: recordBy.trim(),
          operator: recordBy.trim(),
        }),
      "管控记录已追加",
    );
    if (ok) {
      setRecordContent("");
      onReload();
      void openDetail(selected.id);
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记危险源</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm">
            危险源名称
            <input aria-label="危险源名称" className={`${FIELD} mt-1 w-full`} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-sm">
            类别
            <select aria-label="危险源类别" className={`${FIELD} mt-1 w-full`} value={category} onChange={(e) => setCategory(e.target.value)}>
              {CATEGORY_OPTIONS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            等级
            <select aria-label="危险源等级" className={`${FIELD} mt-1 w-full`} value={level} onChange={(e) => setLevel(e.target.value)}>
              {Object.entries(RISK_LEVEL_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            区域
            <input aria-label="危险源区域" className={`${FIELD} mt-1 w-full`} value={area} onChange={(e) => setArea(e.target.value)} />
          </label>
          <label className="block text-sm">
            具体部位
            <input aria-label="危险源部位" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
          <label className="block text-sm">
            巡查频次
            <input aria-label="巡查频次" className={`${FIELD} mt-1 w-full`} value={patrolFrequency} onChange={(e) => setPatrolFrequency(e.target.value)} />
          </label>
          <label className="block text-sm">
            管控单位
            <input aria-label="管控单位" className={`${FIELD} mt-1 w-full`} value={controlUnit} onChange={(e) => setControlUnit(e.target.value)} />
          </label>
          <label className="block text-sm">
            管控责任人
            <input aria-label="管控责任人" className={`${FIELD} mt-1 w-full`} value={controlPerson} onChange={(e) => setControlPerson(e.target.value)} />
          </label>
          <label className="block text-sm">
            关联安全风险
            <select aria-label="关联安全风险" className={`${FIELD} mt-1 w-full`} value={riskId} onChange={(e) => setRiskId(e.target.value)}>
              <option value="">不关联</option>
              {data.risks.map((risk) => (
                <option key={risk.id} value={risk.id}>
                  {risk.code} {risk.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            关联 WBS 任务
            <select aria-label="危险源 WBS 任务" className={`${FIELD} mt-1 w-full`} value={wbsTaskId} onChange={(e) => setWbsTaskId(e.target.value)}>
              <option value="">不关联</option>
              {data.wbsTasks.map((task) => (
                <option key={task.id} value={task.id}>
                  {task.code} {task.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm md:col-span-2">
            管控措施
            <input aria-label="管控措施" className={`${FIELD} mt-1 w-full`} value={measures} onChange={(e) => setMeasures(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "登记危险源"}
        </Button>
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">状态</span>
          <select aria-label="危险源状态筛选" className={FIELD} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(HAZARD_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">等级</span>
          <select aria-label="危险源等级筛选" className={FIELD} value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)}>
            <option value="">全部</option>
            {Object.entries(RISK_LEVEL_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">关键字</span>
          <input aria-label="危险源关键字" className={FIELD} value={keyword} onChange={(e) => setKeyword(e.target.value)} />
        </label>
        <Button type="button" variant="outline" size="sm" disabled={loading} onClick={onReload}>
          {loading ? "加载中…" : "刷新列表"}
        </Button>
      </div>

      {loading && data.hazards.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载危险源台账…</p>
      ) : filtered.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无危险源记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="危险源台账" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">类别</th>
                <th className="p-2">等级</th>
                <th className="p-2">部位</th>
                <th className="p-2">管控单位 / 责任人</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((hazard) => (
                <tr key={hazard.id} className="border-t">
                  <td className="p-2">{hazard.code}</td>
                  <td className="p-2">{hazard.name}</td>
                  <td className="p-2">{RISK_CATEGORY_LABELS[hazard.category] ?? hazard.category}</td>
                  <td className="p-2">
                    <StatusPill toneMap={RISK_LEVEL_TONES} labelMap={RISK_LEVEL_LABELS} status={hazard.level} />
                  </td>
                  <td className="p-2">{hazard.area || hazard.location || "-"}</td>
                  <td className="p-2">{`${hazard.control_unit || "-"} / ${hazard.control_person || "-"}`}</td>
                  <td className="p-2">
                    <StatusPill toneMap={HAZARD_STATUS_TONES} labelMap={HAZARD_STATUS_LABELS} status={hazard.status} />
                  </td>
                  <td className="p-2">
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="underline" onClick={() => void openDetail(hazard.id)}>
                        详情
                      </button>
                      <button type="button" className="underline" disabled={saving || hazard.status === "disabled"} onClick={() => void submitUpdate(hazard)}>
                        保存
                      </button>
                      {hazard.status === "active" ? (
                        <button type="button" className="underline" disabled={saving} onClick={() => void changeStatus(hazard, "suspend")}>
                          暂停
                        </button>
                      ) : null}
                      {hazard.status === "suspended" ? (
                        <button type="button" className="underline" disabled={saving} onClick={() => void changeStatus(hazard, "resume")}>
                          恢复
                        </button>
                      ) : null}
                      {hazard.status !== "disabled" ? (
                        <button type="button" className="underline" disabled={saving} onClick={() => void changeStatus(hazard, "disable")}>
                          停用
                        </button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected ? (
        <DetailPanel title={`危险源详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="名称">{selected.name}</DetailRow>
          <DetailRow label="等级">
            <StatusPill toneMap={RISK_LEVEL_TONES} labelMap={RISK_LEVEL_LABELS} status={selected.level} />
          </DetailRow>
          <DetailRow label="区域 / 部位">{`${selected.area || "-"} / ${selected.location || "-"}`}</DetailRow>
          <DetailRow label="管控单位">{selected.control_unit || "-"}</DetailRow>
          <DetailRow label="管控责任人">{selected.control_person || "-"}</DetailRow>
          <DetailRow label="管控措施">{selected.measures || "-"}</DetailRow>
          <DetailRow label="巡查频次">{selected.patrol_frequency || "-"}</DetailRow>
          <DetailRow label="状态">
            <StatusPill toneMap={HAZARD_STATUS_TONES} labelMap={HAZARD_STATUS_LABELS} status={selected.status} />
          </DetailRow>
          <h4 className="font-medium">追加管控记录</h4>
          <div className="grid gap-2 md:grid-cols-3">
            <label className="block text-sm">
              记录类型
              <select aria-label="管控记录类型" className={`${FIELD} mt-1 w-full`} value={recordType} onChange={(e) => setRecordType(e.target.value as "confirmation" | "patrol")}>
                <option value="patrol">日常巡查</option>
                <option value="confirmation">责任人确认</option>
              </select>
            </label>
            <label className="block text-sm md:col-span-2">
              确认人
              <input aria-label="管控记录确认人" className={`${FIELD} mt-1 w-full`} value={recordBy} onChange={(e) => setRecordBy(e.target.value)} />
            </label>
            <label className="block text-sm md:col-span-3">
              记录内容
              <input aria-label="管控记录内容" className={`${FIELD} mt-1 w-full`} value={recordContent} onChange={(e) => setRecordContent(e.target.value)} />
            </label>
          </div>
          <Button type="button" size="sm" disabled={saving || selected.status === "disabled"} onClick={() => void submitRecord()}>
            追加记录
          </Button>
          <h4 className="font-medium">管控记录历史</h4>
          {selected.control_records.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无管控记录。</p>
          ) : (
            <ul aria-label="管控记录" className="space-y-2 text-sm">
              {selected.control_records.map((record) => (
                <li key={record.id} className="rounded border p-2">
                  <div className="font-medium">
                    {record.record_type === "patrol" ? "日常巡查" : "责任人确认"} · {record.confirmed_by}
                  </div>
                  {record.content ? <div className="text-muted-foreground">{record.content}</div> : null}
                  <div className="text-xs text-muted-foreground">{formatDateTime(record.recorded_at)}</div>
                </li>
              ))}
            </ul>
          )}
          <h4 className="font-medium">状态历史</h4>
          <EventTimeline events={selected.status_events} />
        </DetailPanel>
      ) : null}
    </div>
  );
}
