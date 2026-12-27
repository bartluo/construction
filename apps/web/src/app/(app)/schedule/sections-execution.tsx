"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { getScheduleExecutionDeviation, getScheduleTaskExecutionEvidence } from "@/lib/api-client";
import type {
  ScheduleExecutionDeviation,
  ScheduleExecutionEvidence,
  ScheduleExecutionEvidenceEquipmentRecord,
  ScheduleExecutionEvidenceLaborRecord,
  ScheduleExecutionEvidenceMaterialAllocation,
  ScheduleExecutionEvidenceProgress,
  ScheduleExecutionEvidenceSafetyInspection,
  ScheduleExecutionEvidenceSafetyIssue,
  ScheduleExecutionEvidenceSubcontractMeasurement,
} from "@/lib/api-client";

import { Empty, ErrorText, Metric, SectionCard, TextTable, dateValue, display } from "./schedule-ui";
import { PLAN_STATUS_LABELS, type SectionProps } from "./types";

const DEVIATION_TYPE_LABELS: Record<string, string> = {
  start_delay: "开始滞后",
  overdue_unfinished: "逾期未完成",
  progress_behind: "进度落后",
  late_completion: "逾期完成",
  critical_delay: "关键线路滞后",
};

const DEVIATION_FILTERS = ["全部", ...Object.keys(DEVIATION_TYPE_LABELS)] as const;

const CRITICAL_FILTERS = ["全部任务", "仅关键线路滞后"] as const;

const STATUS_LABELS: Record<string, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  completed: "已完成",
  blocked: "受阻",
};

type Phase = "idle" | "loading" | "ready" | "error";

interface DeviationState {
  phase: Phase;
  projectId: string;
  planId: string;
  result: ScheduleExecutionDeviation | null;
  error: unknown;
}

interface EvidenceState {
  phase: Phase;
  projectId: string;
  planId: string;
  taskId: string | null;
  taskLabel: string;
  result: ScheduleExecutionEvidence | null;
  error: unknown;
}

function percentValue(value: number | null): string {
  return value === null ? "—" : `${value.toFixed(1)}%`;
}

const PROGRESS_LIMIT = 20;

function changedAtValue(value: string): string {
  return value ? value.replace("T", " ").slice(0, 16) : "—";
}

function evidenceLinks(record: ScheduleExecutionEvidenceProgress): string {
  const parts: string[] = [];
  const groups = [
    {
      label: "施工日志",
      ids: record.site_log_ids,
      briefs: record.site_logs.map((item) => ({ id: item.id, code: item.log_no })),
    },
    {
      label: "工程变更",
      ids: record.change_record_ids,
      briefs: record.change_records.map((item) => ({ id: item.id, code: item.code })),
    },
    {
      label: "现场签证",
      ids: record.visit_record_ids,
      briefs: record.visit_records.map((item) => ({ id: item.id, code: item.code })),
    },
  ];
  for (const group of groups) {
    if (!group.ids.length) continue;
    // 以原始关联 ID 为准；brief 缺失时保留 ID 并说明当前不可查询，不视为从未关联
    const items = group.ids.map((id) => {
      const brief = group.briefs.find((item) => item.id === id);
      return brief?.code ? `${brief.code}(${id})` : `${id}（关联记录当前不可查询）`;
    });
    parts.push(`${group.label} ${items.join("、")}`);
  }
  return parts.length ? parts.join("；") : "无关联证据";
}

function lagValue(task: { max_lag_days: number | null }): string {
  return task.max_lag_days === null ? "—" : `${task.max_lag_days} 天`;
}

// 检测报告原始结论与状态标签：仅如实翻译，不转成质量验收结论
const TESTING_CONCLUSION_LABELS: Record<string, string> = {
  pass: "检测结论：合格（报告原始结论）",
  fail: "检测结论：不合格（报告原始结论）",
  undetermined: "检测结论：待定（报告原始结论）",
};

const TESTING_REVIEW_LABELS: Record<string, string> = {
  pending: "报告待审核",
  reviewed: "报告已复核",
};

const TESTING_PLAN_STATUS_LABELS: Record<string, string> = {
  active: "计划执行中",
  cancelled: "计划已取消",
};

const TESTING_SAMPLE_STATUS_LABELS: Record<string, string> = {
  draft: "取样草稿",
  sampled: "已取样",
  submitted: "已送检",
  testing: "检测中",
  reported: "已出报告",
  cancelled: "取样已取消",
  returned: "取样已退回",
};

const TESTING_ORDER_STATUS_LABELS: Record<string, string> = {
  draft: "委托草稿",
  submitted: "已提交委托",
  testing: "委托检测中",
  reported: "委托已出报告",
  cancelled: "委托已取消",
  returned: "委托已退回",
};

function labelOf(labels: Record<string, string>, value: string): string {
  return labels[value] ?? value;
}

function materialStatusLabel(row: ScheduleExecutionEvidenceMaterialAllocation): string {
  const remaining = Number(row.remaining_quantity);
  const reversed = Number(row.reversed_quantity);
  if (reversed > 0 && remaining === 0) return "已全部冲正";
  if (reversed > 0) return "存在冲正";
  return "已归集";
}

function MaterialEvidenceSection({ result }: { result: ScheduleExecutionEvidence }) {
  const logs = result.material_logs ?? [];
  const allocations = result.material_allocations ?? [];
  const hasEvidence = logs.length > 0 || allocations.length > 0;
  return (
    <>
      <h4 className="text-sm font-medium text-slate-700">材料实际消耗证据</h4>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="关联施工日志数量" value={result.material_site_log_count} />
        <Metric label="材料使用记录数量" value={result.material_usage_count} />
        <Metric label="库存出库流水数量" value={result.material_movement_count} />
        <Metric label="成本归集记录数量" value={result.material_allocation_count} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="冲正记录数量" value={result.material_reversal_count} />
        <Metric label="登记使用数量" value={result.material_registered_usage_quantity} />
        <Metric label="库存出库数量" value={result.material_issued_quantity} />
        <Metric label="已核实来源数量" value={result.material_verified_source_quantity} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="已归集数量" value={result.material_allocated_quantity} />
        <Metric label="已冲正数量" value={result.material_reversed_quantity} />
        <Metric label="剩余有效数量" value={result.material_remaining_effective_quantity} />
        <Metric label="来源不可追溯数量" value={result.material_untraceable_quantity} />
      </div>
      <p className="text-xs text-slate-500">{result.material_traceability}</p>
      {hasEvidence ? (
        <div className="space-y-3">
          <div>
            <p className="text-xs font-medium text-slate-600">按施工日志分组的材料使用记录</p>
            <div className="mt-2 space-y-2">
              {logs.map((log) => (
                <div key={log.site_log_id} className="rounded-md border border-slate-200 p-3">
                  <div className="text-sm text-slate-700">
                    <span className="font-medium">{log.log_no}</span>
                    <span className="ml-2 text-xs text-slate-500">
                      {dateValue(log.log_date)}｜{display(log.title)}｜{display(log.status)}
                    </span>
                  </div>
                  {log.usages.map((usage) => (
                    <div key={usage.usage_record_id} className="mt-2 pl-2 text-xs text-slate-600">
                      <div>
                        使用记录 {usage.usage_record_id}｜{display(usage.material_code)}｜
                        {display(usage.material_name)}｜规格 {display(usage.specification)}｜
                        登记使用 {display(usage.used_quantity)}
                        {usage.unit}｜出库 {display(usage.issued_quantity)}
                        {usage.unit}
                        {usage.traceable ? (
                          <span className="ml-1 text-emerald-600">来源可追溯</span>
                        ) : (
                          <span className="ml-1 text-amber-600">
                            来源不可追溯：{display(usage.untraceable_reason)}
                          </span>
                        )}
                      </div>
                      {usage.movements.length ? (
                        usage.movements.map((movement) => (
                          <div
                            key={movement.movement_id}
                            className="mt-1 rounded bg-slate-50 p-2 text-xs text-slate-600"
                          >
                            出库流水 {display(movement.movement_document_code)}｜数量{" "}
                            {display(movement.quantity)}｜已分配 {display(movement.linked_quantity)}｜
                            {display(movement.allocation_status)}
                            {movement.sources.length ? (
                              movement.sources.map((source) => (
                                <div key={source.allocation_id} className="mt-1 pl-2">
                                  来源分配 {source.allocation_id}｜分配数量{" "}
                                  {display(source.allocated_quantity)}｜入库流水{" "}
                                  {source.inbound_movement_id}｜入库单 {source.receipt_id}｜
                                  {source.order_code
                                    ? `采购订单 ${source.order_code}`
                                    : "采购来源不可追溯"}
                                </div>
                              ))
                            ) : (
                              <div className="mt-1 pl-2 text-xs text-slate-500">
                                该出库流水暂无来源分配
                              </div>
                            )}
                          </div>
                        ))
                      ) : (
                        <div className="mt-1 pl-2 text-xs text-slate-500">
                          该使用记录暂无出库流水关联
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-600">
              材料成本归集记录与冲正历史
            </p>
            <div className="mt-2 space-y-2">
              {allocations.length ? (
                allocations.map((row) => (
                  <div key={row.record_id} className="rounded-md border border-slate-200 p-3">
                    <div className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
                      <span className="font-medium">
                        {display(row.material_code)} {display(row.material_name)}
                      </span>
                      <span className="text-xs text-slate-500">
                        日志 {row.log_no}｜{dateValue(row.log_date)}
                      </span>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                        {materialStatusLabel(row)}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      归集记录 {row.record_id}｜归集数量 {display(row.quantity)}
                      {row.unit}｜单价 {display(row.unit_price)}｜税率 {display(row.tax_rate)}｜
                      金额 {row.amount === "0" || !row.price_source ? "金额不可核实" : row.amount}｜
                      价格来源 {display(row.price_source)}｜冲正数量 {display(row.reversed_quantity)}
                      ｜冲正金额 {display(row.reversed_amount)}｜剩余有效数量{" "}
                      {display(row.remaining_quantity)}｜剩余有效金额 {display(row.remaining_amount)}
                    </p>
                    {row.reversals.length ? (
                      <div className="mt-1 rounded bg-slate-50 p-2 text-xs text-slate-600">
                        {row.reversals.map((reversal) => (
                          <div key={reversal.reversal_id}>
                            冲正 {reversal.reversal_id}｜数量 {display(reversal.quantity)}｜金额{" "}
                            {display(reversal.amount)}｜原因 {display(reversal.reason)}
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ))
              ) : (
                <Empty text="关联 WBS 任务暂无材料成本归集记录" />
              )}
            </div>
          </div>
          <p className="text-xs text-slate-500">
            材料消耗数量不作为工程量或完成率依据；登记使用、库存出库、已核实来源与已归集数量口径不同
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无材料实际消耗证据" />
      )}
    </>
  );
}

function equipmentProfileStatusLabel(row: ScheduleExecutionEvidenceEquipmentRecord): string {
  if (row.profile_status === "linked") return "已关联设备档案";
  if (row.profile_status === "unavailable") return "设备档案暂不可查询";
  return "未关联设备档案";
}

function laborOrgStatusLabel(status: string, kind: "company" | "team"): string {
  const name = kind === "company" ? "劳务公司" : "劳务班组";
  if (status === "linked") return `已关联${name}档案`;
  if (status === "unavailable") return `${name}档案暂不可查询`;
  return `未关联${name}档案`;
}

function LaborEvidenceSection({ result }: { result: ScheduleExecutionEvidence }) {
  const records = result.labor_records ?? [];
  const groups: { log: ScheduleExecutionEvidenceLaborRecord; items: ScheduleExecutionEvidenceLaborRecord[] }[] = [];
  for (const record of records) {
    const group = groups.find((item) => item.log.site_log_id === record.site_log_id);
    if (group) {
      group.items.push(record);
    } else {
      groups.push({ log: record, items: [record] });
    }
  }
  return (
    <>
      <h4 className="text-sm font-medium text-slate-700">劳务实际投入证据</h4>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="关联施工日志数量" value={result.labor_log_count} />
        <Metric label="劳务投入记录数量" value={result.labor_record_count} />
        <Metric label="涉及劳务公司数量" value={result.labor_company_count} />
        <Metric label="涉及班组数量" value={result.labor_team_count} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="涉及工种数量" value={result.labor_trade_count} />
        <Metric label="出勤人数合计" value={result.labor_total_attendance_count} />
        <Metric label="在岗人数合计" value={result.labor_total_working_count} />
        <Metric label="缺勤人数合计" value={result.labor_total_absence_count} />
      </div>
      <p className="text-xs text-slate-500">{result.labor_traceability}</p>
      {records.length ? (
        <div className="space-y-3">
          {groups.map((group) => (
            <div key={group.log.site_log_id} className="rounded-md border border-slate-200 p-3">
              <div className="text-sm text-slate-700">
                <span className="font-medium">{group.log.log_no}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {dateValue(group.log.log_date)}｜{display(group.log.log_title)}
                </span>
              </div>
              {group.items.map((row) => (
                <div key={row.usage_record_id} className="mt-2 pl-2 text-xs text-slate-600">
                  <div>
                    投入记录 {row.usage_record_id}｜劳务公司 {display(row.labor_company)}｜班组{" "}
                    {display(row.team)}｜工种 {display(row.trade)}
                  </div>
                  <div className="mt-1">
                    出勤人数 {row.attendance_count}｜在岗人数 {row.working_count}｜缺勤人数{" "}
                    {row.absence_count}｜工作内容 {display(row.work_content)}｜备注{" "}
                    {display(row.remark)}
                  </div>
                  <div className="mt-1">
                    {row.company_profile_status === "linked" && row.company_profile ? (
                      <span className="text-emerald-600">
                        {laborOrgStatusLabel(row.company_profile_status, "company")}｜档案{" "}
                        {display(row.company_profile.code)}｜{display(row.company_profile.name)}｜
                        资质 {display(row.company_profile.qualification_level)}｜状态{" "}
                        {display(row.company_profile.status)}
                      </span>
                    ) : (
                      <span className="text-amber-600">
                        {laborOrgStatusLabel(row.company_profile_status, "company")}：
                        {display(row.company_unavailable_reason)}
                      </span>
                    )}
                  </div>
                  <div className="mt-1">
                    {row.team_profile_status === "linked" && row.team_profile ? (
                      <span className="text-emerald-600">
                        {laborOrgStatusLabel(row.team_profile_status, "team")}｜档案{" "}
                        {display(row.team_profile.code)}｜{display(row.team_profile.name)}｜班组长{" "}
                        {display(row.team_profile.leader)}｜作业区域{" "}
                        {display(row.team_profile.work_area)}｜状态{" "}
                        {display(row.team_profile.status)}
                      </span>
                    ) : (
                      <span className="text-amber-600">
                        {laborOrgStatusLabel(row.team_profile_status, "team")}：
                        {display(row.team_unavailable_reason)}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ))}
          <p className="text-xs text-slate-500">
            施工日志人数仅为现场记录，不作为正式考勤、工资结算人数或人工费依据
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无劳务实际投入证据" />
      )}
    </>
  );
}

function EquipmentEvidenceSection({ result }: { result: ScheduleExecutionEvidence }) {
  const records = result.equipment_records ?? [];
  const groups: { log: ScheduleExecutionEvidenceEquipmentRecord; items: ScheduleExecutionEvidenceEquipmentRecord[] }[] = [];
  for (const record of records) {
    const group = groups.find((item) => item.log.site_log_id === record.site_log_id);
    if (group) {
      group.items.push(record);
    } else {
      groups.push({ log: record, items: [record] });
    }
  }
  return (
    <>
      <h4 className="text-sm font-medium text-slate-700">设备实际投入证据</h4>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="关联施工日志数量" value={result.equipment_log_count} />
        <Metric label="设备投入记录数量" value={result.equipment_record_count} />
        <Metric label="涉及设备数量" value={result.equipment_count} />
        <Metric label="已关联设备档案数量" value={result.equipment_linked_profile_count} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="未关联设备档案数量" value={result.equipment_unlinked_profile_count} />
        <Metric label="设备档案不可查询数量" value={result.equipment_unavailable_profile_count} />
        <Metric label="使用台班合计" value={result.equipment_total_machine_shift} />
        <Metric label="使用时长合计" value={result.equipment_total_usage_hours} />
      </div>
      <p className="text-xs text-slate-500">{result.equipment_traceability}</p>
      {records.length ? (
        <div className="space-y-3">
          {groups.map((group) => (
            <div key={group.log.site_log_id} className="rounded-md border border-slate-200 p-3">
              <div className="text-sm text-slate-700">
                <span className="font-medium">{group.log.log_no}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {dateValue(group.log.log_date)}｜{display(group.log.log_title)}
                </span>
              </div>
              {group.items.map((row) => (
                <div key={row.usage_record_id} className="mt-2 pl-2 text-xs text-slate-600">
                  <div>
                    投入记录 {row.usage_record_id}｜设备编号 {display(row.equipment_no)}｜设备名称{" "}
                    {display(row.equipment_name)}｜使用地点 {display(row.usage_location)}
                  </div>
                  <div className="mt-1">
                    使用台班 {display(row.machine_shift)}｜使用时长 {display(row.usage_hours)}｜工作状态{" "}
                    {display(row.work_status)}｜故障状态 {display(row.fault_status)}｜备注{" "}
                    {display(row.remark)}
                  </div>
                  <div className="mt-1">
                    {row.profile_status === "linked" && row.profile ? (
                      <span className="text-emerald-600">
                        {equipmentProfileStatusLabel(row)}｜档案 {display(row.profile.code)}｜
                        {display(row.profile.name)}｜类别 {display(row.profile.category)}｜状态{" "}
                        {display(row.profile.status)}
                      </span>
                    ) : (
                      <span className="text-amber-600">
                        {equipmentProfileStatusLabel(row)}：{display(row.profile_unavailable_reason)}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ))}
          <p className="text-xs text-slate-500">
            设备投入记录仅作为现场执行证据，不作为工程量、完成率或费用依据
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无设备实际投入证据" />
      )}
    </>
  );
}

// 安全检查与隐患整改标签：仅如实翻译原始业务状态，不转成安全合格结论
const SAFETY_INSPECTION_TYPE_LABELS: Record<string, string> = {
  daily: "日常检查",
  special: "专项检查",
  comprehensive: "综合检查",
  pre_holiday: "节前检查",
  resume: "复工检查",
};

const SAFETY_INSPECTION_RESULT_LABELS: Record<string, string> = {
  qualified: "检查结论：合格（检查记录原始结论）",
  unqualified: "检查结论：不合格（检查记录原始结论）",
};

const SAFETY_ISSUE_STATUS_LABELS: Record<string, string> = {
  pending_rectification: "待整改",
  rectifying: "整改中",
  pending_review: "待复查",
  closed: "已关闭",
  escalated: "已升级",
};

const SAFETY_RECTIFICATION_STATUS_LABELS: Record<string, string> = {
  pending: "整改待开始",
  processing: "整改进行中",
  submitted: "已提交整改结果（待复查）",
  returned: "复查退回整改",
  overdue: "整改逾期",
  passed: "复查通过",
  failed: "复查未通过",
};

const SAFETY_SEVERITY_LABELS: Record<string, string> = {
  minor: "一般隐患",
  major: "较大隐患",
  critical: "重大隐患",
};

const SAFETY_ISSUE_TYPE_LABELS: Record<string, string> = {
  fall: "高处坠落",
  collapse: "坍塌",
  lifting: "起重吊装",
  electric: "临时用电",
  fire: "消防安全",
  protection: "防护设施",
  document: "资料管理",
  other: "其他",
};

const SAFETY_REVIEW_RESULT_LABELS: Record<string, string> = {
  passed: "复查通过",
  failed: "复查未通过",
};

function safetyInspectionStatusLabel(row: ScheduleExecutionEvidenceSafetyInspection): string {
  if (row.result === "unqualified") return "检查结论不合格";
  return "检查结论合格";
}

function safetyIssueLoopStatus(row: ScheduleExecutionEvidenceSafetyIssue): string {
  // 只有复查通过的隐患才显示已闭环；提交整改或检查通过都不视为闭环
  if (row.closed_by_review) return "已复查闭环";
  if (row.status === "closed") return "隐患已关闭（未找到复查通过记录）";
  return "未闭环";
}

function SafetyEvidenceSection({ result }: { result: ScheduleExecutionEvidence }) {
  const inspections = result.safety_inspections ?? [];
  const issues = result.safety_issues ?? [];
  return (
    <>
      <h4 className="text-sm font-medium text-slate-700">安全检查与隐患整改证据</h4>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="安全检查记录数量" value={result.safety_inspection_count} />
        <Metric label="不合格检查记录数量" value={result.safety_unqualified_inspection_count} />
        <Metric label="安全隐患数量" value={result.safety_issue_count} />
        <Metric label="未闭环隐患数量" value={result.safety_open_issue_count} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="整改任务数量" value={result.safety_rectification_count} />
        <Metric label="已提交待复查整改数量" value={result.safety_submitted_rectification_count} />
        <Metric label="复查记录数量" value={result.safety_review_count} />
        <Metric label="复查通过数量" value={result.safety_passed_review_count} />
      </div>
      <p className="text-xs text-slate-500">{result.safety_traceability}</p>
      <h5 className="text-sm text-slate-700">安全检查摘要</h5>
      {inspections.length ? (
        <div className="space-y-2">
          {inspections.map((row) => (
            <div key={row.inspection_id} className="rounded-md border border-slate-200 p-3 text-xs text-slate-600">
              <div className="text-sm text-slate-700">
                <span className="font-medium">{row.inspection_code}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {display(row.inspected_at ? row.inspected_at.slice(0, 10) : "")}｜
                  {labelOf(SAFETY_INSPECTION_TYPE_LABELS, row.inspection_type)}｜{display(row.title)}
                </span>
              </div>
              <div className="mt-1">
                检查人员 {display(row.inspector)}｜检查区域 {display(row.area)}｜检查地点{" "}
                {display(row.location)}
              </div>
              <div className="mt-1">检查内容 {display(row.content)}</div>
              <div className="mt-1">
                检查项 {row.item_count} 项｜不合格项 {row.unqualified_item_count} 项｜检查结论{" "}
                {labelOf(SAFETY_INSPECTION_RESULT_LABELS, row.result)}｜记录状态{" "}
                {safetyInspectionStatusLabel(row)}｜关联隐患 {row.issue_count} 条｜来源记录{" "}
                {row.inspection_id}
              </div>
            </div>
          ))}
          <p className="text-xs text-slate-500">
            检查结论为安全检查记录原始结论，检查通过不代表隐患已整改
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无安全检查记录" />
      )}
      <h5 className="text-sm text-slate-700">安全隐患清单</h5>
      {issues.length ? (
        <div className="space-y-3">
          {issues.map((issue) => (
            <div key={issue.issue_id} className="rounded-md border border-slate-200 p-3 text-xs text-slate-600">
              <div className="text-sm text-slate-700">
                <span className="font-medium">{issue.issue_code}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {display(issue.title)}｜{labelOf(SAFETY_SEVERITY_LABELS, issue.severity)}｜
                  {labelOf(SAFETY_ISSUE_TYPE_LABELS, issue.issue_type)}
                </span>
              </div>
              <div className="mt-1">
                隐患描述 {display(issue.description)}｜隐患地点 {display(issue.location)}｜发现日期{" "}
                {dateValue(issue.discovered_at)}｜整改期限 {dateValue(issue.rectification_deadline)}
              </div>
              <div className="mt-1">
                责任单位 {display(issue.responsible_unit)}｜责任人{" "}
                {display(issue.responsible_person)}｜整改状态{" "}
                {labelOf(SAFETY_ISSUE_STATUS_LABELS, issue.status)}｜闭环状态{" "}
                <span className={issue.closed_by_review ? "text-emerald-600" : "text-amber-600"}>
                  {safetyIssueLoopStatus(issue)}
                </span>
              </div>
              <div className="mt-1">
                来源记录 {issue.issue_id}
                {issue.inspection_code ? `｜来源安全检查 ${issue.inspection_code}` : ""}
              </div>
              <div className="mt-2 pl-2">
                <div className="text-slate-700">整改记录 {issue.rectifications.length} 条</div>
                {issue.rectifications.length ? (
                  issue.rectifications.map((row) => (
                    <div key={row.rectification_id} className="mt-1 border-l-2 border-slate-200 pl-2">
                      <div>
                        {row.rectification_code}｜整改责任单位 {display(row.responsible_unit)}｜责任人{" "}
                        {display(row.responsible_person)}｜整改期限 {dateValue(row.deadline)}
                      </div>
                      <div className="mt-1">整改要求 {display(row.requirement)}｜整改措施 {display(row.measures)}</div>
                      <div className="mt-1">
                        整改状态 {labelOf(SAFETY_RECTIFICATION_STATUS_LABELS, row.status)}｜完成时间{" "}
                        {row.completed_at ? changedAtValue(row.completed_at) : "—"}
                      </div>
                      {row.completion_description || row.completion_result ? (
                        <div className="mt-1">
                          整改完成说明 {display(row.completion_description)}｜整改完成结果{" "}
                          {display(row.completion_result)}
                        </div>
                      ) : null}
                      {row.returned_count ? (
                        <div className="mt-1 text-amber-600">
                          已退回 {row.returned_count} 次｜退回原因 {display(row.return_reason)}
                        </div>
                      ) : null}
                    </div>
                  ))
                ) : (
                  <div className="mt-1 text-slate-500">暂无整改记录</div>
                )}
              </div>
              <div className="mt-2 pl-2">
                <div className="text-slate-700">复查记录 {issue.reviews.length} 条</div>
                {issue.reviews.length ? (
                  issue.reviews.map((row) => (
                    <div key={row.review_id} className="mt-1 border-l-2 border-slate-200 pl-2">
                      <span className={row.result === "passed" ? "text-emerald-600" : "text-amber-600"}>
                        {row.review_code}｜{labelOf(SAFETY_REVIEW_RESULT_LABELS, row.result)}
                      </span>
                      ｜复查人 {display(row.reviewer)}｜复查日期 {dateValue(row.reviewed_at)}｜复查意见{" "}
                      {display(row.opinion)}｜来源复查记录 {row.review_id}
                    </div>
                  ))
                ) : (
                  <div className="mt-1 text-slate-500">暂无复查记录</div>
                )}
              </div>
            </div>
          ))}
          <p className="text-xs text-slate-500">
            安全检查与隐患整改仅作证据追溯，未完成整改或未复查通过的隐患不视为已闭环；缺少记录不作为安全合格依据
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无安全隐患记录" />
      )}
    </>
  );
}

const SUBCONTRACT_MEASUREMENT_STATUS_LABELS: Record<string, string> = {
  submitted: "已申报（处理中）",
  reviewed: "已审核（处理中）",
  approved: "已批准（处理中）",
  confirmed: "已确认计量",
  returned: "已退回",
  rejected: "已拒绝",
  voided: "已作废",
};

function subcontractMeasurementStatus(row: ScheduleExecutionEvidenceSubcontractMeasurement): string {
  return labelOf(SUBCONTRACT_MEASUREMENT_STATUS_LABELS, row.status);
}

function subcontractMeasurementConfirmedLabel(row: ScheduleExecutionEvidenceSubcontractMeasurement): string {
  // 只有 confirmed 状态的确认工程量与确认金额才是已确认计量数据
  return row.is_confirmed && row.status === "confirmed" ? "已确认计量" : "非已确认计量";
}

function SubcontractEvidenceSection({ result }: { result: ScheduleExecutionEvidence }) {
  const rows = result.subcontract_measurements ?? [];
  return (
    <>
      <h4 className="text-sm font-medium text-slate-700">分包计量记录</h4>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="分包计量记录数量" value={result.subcontract_measurement_count} />
        <Metric label="已确认计量数量" value={result.subcontract_confirmed_measurement_count} />
        <Metric label="处理中计量数量" value={result.subcontract_pending_measurement_count} />
        <Metric label="更正记录数量" value={result.subcontract_correction_count} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="已退回计量数量" value={result.subcontract_returned_measurement_count} />
        <Metric label="已拒绝计量数量" value={result.subcontract_rejected_measurement_count} />
        <Metric label="已作废计量数量" value={result.subcontract_voided_measurement_count} />
      </div>
      <p className="text-xs text-slate-500">{result.subcontract_traceability}</p>
      {rows.length ? (
        <div className="space-y-2">
          {rows.map((row) => (
            <div
              key={row.measurement_id}
              className="rounded-md border border-slate-200 p-3 text-xs text-slate-600"
            >
              <div className="text-sm text-slate-700">
                <span className="font-medium">{row.measurement_code}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {display(row.contract_code)}｜{display(row.contract_name)}｜
                  {display(row.party_name)}
                </span>
                <span
                  className={
                    "ml-2 " + (row.is_confirmed ? "text-emerald-600" : "text-amber-600")
                  }
                >
                  {subcontractMeasurementConfirmedLabel(row)}｜{subcontractMeasurementStatus(row)}
                </span>
              </div>
              <div className="mt-1">
                清单 {display(row.item_code)}｜{display(row.item_name)}｜计量单位 {display(row.unit)}｜
                申报期间 {display(row.period)}｜申报日期 {dateValue(row.declared_date)}
              </div>
              <div className="mt-1">
                申报工程量 {display(row.declared_quantity)}｜审核工程量{" "}
                {display(row.reviewed_quantity)}｜确认工程量{" "}
                {row.is_confirmed ? display(row.confirmed_quantity) : "未确认"}｜确认金额{" "}
                {row.is_confirmed ? display(row.confirmed_amount) : "未确认"}
              </div>
              <div className="mt-1">
                当前状态 {subcontractMeasurementStatus(row)}｜WBS 任务 {display(row.wbs_task_id)}｜
                来源计量记录 {row.measurement_id}｜创建时间 {changedAtValue(row.created_at)}
              </div>
              {row.correction_of ? (
                <div className="mt-1 text-amber-600">
                  更正记录｜更正来源 {row.correction_of_code || row.correction_of}（
                  {row.correction_of}）
                </div>
              ) : null}
            </div>
          ))}
          <p className="text-xs text-slate-500">
            分包计量记录仅作现场计量履约证据，只有已确认计量的确认工程量与确认金额视为已确认数据；
            更正记录与原记录分别展示，不重复累计，计量数量不转换为计划任务实际进度
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无分包计量记录" />
      )}
    </>
  );
}

function TestingEvidenceSection({ result }: { result: ScheduleExecutionEvidence }) {
  const plans = result.testing_plans ?? [];
  return (
    <>
      <h4 className="text-sm font-medium text-slate-700">工程试验检测证据</h4>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="检测计划数量" value={result.testing_plan_count} />
        <Metric label="取样记录数量" value={result.testing_sample_count} />
        <Metric label="送检委托数量" value={result.testing_order_count} />
        <Metric label="检测报告数量" value={result.testing_report_count} />
      </div>
      <p className="text-xs text-slate-500">{result.testing_traceability}</p>
      {plans.length ? (
        <div className="space-y-3">
          {plans.map((plan) => (
            <div key={plan.plan_id} className="rounded-md border border-slate-200 p-3">
              <div className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
                <span className="font-medium">{plan.plan_no}</span>
                <span className="text-slate-500">{plan.test_category}</span>
                <span>{plan.test_item}</span>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                  {labelOf(TESTING_PLAN_STATUS_LABELS, plan.status)}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                材料：{display(plan.material_name)}；构件：{display(plan.component)}；部位：
                {display(plan.location)}；计划取样：{dateValue(plan.planned_sample_date)}；
                计划送检：{dateValue(plan.planned_submit_date)}
              </p>
              {plan.samples.length ? (
                <div className="mt-2 space-y-2">
                  {plan.samples.map((sample) => (
                    <div key={sample.sample_id} className="space-y-2 pl-2">
                      <div className="text-xs text-slate-600">
                        <span className="font-medium">取样 {sample.sample_no}</span>
                        （{labelOf(TESTING_SAMPLE_STATUS_LABELS, sample.status)}）｜
                        {sample.sample_name}｜规格 {display(sample.specification)}｜批号{" "}
                        {display(sample.batch_no)}｜数量 {display(sample.sample_quantity)}
                        {sample.unit}｜取样日期 {dateValue(sample.sample_date)}｜关联施工日志{" "}
                        {display(sample.site_log_id)}
                      </div>
                      {sample.orders.length ? (
                        sample.orders.map((order) => (
                          <div key={order.order_id} className="pl-2 text-xs text-slate-600">
                            <span className="font-medium">送检委托 {order.order_no}</span>
                            （{labelOf(TESTING_ORDER_STATUS_LABELS, order.status)}）｜
                            {order.agency_name}｜委托日期 {dateValue(order.order_date)}｜送检日期{" "}
                            {dateValue(order.submit_date)}｜预计报告{" "}
                            {dateValue(order.expected_report_date)}｜关联样品{" "}
                            {order.sample_ids.join("、") || "—"}
                            {order.reports.length ? (
                              order.reports.map((report) => (
                                <div
                                  key={report.report_id}
                                  className="mt-1 rounded bg-slate-50 p-2 text-xs text-slate-600"
                                >
                                  报告 {report.report_no}｜{report.test_item}｜报告日期{" "}
                                  {dateValue(report.report_date)}｜
                                  {labelOf(TESTING_CONCLUSION_LABELS, report.conclusion)}｜
                                  {labelOf(TESTING_REVIEW_LABELS, report.review_status)}
                                  {report.remark ? `｜备注 ${report.remark}` : ""}
                                  {report.parameters.length ? (
                                    <div className="mt-1">
                                      检测参数：
                                      {report.parameters
                                        .map(
                                          (item) =>
                                            `${item.parameter}=${display(item.result_value)}${
                                              item.unit ? ` ${item.unit}` : ""
                                            }（${labelOf(
                                              TESTING_CONCLUSION_LABELS,
                                              item.conclusion,
                                            )}）`,
                                        )
                                        .join("；")}
                                    </div>
                                  ) : null}
                                </div>
                              ))
                            ) : (
                              <div className="mt-1 text-xs text-slate-500">
                                该委托暂无检测报告
                              </div>
                            )}
                          </div>
                        ))
                      ) : (
                        <div className="pl-2 text-xs text-slate-500">该样品暂无送检委托</div>
                      )}
                      {sample.reports.length ? (
                        <div className="pl-2 text-xs text-slate-500">
                          样品全部检测报告：{sample.reports.map((row) => row.report_no).join("、")}
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-2 text-xs text-slate-500">该检测计划暂无取样记录</div>
              )}
            </div>
          ))}
          <p className="text-xs text-slate-500">
            检测报告为试验检测证据，不等同于项目正式验收结论，也不自动改变任务进度或质量状态
          </p>
        </div>
      ) : (
        <Empty text="关联 WBS 任务暂无工程试验检测记录" />
      )}
    </>
  );
}

export function ExecutionDeviationSection({ projectId, planId, data }: SectionProps) {
  const [state, setState] = useState<DeviationState>({
    phase: "idle",
    projectId,
    planId,
    result: null,
    error: null,
  });
  const [reloadTick, setReloadTick] = useState(0);
  const [typeFilter, setTypeFilter] = useState<string>("全部");
  const [criticalOnly, setCriticalOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [evidenceTask, setEvidenceTask] = useState<{ id: string; label: string } | null>(null);
  const [evidence, setEvidence] = useState<EvidenceState>({
    phase: "idle",
    projectId,
    planId,
    taskId: null,
    taskLabel: "",
    result: null,
    error: null,
  });
  const [evidenceTick, setEvidenceTick] = useState(0);
  const [progressLimit, setProgressLimit] = useState(PROGRESS_LIMIT);

  // 只接受当前项目与计划的响应：切换项目/计划后旧请求迟到也不覆盖新页面状态。
  const currentRef = useRef({ projectId, planId });
  currentRef.current = { projectId, planId };
  // 现场证据的请求代际：项目、计划或任务任一变化都会更换令牌，旧响应一律丢弃。
  const evidenceTokenRef = useRef<string>("");

  const load = useCallback(() => {
    if (!projectId || !planId) {
      setState({ phase: "idle", projectId, planId, result: null, error: null });
      return;
    }
    const target = { projectId, planId };
    setState({ phase: "loading", ...target, result: null, error: null });
    getScheduleExecutionDeviation(projectId, planId)
      .then((response) => {
        if (
          currentRef.current.projectId !== target.projectId ||
          currentRef.current.planId !== target.planId
        ) {
          return;
        }
        setState({ phase: "ready", ...target, result: response.data, error: null });
      })
      .catch((cause: unknown) => {
        if (
          currentRef.current.projectId !== target.projectId ||
          currentRef.current.planId !== target.planId
        ) {
          return;
        }
        setState({ phase: "error", ...target, result: null, error: cause });
      });
  }, [projectId, planId]);

  useEffect(() => {
    setTypeFilter("全部");
    setCriticalOnly(false);
    setSearch("");
    setEvidenceTask(null);
    evidenceTokenRef.current = "";
    setProgressLimit(PROGRESS_LIMIT);
    setState({ phase: "idle", projectId, planId, result: null, error: null });
    load();
  }, [load, projectId, planId, reloadTick]);

  // 现场执行证据：仅在用户选中任务后加载；项目、计划或任务切换时丢弃旧结果。
  useEffect(() => {
    if (!evidenceTask) {
      setEvidence({
        phase: "idle",
        projectId,
        planId,
        taskId: null,
        taskLabel: "",
        result: null,
        error: null,
      });
      return;
    }
    const target = { projectId, planId, taskId: evidenceTask.id, label: evidenceTask.label };
    const token = `${projectId}|${planId}|${target.taskId}|${evidenceTick}`;
    evidenceTokenRef.current = token;
    const isCurrent = () => evidenceTokenRef.current === token;
    setProgressLimit(PROGRESS_LIMIT);
    setEvidence({
      phase: "loading",
      projectId,
      planId,
      taskId: target.taskId,
      taskLabel: target.label,
      result: null,
      error: null,
    });
    getScheduleTaskExecutionEvidence(projectId, planId, target.taskId)
      .then((response) => {
        if (!isCurrent()) return;
        setEvidence({
          phase: "ready",
          projectId,
          planId,
          taskId: target.taskId,
          taskLabel: target.label,
          result: response.data,
          error: null,
        });
      })
      .catch((cause: unknown) => {
        if (!isCurrent()) return;
        setEvidence({
          phase: "error",
          projectId,
          planId,
          taskId: target.taskId,
          taskLabel: target.label,
          result: null,
          error: cause,
        });
      });
  }, [evidenceTask, evidenceTick, projectId, planId]);

  const planOptions = data.plans;
  const plan = planOptions.find((item) => item.id === planId) ?? null;
  const result = state.result;
  const progressRows = evidence.result?.progress_records ?? [];
  const visibleProgress = progressRows.slice(0, progressLimit);

  const filteredTasks = (result?.tasks ?? []).filter((task) => {
    if (typeFilter !== "全部" && !task.deviation_types.includes(typeFilter)) return false;
    if (criticalOnly && !task.is_critical_delay) return false;
    if (!search.trim()) return true;
    const keyword = search.trim().toLowerCase();
    return (
      task.name.toLowerCase().includes(keyword) || task.code.toLowerCase().includes(keyword)
    );
  });

  return (
    <div className="space-y-4">
      <SectionCard
        title="执行偏差分析"
        description={
          plan
            ? `${plan.code} ${plan.name} · ${PLAN_STATUS_LABELS[plan.status] ?? plan.status}`
            : "按项目与计划查看计划执行偏差"
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-slate-600">
              计划：{plan ? `${plan.code} ${plan.name}` : "未选择"}
            </span>
            <button
              type="button"
              className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-50"
              onClick={() => setReloadTick((value) => value + 1)}
            >
              重新分析
            </button>
          </div>
        }
      >
        {state.phase === "loading" ? (
          <p className="text-sm text-slate-500">执行偏差分析加载中…</p>
        ) : state.phase === "error" ? (
          <div className="space-y-2">
            <ErrorText error={state.error} />
            <button
              type="button"
              className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-50"
              onClick={() => setReloadTick((value) => value + 1)}
            >
              重试执行偏差分析
            </button>
          </div>
        ) : !planId ? (
          <Empty text="请先选择施工计划" />
        ) : !result ? (
          <Empty text="暂无执行偏差分析结果" />
        ) : result.applicable === false ? (
          <Empty
            text={result.not_applicable_reason ?? "当前计划状态不适用执行偏差判定"}
          />
        ) : (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Metric label="任务总数" value={result.summary.task_count} />
              <Metric label="未开始" value={result.summary.not_started_task_count} />
              <Metric label="正常执行" value={result.summary.normal_task_count} />
              <Metric
                label="计划滞后"
                value={result.summary.lagged_task_count}
                help="同一任务多个偏差只计一次"
              />
              <Metric
                label="逾期未完成"
                value={result.summary.overdue_unfinished_task_count}
              />
              <Metric label="逾期完成" value={result.summary.late_completion_task_count} />
              <Metric
                label="关键线路滞后"
                value={result.summary.critical_delay_task_count}
                help="关键线路任务存在滞后事实"
              />
              <Metric
                label="数据不足"
                value={result.summary.data_insufficient_task_count}
              />
              <Metric label="计划完成率" value={percentValue(result.summary.planned_percent)} />
              <Metric label="实际完成率" value={percentValue(result.summary.actual_percent)} />
              <Metric
                label="进度差值"
                value={percentValue(result.summary.progress_variance)}
              />
              <Metric label="分析基准日期" value={dateValue(result.as_of)} />
            </div>
            <p className="text-xs text-slate-500">{result.detail_rule}</p>
          </div>
        )}
      </SectionCard>

      {result && result.applicable ? (
        <>
          <SectionCard title="偏差类型统计" description="按任务去重统计各类偏差数量">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {Object.entries(DEVIATION_TYPE_LABELS).map(([key, label]) => (
                <Metric key={key} label={label} value={result.deviation_counts[key] ?? 0} />
              ))}
            </div>
          </SectionCard>

          <SectionCard
            title="任务偏差明细"
            description={`共 ${filteredTasks.length} 条，来自后端判定，滞后天数为自然日`}
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="偏差类型筛选"
                  className="rounded-md border border-slate-300 px-2 py-1 text-sm"
                  value={typeFilter}
                  onChange={(event) => setTypeFilter(event.target.value)}
                >
                  {DEVIATION_FILTERS.map((item) => (
                    <option key={item} value={item}>
                      {item === "全部" ? "全部偏差类型" : (DEVIATION_TYPE_LABELS[item] ?? item)}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="关键线路筛选"
                  className="rounded-md border border-slate-300 px-2 py-1 text-sm"
                  value={criticalOnly ? CRITICAL_FILTERS[1] : CRITICAL_FILTERS[0]}
                  onChange={(event) => setCriticalOnly(event.target.value === CRITICAL_FILTERS[1])}
                >
                  {CRITICAL_FILTERS.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
                <input
                  aria-label="搜索任务名称或编码"
                  className="rounded-md border border-slate-300 px-2 py-1 text-sm"
                  placeholder="搜索任务名称或编码"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </div>
            }
          >
            {filteredTasks.length ? (
              <TextTable
                headers={[
                  "任务",
                  "状态",
                  "计划起止",
                  "实际起止",
                  "计划%",
                  "实际%",
                  "进度差值",
                  "偏差类型",
                  "滞后天数",
                  "关键线路",
                  "判定依据",
                  "数据不足",
                ]}
                rows={filteredTasks.map((task) => [
                  <span key={task.task_id} className="flex flex-col gap-1">
                    <span>
                      {task.code} {task.name}
                    </span>
                    <button
                      type="button"
                      className="w-fit rounded-md border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-50"
                      aria-label={`查看 ${task.code} 现场执行证据`}
                      onClick={() =>
                        setEvidenceTask({ id: task.task_id, label: `${task.code} ${task.name}` })
                      }
                    >
                      查看现场执行证据
                    </button>
                  </span>,
                  STATUS_LABELS[task.status] ?? task.status,
                  `${dateValue(task.planned_start_date)} ~ ${dateValue(task.planned_end_date)}`,
                  `${dateValue(task.actual_start_date)} ~ ${dateValue(task.actual_end_date)}`,
                  percentValue(task.planned_percent),
                  percentValue(task.actual_percent),
                  percentValue(task.progress_variance),
                  task.deviation_types.length
                    ? task.deviation_types
                        .map((item) => DEVIATION_TYPE_LABELS[item] ?? item)
                        .join("、")
                    : "无偏差",
                  lagValue(task),
                  task.is_critical_delay ? "关键线路滞后" : display(task.is_critical),
                  task.basis.length ? task.basis.join("；") : "—",
                  task.is_data_insufficient
                    ? task.data_insufficient_reasons.join("；")
                    : "—",
                ])}
              />
            ) : (
              <Empty text="当前筛选条件下没有任务偏差" />
            )}
          </SectionCard>

          <SectionCard
            title="现场执行证据"
            description="按计划任务关联的 WBS 任务查询施工日志，仅作现场记录追溯，不代表任务已开工或已完成"
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm text-slate-600">
                  任务：{evidenceTask ? evidenceTask.label : "未选择"}
                </span>
                {evidenceTask ? (
                  <>
                    <button
                      type="button"
                      className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-50"
                      onClick={() => setEvidenceTick((value) => value + 1)}
                    >
                      重新查询
                    </button>
                    <button
                      type="button"
                      className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-50"
                      onClick={() => setEvidenceTask(null)}
                    >
                      关闭
                    </button>
                  </>
                ) : null}
              </div>
            }
          >
            {!evidenceTask ? (
              <Empty text="在任务偏差明细中点击“查看现场执行证据”查看关联施工日志" />
            ) : evidence.phase === "loading" ? (
              <p className="text-sm text-slate-500">现场执行证据加载中…</p>
            ) : evidence.phase === "error" ? (
              <div className="space-y-2">
                <ErrorText error={evidence.error} />
                <button
                  type="button"
                  className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-50"
                  onClick={() => setEvidenceTick((value) => value + 1)}
                >
                  重试查询现场执行证据
                </button>
              </div>
            ) : evidence.phase !== "ready" || !evidence.result ? (
              <Empty text="暂无现场执行证据结果" />
            ) : (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Metric label="任务编码" value={evidence.result.task_code} />
                  <Metric label="任务名称" value={evidence.result.task_name} />
                  <Metric
                    label="WBS 任务"
                    value={`${evidence.result.wbs_task_code} ${evidence.result.wbs_task_name}`}
                  />
                  <Metric label="施工日志数量" value={evidence.result.log_count} />
                  <Metric
                    label="进度填报历史"
                    value={evidence.result.progress_record_count}
                  />
                </div>
                <p className="text-xs text-slate-500">{evidence.result.traceability}</p>
                <p className="text-xs text-slate-500">{evidence.result.detail_rule}</p>
                <h4 className="text-sm font-medium text-slate-700">施工日志证据</h4>
                {evidence.result.logs.length ? (
                  <TextTable
                    headers={["日志编号", "施工日期", "标题", "内容", "记录人", "地点", "状态"]}
                    rows={evidence.result.logs.map((log) => [
                      log.log_no,
                      dateValue(log.log_date),
                      log.title,
                      log.overview || "—",
                      log.recorder ?? "—",
                      log.construction_location,
                      log.status,
                    ])}
                  />
                ) : (
                  <Empty text="关联 WBS 任务暂无施工日志记录" />
                )}
                <h4 className="text-sm font-medium text-slate-700">WBS 进度填报历史</h4>
                <p className="text-xs text-slate-500">{evidence.result.progress_traceability}</p>
                {progressRows.length ? (
                  <div className="space-y-2">
                    <TextTable
                      headers={[
                        "填报时间",
                        "调整前完成率",
                        "调整后完成率",
                        "调整前状态",
                        "调整后状态",
                        "实际开始（前 → 后）",
                        "实际完成（前 → 后）",
                        "填报说明",
                        "关联证据",
                      ]}
                      rows={visibleProgress.map((record) => [
                        changedAtValue(record.changed_at),
                        percentValue(record.before_percent),
                        percentValue(record.after_percent),
                        record.before_status,
                        record.after_status,
                        `${dateValue(record.before_actual_start)} → ${dateValue(record.after_actual_start)}`,
                        `${dateValue(record.before_actual_end)} → ${dateValue(record.after_actual_end)}`,
                        record.note || "—",
                        evidenceLinks(record),
                      ])}
                    />
                    {progressRows.length > PROGRESS_LIMIT ? (
                      <div className="flex items-center gap-2 text-sm text-slate-600">
                        <span>
                          共 {progressRows.length} 条，当前显示前 {visibleProgress.length} 条
                        </span>
                        {visibleProgress.length < progressRows.length ? (
                          <button
                            type="button"
                            className="rounded-md border border-slate-300 px-3 py-1 text-sm hover:bg-slate-50"
                            onClick={() => setProgressLimit((value) => value + PROGRESS_LIMIT)}
                          >
                            显示更多
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <Empty text="关联 WBS 任务暂无进度填报历史" />
                )}
                <TestingEvidenceSection result={evidence.result} />
                <MaterialEvidenceSection result={evidence.result} />
                <EquipmentEvidenceSection result={evidence.result} />
                <LaborEvidenceSection result={evidence.result} />
                <SafetyEvidenceSection result={evidence.result} />
                <SubcontractEvidenceSection result={evidence.result} />
              </div>
            )}
          </SectionCard>
        </>
      ) : null}
    </div>
  );
}
