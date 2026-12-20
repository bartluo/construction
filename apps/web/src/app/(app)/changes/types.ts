/** 工程变更与现场签证工作台：分区定义、聚合数据模型与表单取值辅助。 */

import type {
  AssessmentRecord,
  ChangeRecord,
  ChangeWarning,
  CostLinkRecord,
  CostRecord,
  ImpactRecord,
  ImplementationRecord,
  QuantityRecord,
  StatusEvent,
  VisitRecord,
} from "@/lib/change-api";

export const CHANGE_SECTIONS = [
  "变更总览",
  "变更申请",
  "技术评估",
  "变更审批",
  "现场签证",
  "现场核实",
  "工程量确认",
  "费用测算",
  "进度影响",
  "变更实施",
  "关联资料与归档",
  "统计与预警",
] as const;

export type ChangeSectionName = (typeof CHANGE_SECTIONS)[number];

export interface ChangeData {
  changes: ChangeRecord[];
  visits: VisitRecord[];
  assessments: AssessmentRecord[];
  quantities: QuantityRecord[];
  costs: CostRecord[];
  impacts: ImpactRecord[];
  implementations: ImplementationRecord[];
  events: StatusEvent[];
  costLinks: CostLinkRecord[];
  warnings: ChangeWarning[];
}

export const emptyChangeData: ChangeData = {
  changes: [],
  visits: [],
  assessments: [],
  quantities: [],
  costs: [],
  impacts: [],
  implementations: [],
  events: [],
  costLinks: [],
  warnings: [],
};

/** 写操作包装：返回 false 表示被拒绝或失败，表单据此决定是否收起。 */
export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface SectionProps {
  projectId: string;
  data: ChangeData;
  saving: boolean;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  run: RunAction;
  /** 深链定位的工程变更：详情关联资料区优先展示该变更，目标不存在时明确提示。 */
  focusChangeId?: string;
}

const LABELS: Record<string, string> = {
  design: "设计变更",
  technical: "技术变更",
  scope: "工程范围变更",
  material: "材料替代",
  process: "工艺变更",
  condition: "施工条件变化",
  owner: "业主指令",
  other: "其他",
  draft: "草稿",
  submitted: "已提交",
  reviewing: "审核中",
  verified: "已核实",
  reviewed: "已审核",
  approved: "已批准",
  rejected: "已退回",
  withdrawn: "已撤回",
  implemented: "已实施",
  archived: "已归档",
  estimated: "已测算",
  confirmed: "已确认",
  low: "低",
  normal: "一般",
  medium: "中",
  high: "高",
  urgent: "紧急",
  construction: "施工组织影响",
  quality: "质量影响",
  safety: "安全影响",
  progress: "进度影响",
  cost: "成本影响",
  contract: "合同影响",
  delay: "工期延误",
  site_condition: "现场条件变化",
  owner_instruction: "业主指令",
  design_gap: "设计缺漏",
  third_party: "第三方原因",
  in_progress: "实施中",
  completed: "已完成",
  pending: "待处理",
};

export function labelOf(value: string | null | undefined): string {
  if (!value) return "—";
  return LABELS[value] ?? value;
}

export function today(): string {
  return new Date().toISOString().slice(0, 10);
}

export function text(values: Record<string, unknown>, key: string): string {
  const raw = values[key];
  return raw === undefined || raw === null ? "" : String(raw).trim();
}

export function optionalText(values: Record<string, unknown>, key: string): string | null {
  const value = text(values, key);
  return value === "" ? null : value;
}

/** 草稿与退回、撤回状态允许修改原始申请；其余状态锁定，只能通过状态机动作推进。 */
export function isChangeEditable(record: ChangeRecord): boolean {
  return ["draft", "rejected", "withdrawn"].includes(record.status);
}

export function isVisitEditable(record: VisitRecord): boolean {
  return ["draft", "rejected", "withdrawn"].includes(record.status);
}

export function isArchived(status: string): boolean {
  return status === "archived";
}
