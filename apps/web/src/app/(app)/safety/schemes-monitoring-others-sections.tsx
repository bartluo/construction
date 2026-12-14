/** 专项施工方案、危大工程监测、安全教育培训、应急演练、安全事件分区。 */

"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  addSafetyDrillProcess,
  addSafetyMonitoringDisposal,
  addSafetyMonitoringReading,
  addSafetySchemeVersion,
  changeSafetyDrillStatus,
  changeSafetyEventStatus,
  changeSafetySchemeStatus,
  createSafetyDrill,
  createSafetyEvent,
  createSafetyMonitoring,
  createSafetyScheme,
  createSafetyTraining,
  getSafetyDrill,
  getSafetyEvent,
  getSafetyMonitoring,
  getSafetyScheme,
  stopSafetyMonitoring,
  updateSafetyDrillFollowUp,
  type SafetyDrill,
  type SafetyEvent,
  type SafetyMonitoring,
  type SafetyScheme,
  type SafetyAttendeeInput,
} from "@/lib/api-client";

import {
  ATTENDEE_RESULT_LABELS,
  DRILL_TYPES,
  DRILL_TYPE_LABELS,
  DRILL_STATUS_LABELS,
  DRILL_STATUS_TONES,
  DetailPanel,
  DetailRow,
  EVENT_STATUS_LABELS,
  EVENT_STATUS_TONES,
  EVENT_TYPE_LABELS,
  EventTimeline,
  MONITORING_CATEGORY_LABELS,
  MONITORING_STATUS_LABELS,
  MONITORING_STATUS_TONES,
  SCHEME_STATUS_LABELS,
  SCHEME_STATUS_TONES,
  StatusPill,
  TRAINING_TYPES,
  TRAINING_TYPE_LABELS,
  formatDateTime,
  formatNumber,
  nowLocalInput,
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

/* ------------------------------ 专项施工方案 ------------------------------ */

export function SafetySchemesSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [name, setName] = useState("");
  const [type, setType] = useState("模板工程及支撑体系");
  const [area, setArea] = useState("");
  const [preparingUnit, setPreparingUnit] = useState("");
  const [preparer, setPreparer] = useState("");
  const [version, setVersion] = useState("V1");
  const [preparedDate, setPreparedDate] = useState(todayIso());
  const [formError, setFormError] = useState("");

  const [selected, setSelected] = useState<SafetyScheme | null>(null);
  const [detailError, setDetailError] = useState("");
  const [newVersion, setNewVersion] = useState("V2");
  const [changeReason, setChangeReason] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [opinion, setOpinion] = useState("");

  async function submitCreate() {
    if (!name.trim() || !preparingUnit.trim() || !preparer.trim()) {
      setFormError("方案名称、编制单位与编制人不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyScheme(projectId, {
          name: name.trim(),
          type,
          area,
          preparing_unit: preparingUnit.trim(),
          preparer: preparer.trim(),
          version,
          prepared_date: preparedDate,
        }),
      "专项施工方案已登记",
    );
    if (ok) {
      setName("");
      onReload();
    }
  }

  async function openDetail(schemeId: string) {
    setDetailError("");
    try {
      const response = await getSafetyScheme(projectId, schemeId);
      setSelected(response.data);
      setNewVersion(`V${response.data.versions.length + 1}`);
    } catch (cause) {
      setDetailError(errorText(cause));
    }
  }

  async function submitVersion() {
    if (!selected) return;
    if (!newVersion.trim() || !changeReason.trim()) {
      setDetailError("版本号与变更原因不能为空");
      return;
    }
    const ok = await run(
      () =>
        addSafetySchemeVersion(projectId, selected.id, {
          version: newVersion.trim(),
          change_reason: changeReason.trim(),
          prepared_date: preparedDate,
        }),
      "方案版本已追加",
    );
    if (ok) {
      setChangeReason("");
      onReload();
      void openDetail(selected.id);
    }
  }

  async function changeStatus(scheme: SafetyScheme, action: string, label: string) {
    if (["pass", "return"].includes(action) && (!reviewer.trim() || !opinion.trim())) {
      setDetailError("内部审查人审查意见不能为空");
      return;
    }
    if (!window.confirm(`确认对方案 ${scheme.code} 执行“${label}”？状态变更将追加历史。`)) return;
    const ok = await run(
      () =>
        changeSafetySchemeStatus(projectId, scheme.id, {
          action,
          operator: reviewer || preparer,
          note: opinion,
        }),
      `方案已${label}`,
    );
    if (ok) {
      onReload();
      if (selected?.id === scheme.id) void openDetail(scheme.id);
    }
  }

  return (
    <div className="space-y-4">
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-3 text-sm text-amber-950">
        本台账仅记录方案内部编制与内部审查状态；“内部审查通过”不等于法定审批、专家论证或主管部门审查结论。
      </div>
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记专项施工方案</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm md:col-span-2">
            方案名称
            <input aria-label="方案名称" className={`${FIELD} mt-1 w-full`} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-sm">
            方案类型
            <input aria-label="方案类型" className={`${FIELD} mt-1 w-full`} value={type} onChange={(e) => setType(e.target.value)} />
          </label>
          <label className="block text-sm">
            区域
            <input aria-label="方案区域" className={`${FIELD} mt-1 w-full`} value={area} onChange={(e) => setArea(e.target.value)} />
          </label>
          <label className="block text-sm">
            编制单位
            <input aria-label="编制单位" className={`${FIELD} mt-1 w-full`} value={preparingUnit} onChange={(e) => setPreparingUnit(e.target.value)} />
          </label>
          <label className="block text-sm">
            编制人
            <input aria-label="编制人" className={`${FIELD} mt-1 w-full`} value={preparer} onChange={(e) => setPreparer(e.target.value)} />
          </label>
          <label className="block text-sm">
            初始版本
            <input aria-label="初始版本" className={`${FIELD} mt-1 w-full`} value={version} onChange={(e) => setVersion(e.target.value)} />
          </label>
          <label className="block text-sm">
            编制日期
            <input aria-label="编制日期" type="date" className={`${FIELD} mt-1 w-full`} value={preparedDate} onChange={(e) => setPreparedDate(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "登记方案"}
        </Button>
      </div>

      {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
      {loading && data.schemes.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载专项施工方案…</p>
      ) : data.schemes.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无专项施工方案记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="专项施工方案台账" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">方案名称</th>
                <th className="p-2">类型</th>
                <th className="p-2">版本</th>
                <th className="p-2">编制单位 / 编制人</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.schemes.map((scheme) => (
                <tr key={scheme.id} className="border-t">
                  <td className="p-2">{scheme.code}</td>
                  <td className="p-2">{scheme.name}</td>
                  <td className="p-2">{scheme.type}</td>
                  <td className="p-2">{scheme.version}</td>
                  <td className="p-2">{`${scheme.preparing_unit} / ${scheme.preparer}`}</td>
                  <td className="p-2">
                    <StatusPill toneMap={SCHEME_STATUS_TONES} labelMap={SCHEME_STATUS_LABELS} status={scheme.status} />
                  </td>
                  <td className="p-2">
                    <button type="button" className="underline" onClick={() => void openDetail(scheme.id)}>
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
        <DetailPanel title={`专项施工方案详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="方案名称">{selected.name}</DetailRow>
          <DetailRow label="类型">{selected.type}</DetailRow>
          <DetailRow label="当前版本">{selected.version}</DetailRow>
          <DetailRow label="内部状态">
            <StatusPill toneMap={SCHEME_STATUS_TONES} labelMap={SCHEME_STATUS_LABELS} status={selected.status} />
          </DetailRow>
          <h4 className="font-medium">内部审查记录</h4>
          <div className="grid gap-2 md:grid-cols-2">
            <label className="block text-sm">
              审查人
              <input aria-label="方案审查人" className={`${FIELD} mt-1 w-full`} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
            </label>
            <label className="block text-sm">
              审查意见
              <input aria-label="方案审查意见" className={`${FIELD} mt-1 w-full`} value={opinion} onChange={(e) => setOpinion(e.target.value)} />
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "draft"} onClick={() => void changeStatus(selected, "submit", "提交内部审查")}>
              提交内部审查
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "pending_review"} onClick={() => void changeStatus(selected, "pass", "内部审查通过")}>
              内部审查通过
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "pending_review"} onClick={() => void changeStatus(selected, "return", "内部审查退回")}>
              内部审查退回
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "review_returned"} onClick={() => void changeStatus(selected, "revise", "恢复为草稿")}>
              退回后修订
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status === "archived"} onClick={() => void changeStatus(selected, "archive", "归档")}>
              归档
            </Button>
          </div>
          <h4 className="font-medium">版本管理</h4>
          <div className="grid gap-2 md:grid-cols-3">
            <label className="block text-sm">
              新版本号
              <input aria-label="新版本号" className={`${FIELD} mt-1 w-full`} value={newVersion} onChange={(e) => setNewVersion(e.target.value)} />
            </label>
            <label className="block text-sm md:col-span-2">
              变更原因
              <input aria-label="变更原因" className={`${FIELD} mt-1 w-full`} value={changeReason} onChange={(e) => setChangeReason(e.target.value)} />
            </label>
          </div>
          <Button type="button" size="sm" disabled={saving || selected.status === "archived"} onClick={() => void submitVersion()}>
            追加版本
          </Button>
          <ul aria-label="方案版本历史" className="space-y-2 text-sm">
            {selected.versions.map((item, index) => (
              <li key={`${item.version}-${index}`} className="rounded border p-2">
                <div className="font-medium">
                  {item.version}
                  {index === selected.versions.length - 1 ? "（当前）" : ""}
                </div>
                <div className="text-muted-foreground">变更原因：{item.change_reason || "-"}</div>
                <div className="text-xs text-muted-foreground">{formatDateTime(item.created_at)}</div>
              </li>
            ))}
          </ul>
          <h4 className="font-medium">内部审查历史</h4>
          {selected.reviews.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无审查记录。</p>
          ) : (
            <ol aria-label="方案审查历史" className="space-y-2 text-sm">
              {selected.reviews.map((review, index) => (
                <li key={`${review.created_at}-${index}`} className="rounded border p-2">
                  <div className="font-medium">
                    {review.action}（{review.from_status} → {review.to_status}）
                  </div>
                  <div className="text-muted-foreground">
                    {review.reviewer}：{review.opinion}
                  </div>
                </li>
              ))}
            </ol>
          )}
          <h4 className="font-medium">状态事件</h4>
          <EventTimeline events={selected.status_events} />
        </DetailPanel>
      ) : null}
    </div>
  );
}

/* ------------------------------ 危大工程监测 ------------------------------ */

export function SafetyMonitoringsSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [name, setName] = useState("");
  const [category, setCategory] = useState("settlement");
  const [engineeringType, setEngineeringType] = useState("");
  const [area, setArea] = useState("");
  const [item, setItem] = useState("");
  const [unit, setUnit] = useState("mm");
  const [frequency, setFrequency] = useState("");
  const [responsibleUnit, setResponsibleUnit] = useState("");
  const [responsiblePerson, setResponsiblePerson] = useState("");
  const [warningThreshold, setWarningThreshold] = useState("10");
  const [alarmThreshold, setAlarmThreshold] = useState("20");
  const [hazardId, setHazardId] = useState("");
  const [formError, setFormError] = useState("");

  const [selected, setSelected] = useState<SafetyMonitoring | null>(null);
  const [detailError, setDetailError] = useState("");
  const [value, setValue] = useState("");
  const [measuredAt, setMeasuredAt] = useState(nowLocalInput());
  const [operator, setOperator] = useState("");
  const [disposalMeasures, setDisposalMeasures] = useState("");

  async function submitCreate() {
    if (!name.trim() || !engineeringType.trim() || !item.trim() || !responsibleUnit.trim() || !responsiblePerson.trim()) {
      setFormError("监测项目名称、工程类型、监测项、责任单位与责任人不能为空");
      return;
    }
    if (alarmThreshold && Number(alarmThreshold) <= Number(warningThreshold)) {
      setFormError("报警阈值必须大于预警阈值，或留空表示不设报警阈值");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyMonitoring(projectId, {
          name: name.trim(),
          category,
          engineering_type: engineeringType.trim(),
          area,
          hazard_id: hazardId || null,
          item: item.trim(),
          frequency,
          unit,
          responsible_unit: responsibleUnit.trim(),
          responsible_person: responsiblePerson.trim(),
          warning_threshold: Number(warningThreshold),
          alarm_threshold: alarmThreshold ? Number(alarmThreshold) : null,
        }),
      "危大工程监测项目已登记",
    );
    if (ok) {
      setName("");
      onReload();
    }
  }

  async function openDetail(monitoringId: string) {
    setDetailError("");
    try {
      const response = await getSafetyMonitoring(projectId, monitoringId);
      setSelected(response.data);
      setOperator(response.data.responsible_person);
    } catch (cause) {
      setDetailError(errorText(cause));
    }
  }

  async function submitReading() {
    if (!selected) return;
    if (value.trim() === "" || !operator.trim()) {
      setDetailError("监测值与记录人不能为空");
      return;
    }
    const ok = await run(
      () =>
        addSafetyMonitoringReading(projectId, selected.id, {
          value: Number(value),
          measured_at: isoDateTime(measuredAt),
          operator: operator.trim(),
        }),
      "监测读数已记录",
    );
    if (ok) {
      setValue("");
      onReload();
      void openDetail(selected.id);
    }
  }

  async function submitDisposal() {
    if (!selected) return;
    if (!operator.trim() || !disposalMeasures.trim()) {
      setDetailError("处置人与处置措施不能为空");
      return;
    }
    const ok = await run(
      () =>
        addSafetyMonitoringDisposal(projectId, selected.id, {
          operator: operator.trim(),
          measures: disposalMeasures.trim(),
        }),
      "异常处置已记录",
    );
    if (ok) {
      setDisposalMeasures("");
      onReload();
      void openDetail(selected.id);
    }
  }

  async function submitStop() {
    if (!selected) return;
    if (!window.confirm(`确认停止监测项目 ${selected.code}？停止后不可继续录入数据。`)) return;
    const ok = await run(
      () => stopSafetyMonitoring(projectId, selected.id, { operator, note: "监测工作结束" }),
      "监测项目已停止",
    );
    if (ok) {
      onReload();
      void openDetail(selected.id);
    }
  }

  return (
    <div className="space-y-4">
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-3 text-sm text-amber-950">
        预警与报警阈值必须按项目专项方案与设计参数填写，系统不内置任何法规阈值；本台账为内部记录，不替代专业监测单位出具的监测报告。
      </div>
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记危大工程监测项目</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm md:col-span-2">
            监测项目名称
            <input aria-label="监测项目名称" className={`${FIELD} mt-1 w-full`} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-sm">
            监测类别
            <select aria-label="监测类别" className={`${FIELD} mt-1 w-full`} value={category} onChange={(e) => setCategory(e.target.value)}>
              {Object.entries(MONITORING_CATEGORY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            工程类型
            <input aria-label="工程类型" className={`${FIELD} mt-1 w-full`} value={engineeringType} onChange={(e) => setEngineeringType(e.target.value)} />
          </label>
          <label className="block text-sm">
            区域
            <input aria-label="监测区域" className={`${FIELD} mt-1 w-full`} value={area} onChange={(e) => setArea(e.target.value)} />
          </label>
          <label className="block text-sm">
            监测项
            <input aria-label="监测项" className={`${FIELD} mt-1 w-full`} value={item} onChange={(e) => setItem(e.target.value)} />
          </label>
          <label className="block text-sm">
            单位
            <input aria-label="监测单位" className={`${FIELD} mt-1 w-full`} value={unit} onChange={(e) => setUnit(e.target.value)} />
          </label>
          <label className="block text-sm">
            监测频次
            <input aria-label="监测频次" className={`${FIELD} mt-1 w-full`} value={frequency} onChange={(e) => setFrequency(e.target.value)} />
          </label>
          <label className="block text-sm">
            关联危险源
            <select aria-label="监测关联危险源" className={`${FIELD} mt-1 w-full`} value={hazardId} onChange={(e) => setHazardId(e.target.value)}>
              <option value="">不关联</option>
              {data.hazards.map((hazard) => (
                <option key={hazard.id} value={hazard.id}>
                  {hazard.code} {hazard.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            责任单位
            <input aria-label="监测责任单位" className={`${FIELD} mt-1 w-full`} value={responsibleUnit} onChange={(e) => setResponsibleUnit(e.target.value)} />
          </label>
          <label className="block text-sm">
            责任人
            <input aria-label="监测责任人" className={`${FIELD} mt-1 w-full`} value={responsiblePerson} onChange={(e) => setResponsiblePerson(e.target.value)} />
          </label>
          <label className="block text-sm">
            预警阈值
            <input aria-label="预警阈值" type="number" step="0.001" className={`${FIELD} mt-1 w-full`} value={warningThreshold} onChange={(e) => setWarningThreshold(e.target.value)} />
          </label>
          <label className="block text-sm">
            报警阈值（可留空）
            <input aria-label="报警阈值" type="number" step="0.001" className={`${FIELD} mt-1 w-full`} value={alarmThreshold} onChange={(e) => setAlarmThreshold(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "登记监测项目"}
        </Button>
      </div>

      {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
      {loading && data.monitorings.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载危大工程监测台账…</p>
      ) : data.monitorings.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无监测项目。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="危大工程监测台账" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">类别</th>
                <th className="p-2">监测项</th>
                <th className="p-2">预警 / 报警阈值</th>
                <th className="p-2">异常读数</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.monitorings.map((monitoring) => (
                <tr key={monitoring.id} className="border-t">
                  <td className="p-2">{monitoring.code}</td>
                  <td className="p-2">{monitoring.name}</td>
                  <td className="p-2">{MONITORING_CATEGORY_LABELS[monitoring.category] ?? monitoring.category}</td>
                  <td className="p-2">{monitoring.item}</td>
                  <td className="p-2">
                    {`${formatNumber(monitoring.warning_threshold)} / ${
                      monitoring.alarm_threshold === null ? "不设" : formatNumber(monitoring.alarm_threshold)
                    } ${monitoring.unit}`}
                  </td>
                  <td className="p-2">{monitoring.anomaly_count}</td>
                  <td className="p-2">
                    <StatusPill toneMap={MONITORING_STATUS_TONES} labelMap={MONITORING_STATUS_LABELS} status={monitoring.status} />
                  </td>
                  <td className="p-2">
                    <button type="button" className="underline" onClick={() => void openDetail(monitoring.id)}>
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
        <DetailPanel title={`监测详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="名称">{selected.name}</DetailRow>
          <DetailRow label="工程类型">{selected.engineering_type}</DetailRow>
          <DetailRow label="监测项">{`${selected.item}（${selected.unit}）`}</DetailRow>
          <DetailRow label="阈值">
            {`预警 ${formatNumber(selected.warning_threshold)} / 报警 ${
              selected.alarm_threshold === null ? "不设" : formatNumber(selected.alarm_threshold)
            }`}
          </DetailRow>
          <DetailRow label="状态">
            <StatusPill toneMap={MONITORING_STATUS_TONES} labelMap={MONITORING_STATUS_LABELS} status={selected.status} />
          </DetailRow>
          <div className="grid gap-2 md:grid-cols-3">
            <label className="block text-sm">
              监测值
              <input aria-label="监测值" type="number" step="0.001" className={`${FIELD} mt-1 w-full`} value={value} onChange={(e) => setValue(e.target.value)} />
            </label>
            <label className="block text-sm">
              测量时间
              <input aria-label="测量时间" type="datetime-local" className={`${FIELD} mt-1 w-full`} value={measuredAt} onChange={(e) => setMeasuredAt(e.target.value)} />
            </label>
            <label className="block text-sm">
              记录人
              <input aria-label="监测记录人" className={`${FIELD} mt-1 w-full`} value={operator} onChange={(e) => setOperator(e.target.value)} />
            </label>
          </div>
          <Button type="button" size="sm" disabled={saving || selected.status === "stopped"} onClick={() => void submitReading()}>
            记录监测读数
          </Button>
          <h4 className="font-medium">监测读数</h4>
          {selected.readings.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无读数。</p>
          ) : (
            <table aria-label="监测读数" className="w-full text-sm">
              <thead className="bg-muted text-left">
                <tr>
                  <th className="p-2">测量时间</th>
                  <th className="p-2">数值</th>
                  <th className="p-2">判定</th>
                  <th className="p-2">记录人</th>
                </tr>
              </thead>
              <tbody>
                {selected.readings.map((reading) => (
                  <tr key={reading.id} className="border-t">
                    <td className="p-2">{formatDateTime(reading.measured_at)}</td>
                    <td className="p-2">{formatNumber(reading.value)}</td>
                    <td className="p-2">
                      <StatusPill toneMap={MONITORING_STATUS_TONES} labelMap={MONITORING_STATUS_LABELS} status={reading.status} />
                    </td>
                    <td className="p-2">{reading.operator}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <h4 className="font-medium">异常处置</h4>
          <input
            aria-label="处置措施"
            className={`${FIELD} w-full`}
            placeholder="处置措施"
            value={disposalMeasures}
            onChange={(e) => setDisposalMeasures(e.target.value)}
          />
          <Button type="button" size="sm" variant="outline" disabled={saving || selected.status === "stopped"} onClick={() => void submitDisposal()}>
            记录处置
          </Button>
          <ul aria-label="处置记录" className="space-y-1 text-sm">
            {selected.disposals.map((disposal) => (
              <li key={disposal.id} className="rounded border p-2">
                <div className="font-medium">{disposal.operator}：{disposal.measures}</div>
                <div className="text-xs text-muted-foreground">{formatDateTime(disposal.handled_at)}</div>
              </li>
            ))}
          </ul>
          <Button type="button" size="sm" variant="outline" disabled={saving || selected.status === "stopped"} onClick={() => void submitStop()}>
            停止监测
          </Button>
        </DetailPanel>
      ) : null}
    </div>
  );
}

/* ------------------------------ 安全教育培训 ------------------------------ */

interface DraftAttendee extends SafetyAttendeeInput {
  key: string;
}

export function SafetyTrainingsSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [topic, setTopic] = useState("");
  const [type, setType] = useState("induction");
  const [trainedAt, setTrainedAt] = useState(nowLocalInput());
  const [location, setLocation] = useState("");
  const [lecturer, setLecturer] = useState("");
  const [organizer, setOrganizer] = useState("");
  const [content, setContent] = useState("");
  const [attendees, setAttendees] = useState<DraftAttendee[]>([
    { key: "1", name: "", unit: "", result: "passed" },
  ]);
  const [formError, setFormError] = useState("");

  function updateAttendee(key: string, patch: Partial<DraftAttendee>) {
    setAttendees((value) => value.map((item) => (item.key === key ? { ...item, ...patch } : item)));
  }

  async function submitCreate() {
    if (!topic.trim() || !lecturer.trim()) {
      setFormError("培训主题与主讲人不能为空");
      return;
    }
    const list = attendees.filter((item) => item.name.trim());
    if (list.length === 0) {
      setFormError("至少需要一名参训人员");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyTraining(projectId, {
          topic: topic.trim(),
          type,
          trained_at: isoDateTime(trainedAt),
          location,
          lecturer: lecturer.trim(),
          organizer,
          content,
          attendees: list.map((item) => ({
            name: item.name.trim(),
            unit: item.unit,
            result: item.result,
          })),
        }),
      "安全教育培训已记录",
    );
    if (ok) {
      setTopic("");
      setAttendees([{ key: String(Date.now()), name: "", unit: "", result: "passed" }]);
      onReload();
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记安全教育培训</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm md:col-span-2">
            培训主题
            <input aria-label="培训主题" className={`${FIELD} mt-1 w-full`} value={topic} onChange={(e) => setTopic(e.target.value)} />
          </label>
          <label className="block text-sm">
            培训类型
            <select aria-label="培训类型" className={`${FIELD} mt-1 w-full`} value={type} onChange={(e) => setType(e.target.value)}>
              {TRAINING_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            培训时间
            <input aria-label="培训时间" type="datetime-local" className={`${FIELD} mt-1 w-full`} value={trainedAt} onChange={(e) => setTrainedAt(e.target.value)} />
          </label>
          <label className="block text-sm">
            地点
            <input aria-label="培训地点" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
          <label className="block text-sm">
            主讲人
            <input aria-label="主讲人" className={`${FIELD} mt-1 w-full`} value={lecturer} onChange={(e) => setLecturer(e.target.value)} />
          </label>
          <label className="block text-sm">
            组织单位
            <input aria-label="组织单位" className={`${FIELD} mt-1 w-full`} value={organizer} onChange={(e) => setOrganizer(e.target.value)} />
          </label>
          <label className="block text-sm md:col-span-2">
            培训内容
            <input aria-label="培训内容" className={`${FIELD} mt-1 w-full`} value={content} onChange={(e) => setContent(e.target.value)} />
          </label>
        </div>
        <h4 className="text-sm font-medium">参训人员</h4>
        {attendees.map((attendee, index) => (
          <div key={attendee.key} className="grid gap-2 md:grid-cols-3">
            <label className="block text-sm">
              {`参训人员 ${index + 1}`}
              <input
                aria-label={`参训人员 ${index + 1}`}
                className={`${FIELD} mt-1 w-full`}
                value={attendee.name}
                onChange={(e) => updateAttendee(attendee.key, { name: e.target.value })}
              />
            </label>
            <label className="block text-sm">
              所属单位
              <input
                aria-label={`参训人员 ${index + 1} 单位`}
                className={`${FIELD} mt-1 w-full`}
                value={attendee.unit ?? ""}
                onChange={(e) => updateAttendee(attendee.key, { unit: e.target.value })}
              />
            </label>
            <label className="block text-sm">
              考核结果
              <select
                aria-label={`参训人员 ${index + 1} 结果`}
                className={`${FIELD} mt-1 w-full`}
                value={attendee.result ?? "passed"}
                onChange={(e) =>
                  updateAttendee(attendee.key, { result: e.target.value as SafetyAttendeeInput["result"] })
                }
              >
                {Object.entries(ATTENDEE_RESULT_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        ))}
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              setAttendees((value) => [
                ...value,
                { key: String(Date.now()), name: "", unit: "", result: "passed" },
              ])
            }
          >
            添加参训人员
          </Button>
          <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
            {saving ? "提交中…" : "提交培训记录"}
          </Button>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
      </div>

      {loading && data.trainings.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载培训记录…</p>
      ) : data.trainings.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无安全教育培训记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="安全教育培训记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">主题</th>
                <th className="p-2">类型</th>
                <th className="p-2">时间</th>
                <th className="p-2">主讲人</th>
                <th className="p-2">参训 / 通过 / 未通过 / 缺席</th>
              </tr>
            </thead>
            <tbody>
              {data.trainings.map((training) => (
                <tr key={training.id} className="border-t">
                  <td className="p-2">{training.code}</td>
                  <td className="p-2">{training.topic}</td>
                  <td className="p-2">{TRAINING_TYPE_LABELS[training.type] ?? training.type}</td>
                  <td className="p-2">{formatDateTime(training.trained_at)}</td>
                  <td className="p-2">{training.lecturer}</td>
                  <td className="p-2">
                    {`${training.attendee_count} / ${training.passed_count} / ${training.failed_count} / ${training.absent_count}`}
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

/* ------------------------------ 应急演练 ------------------------------ */

export function SafetyDrillsSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [name, setName] = useState("");
  const [type, setType] = useState("fire");
  const [plannedAt, setPlannedAt] = useState(nowLocalInput());
  const [location, setLocation] = useState("");
  const [plan, setPlan] = useState("");
  const [formError, setFormError] = useState("");

  const [selected, setSelected] = useState<SafetyDrill | null>(null);
  const [detailError, setDetailError] = useState("");
  const [process, setProcess] = useState("");
  const [evaluation, setEvaluation] = useState("");
  const [problems, setProblems] = useState("");
  const [improvements, setImprovements] = useState("");
  const [operator, setOperator] = useState("");
  const [followUpDeadline, setFollowUpDeadline] = useState(todayIso());

  async function submitCreate() {
    if (!name.trim()) {
      setFormError("演练名称不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyDrill(projectId, {
          name: name.trim(),
          type,
          planned_at: isoDateTime(plannedAt),
          location,
          plan,
        }),
      "应急演练已登记",
    );
    if (ok) {
      setName("");
      onReload();
    }
  }

  async function openDetail(drillId: string) {
    setDetailError("");
    try {
      const response = await getSafetyDrill(projectId, drillId);
      setSelected(response.data);
    } catch (cause) {
      setDetailError(errorText(cause));
    }
  }

  async function changeStatus(drill: SafetyDrill, action: "start" | "complete" | "cancel", label: string) {
    if (!window.confirm(`确认对演练 ${drill.code} 执行“${label}”？`)) return;
    const ok = await run(
      () => changeSafetyDrillStatus(projectId, drill.id, { action, operator }),
      `演练已${label}`,
    );
    if (ok) {
      onReload();
      void openDetail(drill.id);
    }
  }

  async function submitProcess() {
    if (!selected) return;
    if (!process.trim() || !operator.trim()) {
      setDetailError("演练过程与记录人不能为空");
      return;
    }
    const ok = await run(
      () =>
        addSafetyDrillProcess(projectId, selected.id, {
          process: process.trim(),
          evaluation,
          problems,
          improvements,
          operator: operator.trim(),
          follow_up_deadline: followUpDeadline || null,
        }),
      "演练过程已记录",
    );
    if (ok) {
      setProcess("");
      onReload();
      void openDetail(selected.id);
    }
  }

  async function updateFollowUp(drill: SafetyDrill, status: "pending" | "in_progress" | "done") {
    const ok = await run(
      () => updateSafetyDrillFollowUp(projectId, drill.id, { operator: operator || "演练负责人", status }),
      "整改跟踪已更新",
    );
    if (ok) {
      onReload();
      void openDetail(drill.id);
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记应急演练</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm md:col-span-2">
            演练名称
            <input aria-label="演练名称" className={`${FIELD} mt-1 w-full`} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-sm">
            演练类型
            <select aria-label="演练类型" className={`${FIELD} mt-1 w-full`} value={type} onChange={(e) => setType(e.target.value)}>
              {DRILL_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            计划时间
            <input aria-label="演练计划时间" type="datetime-local" className={`${FIELD} mt-1 w-full`} value={plannedAt} onChange={(e) => setPlannedAt(e.target.value)} />
          </label>
          <label className="block text-sm">
            地点
            <input aria-label="演练地点" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
          <label className="block text-sm">
            演练方案
            <input aria-label="演练方案" className={`${FIELD} mt-1 w-full`} value={plan} onChange={(e) => setPlan(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "登记演练"}
        </Button>
      </div>

      {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
      {loading && data.drills.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载应急演练记录…</p>
      ) : data.drills.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无应急演练记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="应急演练记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">类型</th>
                <th className="p-2">计划时间</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.drills.map((drill) => (
                <tr key={drill.id} className="border-t">
                  <td className="p-2">{drill.code}</td>
                  <td className="p-2">{drill.name}</td>
                  <td className="p-2">{DRILL_TYPE_LABELS[drill.type] ?? drill.type}</td>
                  <td className="p-2">{formatDateTime(drill.planned_at)}</td>
                  <td className="p-2">
                    <StatusPill toneMap={DRILL_STATUS_TONES} labelMap={DRILL_STATUS_LABELS} status={drill.status} />
                  </td>
                  <td className="p-2">
                    <button type="button" className="underline" onClick={() => void openDetail(drill.id)}>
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
        <DetailPanel title={`应急演练详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="名称">{selected.name}</DetailRow>
          <DetailRow label="状态">
            <StatusPill toneMap={DRILL_STATUS_TONES} labelMap={DRILL_STATUS_LABELS} status={selected.status} />
          </DetailRow>
          <DetailRow label="计划时间">{formatDateTime(selected.planned_at)}</DetailRow>
          <DetailRow label="地点">{selected.location || "-"}</DetailRow>
          <label className="block text-sm">
            操作人
            <input aria-label="演练操作人" className={`${FIELD} mt-1 w-full`} value={operator} onChange={(e) => setOperator(e.target.value)} />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "planned"} onClick={() => void changeStatus(selected, "start", "开始")}>
              开始演练
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "in_progress"} onClick={() => void changeStatus(selected, "complete", "完成")}>
              完成演练
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || !["planned", "in_progress"].includes(selected.status)} onClick={() => void changeStatus(selected, "cancel", "取消")}>
              取消演练
            </Button>
          </div>
          <h4 className="font-medium">记录演练过程</h4>
          <div className="grid gap-2 md:grid-cols-2">
            <label className="block text-sm md:col-span-2">
              演练过程
              <textarea aria-label="演练过程" className={`${FIELD} mt-1 w-full`} rows={2} value={process} onChange={(e) => setProcess(e.target.value)} />
            </label>
            <label className="block text-sm">
              评估
              <input aria-label="演练评估" className={`${FIELD} mt-1 w-full`} value={evaluation} onChange={(e) => setEvaluation(e.target.value)} />
            </label>
            <label className="block text-sm">
              存在问题
              <input aria-label="演练存在问题" className={`${FIELD} mt-1 w-full`} value={problems} onChange={(e) => setProblems(e.target.value)} />
            </label>
            <label className="block text-sm">
              改进措施
              <input aria-label="演练改进措施" className={`${FIELD} mt-1 w-full`} value={improvements} onChange={(e) => setImprovements(e.target.value)} />
            </label>
            <label className="block text-sm">
              整改跟踪期限
              <input aria-label="整改跟踪期限" type="date" className={`${FIELD} mt-1 w-full`} value={followUpDeadline} onChange={(e) => setFollowUpDeadline(e.target.value)} />
            </label>
          </div>
          <Button type="button" size="sm" disabled={saving || selected.status === "cancelled"} onClick={() => void submitProcess()}>
            记录过程
          </Button>
          <h4 className="font-medium">过程记录</h4>
          {selected.processes.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无过程记录。</p>
          ) : (
            <ul aria-label="演练过程记录" className="space-y-2 text-sm">
              {selected.processes.map((item, index) => (
                <li key={`${item.created_at}-${index}`} className="rounded border p-2">
                  <div className="font-medium">{item.process}</div>
                  {item.problems ? <div className="text-muted-foreground">问题：{item.problems}</div> : null}
                  {item.improvements ? <div className="text-muted-foreground">改进：{item.improvements}</div> : null}
                  <div className="text-xs text-muted-foreground">
                    {item.operator} · 跟踪状态 {item.follow_up_status}
                    {item.follow_up_deadline ? ` · 期限 ${item.follow_up_deadline}` : ""}
                  </div>
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap gap-2">
            {(["pending", "in_progress", "done"] as const).map((status) => (
              <Button key={status} type="button" variant="outline" size="sm" disabled={saving} onClick={() => void updateFollowUp(selected, status)}>
                {`跟踪：${{ pending: "待处理", in_progress: "处理中", done: "已完成" }[status]}`}
              </Button>
            ))}
          </div>
          <h4 className="font-medium">状态事件</h4>
          <EventTimeline events={selected.status_events} />
        </DetailPanel>
      ) : null}
    </div>
  );
}

/* ------------------------------ 安全事件 ------------------------------ */

export function SafetyEventsSection({ projectId, data, loading, saving, run, onReload }: DataSectionProps) {
  const [title, setTitle] = useState("");
  const [type, setType] = useState("near_miss");
  const [occurredAt, setOccurredAt] = useState(nowLocalInput());
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");
  const [hazardId, setHazardId] = useState("");
  const [formError, setFormError] = useState("");

  const [selected, setSelected] = useState<SafetyEvent | null>(null);
  const [detailError, setDetailError] = useState("");
  const [operator, setOperator] = useState("");
  const [content, setContent] = useState("");

  async function submitCreate() {
    if (!title.trim() || !location.trim() || !description.trim()) {
      setFormError("事件标题、地点与经过描述不能为空");
      return;
    }
    setFormError("");
    const ok = await run(
      () =>
        createSafetyEvent(projectId, {
          title: title.trim(),
          type,
          occurred_at: isoDateTime(occurredAt),
          location: location.trim(),
          description: description.trim(),
          hazard_id: hazardId || null,
        }),
      "安全事件已登记",
    );
    if (ok) {
      setTitle("");
      setDescription("");
      onReload();
    }
  }

  async function openDetail(eventId: string) {
    setDetailError("");
    try {
      const response = await getSafetyEvent(projectId, eventId);
      setSelected(response.data);
    } catch (cause) {
      setDetailError(errorText(cause));
    }
  }

  async function changeStatus(event: SafetyEvent, action: "investigate" | "rectify" | "close", label: string) {
    if (!operator.trim()) {
      setDetailError("操作人不能为空");
      return;
    }
    if (!window.confirm(`确认对事件 ${event.code} 执行“${label}”？状态变更将追加记录。`)) return;
    const ok = await run(
      () => changeSafetyEventStatus(projectId, event.id, { action, operator: operator.trim(), content }),
      `事件已${label}`,
    );
    if (ok) {
      setContent("");
      onReload();
      void openDetail(event.id);
    }
  }

  return (
    <div className="space-y-4">
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-3 text-sm text-amber-950">
        本台账为内部安全事件登记，不是法定生产安全事故上报系统；发生依法需上报的事故，仍须按法规要求向主管部门报告。
      </div>
      <div className="space-y-2 rounded-lg border p-3">
        <h3 className="font-medium">登记安全事件</h3>
        <div className="grid gap-2 md:grid-cols-3">
          <label className="block text-sm md:col-span-2">
            事件标题
            <input aria-label="事件标题" className={`${FIELD} mt-1 w-full`} value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="block text-sm">
            事件类型
            <select aria-label="事件类型" className={`${FIELD} mt-1 w-full`} value={type} onChange={(e) => setType(e.target.value)}>
              {Object.entries(EVENT_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            发生时间
            <input aria-label="事件发生时间" type="datetime-local" className={`${FIELD} mt-1 w-full`} value={occurredAt} onChange={(e) => setOccurredAt(e.target.value)} />
          </label>
          <label className="block text-sm">
            地点
            <input aria-label="事件地点" className={`${FIELD} mt-1 w-full`} value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
          <label className="block text-sm">
            关联危险源
            <select aria-label="事件关联危险源" className={`${FIELD} mt-1 w-full`} value={hazardId} onChange={(e) => setHazardId(e.target.value)}>
              <option value="">不关联</option>
              {data.hazards.map((hazard) => (
                <option key={hazard.id} value={hazard.id}>
                  {hazard.code} {hazard.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm md:col-span-3">
            经过描述
            <textarea aria-label="事件经过" className={`${FIELD} mt-1 w-full`} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
        </div>
        {formError ? <p role="alert" className="text-sm text-red-600">{formError}</p> : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submitCreate()}>
          {saving ? "提交中…" : "登记事件"}
        </Button>
      </div>

      {detailError ? <p role="alert" className="text-sm text-red-600">{detailError}</p> : null}
      {loading && data.events.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载安全事件…</p>
      ) : data.events.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无安全事件记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="安全事件列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">标题</th>
                <th className="p-2">类型</th>
                <th className="p-2">发生时间</th>
                <th className="p-2">地点</th>
                <th className="p-2">状态</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.events.map((event) => (
                <tr key={event.id} className="border-t">
                  <td className="p-2">{event.code}</td>
                  <td className="p-2">{event.title}</td>
                  <td className="p-2">{EVENT_TYPE_LABELS[event.type] ?? event.type}</td>
                  <td className="p-2">{formatDateTime(event.occurred_at)}</td>
                  <td className="p-2">{event.location}</td>
                  <td className="p-2">
                    <StatusPill toneMap={EVENT_STATUS_TONES} labelMap={EVENT_STATUS_LABELS} status={event.status} />
                  </td>
                  <td className="p-2">
                    <button type="button" className="underline" onClick={() => void openDetail(event.id)}>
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
        <DetailPanel title={`安全事件详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="标题">{selected.title}</DetailRow>
          <DetailRow label="类型">{EVENT_TYPE_LABELS[selected.type] ?? selected.type}</DetailRow>
          <DetailRow label="发生时间">{formatDateTime(selected.occurred_at)}</DetailRow>
          <DetailRow label="地点">{selected.location}</DetailRow>
          <DetailRow label="状态">
            <StatusPill toneMap={EVENT_STATUS_TONES} labelMap={EVENT_STATUS_LABELS} status={selected.status} />
          </DetailRow>
          <DetailRow label="经过">{selected.description}</DetailRow>
          <div className="grid gap-2 md:grid-cols-2">
            <label className="block text-sm">
              操作人
              <input aria-label="事件操作人" className={`${FIELD} mt-1 w-full`} value={operator} onChange={(e) => setOperator(e.target.value)} />
            </label>
            <label className="block text-sm">
              处理说明
              <input aria-label="事件处理说明" className={`${FIELD} mt-1 w-full`} value={content} onChange={(e) => setContent(e.target.value)} />
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "reported"} onClick={() => void changeStatus(selected, "investigate", "转入调查")}>
              转入调查
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || !["reported", "investigating"].includes(selected.status)} onClick={() => void changeStatus(selected, "rectify", "转入整改")}>
              转入整改
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={saving || selected.status !== "rectifying"} onClick={() => void changeStatus(selected, "close", "关闭")}>
              关闭事件
            </Button>
          </div>
          <h4 className="font-medium">处理记录</h4>
          {selected.records.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无处理记录。</p>
          ) : (
            <ol aria-label="事件处理记录" className="space-y-2 text-sm">
              {selected.records.map((record, index) => (
                <li key={`${record.created_at}-${index}`} className="rounded border p-2">
                  <div className="font-medium">
                    {record.action}（{record.from_status} → {record.to_status}）
                  </div>
                  <div className="text-muted-foreground">
                    {record.operator}
                    {record.content ? `：${record.content}` : ""}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </DetailPanel>
      ) : null}
    </div>
  );
}
