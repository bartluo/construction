/** 设备工作区共享的数据容器、枚举标签、格式化与展示组件（不含 JSX）。 */

import type {
  Equipment,
  EquipmentArchive,
  EquipmentCategory,
  EquipmentCheck,
  EquipmentCheckPlan,
  EquipmentCost,
  EquipmentEntry,
  EquipmentExit,
  EquipmentFault,
  EquipmentMaintenance,
  EquipmentOverview,
  EquipmentRepair,
  EquipmentStatistics,
  EquipmentTransfer,
  EquipmentUsage,
  EquipmentWarning,
  WbsTask,
} from "@/lib/api-client";
import type { StatusTone } from "@/components/ui/status-badge";

export type { EquipmentArchive, EquipmentWarning };

export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface EquipmentData {
  overview: EquipmentOverview | null;
  statistics: EquipmentStatistics | null;
  warnings: EquipmentWarning[];
  categories: EquipmentCategory[];
  equipment: Equipment[];
  entries: EquipmentEntry[];
  usages: EquipmentUsage[];
  checks: EquipmentCheck[];
  checkPlans: EquipmentCheckPlan[];
  maintenances: EquipmentMaintenance[];
  faults: EquipmentFault[];
  repairs: EquipmentRepair[];
  transfers: EquipmentTransfer[];
  exits: EquipmentExit[];
  costs: EquipmentCost[];
  wbsTasks: WbsTask[];
}

export const emptyEquipmentData: EquipmentData = {
  overview: null,
  statistics: null,
  warnings: [],
  categories: [],
  equipment: [],
  entries: [],
  usages: [],
  checks: [],
  checkPlans: [],
  maintenances: [],
  faults: [],
  repairs: [],
  transfers: [],
  exits: [],
  costs: [],
  wbsTasks: [],
};

export const EQUIPMENT_SECTIONS = [
  "设备总览",
  "设备档案",
  "设备分类",
  "设备进场",
  "设备使用",
  "设备检查",
  "设备保养",
  "故障管理",
  "维修管理",
  "设备调拨",
  "设备退场",
  "设备费用",
  "设备档案与预警",
] as const;

export type EquipmentSectionName = (typeof EQUIPMENT_SECTIONS)[number];

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
  error?: unknown;
}

export interface DataSectionProps extends SectionProps {
  data: EquipmentData;
}

export const FIELD_CLASS = "rounded border px-2 py-1 text-sm";

/* ------------------------------ 枚举标签 ------------------------------ */

export const STATUS_LABELS: Record<string, string> = {
  pending_acceptance: "待验收",
  idle: "闲置",
  in_use: "使用中",
  fault: "故障",
  maintenance: "保养中",
  returned: "已退场",
  disabled: "停用",
};

export const STATUS_TONES: Record<string, StatusTone> = {
  pending_acceptance: "warning",
  idle: "neutral",
  in_use: "success",
  fault: "danger",
  maintenance: "info",
  returned: "neutral",
  disabled: "neutral",
};

export const RECORD_STATUS_LABELS: Record<string, string> = {
  planned: "已计划",
  in_progress: "进行中",
  completed: "已完成",
  failed: "不合格",
  cancelled: "已取消",
  active: "进行中",
  ended: "已结束",
  pending: "待处理",
  accepted: "已接收",
  rejected: "已拒绝",
  approved: "已通过",
  passed: "已通过",
};

export const RECORD_STATUS_TONES: Record<string, StatusTone> = {
  planned: "warning",
  in_progress: "info",
  completed: "success",
  failed: "danger",
  cancelled: "neutral",
  active: "success",
  ended: "neutral",
  pending: "warning",
  accepted: "success",
  rejected: "danger",
  approved: "success",
  passed: "success",
};

export const REPAIR_STATUS_LABELS: Record<string, string> = {
  reported: "已报修",
  assigned: "已派工",
  repairing: "维修中",
  pending_acceptance: "待验收",
  completed: "已完成",
  cancelled: "已取消",
  returned: "已退回",
};

export const REPAIR_STATUS_TONES: Record<string, StatusTone> = {
  reported: "warning",
  assigned: "info",
  repairing: "info",
  pending_acceptance: "warning",
  completed: "success",
  cancelled: "neutral",
  returned: "danger",
};

export const SOURCE_LABELS: Record<string, string> = {
  owned: "自有",
  leased: "租赁",
  subcontractor: "分包单位提供",
};

export const SOURCE_OPTIONS = [
  { value: "owned", label: "自有" },
  { value: "leased", label: "租赁" },
  { value: "subcontractor", label: "分包单位提供" },
];

export const CHECK_TYPES = [
  { value: "daily", label: "日常检查" },
  { value: "periodic", label: "定期检查" },
  { value: "special", label: "专项检查" },
  { value: "entry", label: "进场检查" },
  { value: "exit", label: "退场检查" },
];

export const CHECK_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  CHECK_TYPES.map((item) => [item.value, item.label]),
);

export const CHECK_RESULT_LABELS: Record<string, string> = {
  qualified: "合格",
  unqualified: "不合格",
  not_applicable: "不适用",
};

export const CHECK_RESULT_TONES: Record<string, StatusTone> = {
  qualified: "success",
  unqualified: "danger",
  not_applicable: "neutral",
};

export const MAINTENANCE_TYPES = [
  { value: "routine", label: "日常保养" },
  { value: "level_one", label: "一级保养" },
  { value: "level_two", label: "二级保养" },
  { value: "overhaul", label: "大修保养" },
  { value: "special", label: "专项保养" },
];

export const MAINTENANCE_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  MAINTENANCE_TYPES.map((item) => [item.value, item.label]),
);

export const FAULT_TYPES = [
  { value: "mechanical", label: "机械故障" },
  { value: "electrical", label: "电气故障" },
  { value: "hydraulic", label: "液压故障" },
  { value: "structural", label: "结构故障" },
  { value: "control", label: "控制系统故障" },
  { value: "other", label: "其他故障" },
];

export const FAULT_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  FAULT_TYPES.map((item) => [item.value, item.label]),
);

export const SEVERITY_LABELS: Record<string, string> = {
  minor: "一般",
  major: "较严重",
  critical: "重大",
};

export const SEVERITY_TONES: Record<string, StatusTone> = {
  minor: "neutral",
  major: "warning",
  critical: "danger",
};

export const COST_CATEGORY_LABELS: Record<string, string> = {
  lease: "租赁费用",
  repair: "维修费用",
  maintenance: "保养费用",
  usage: "使用费用",
  other: "其他费用",
};

export const COST_CATEGORY_OPTIONS = Object.entries(COST_CATEGORY_LABELS).map(([value, label]) => ({
  value,
  label,
}));

export const WARNING_TYPE_LABELS: Record<string, string> = {
  maintenance_overdue: "保养逾期",
  inspection_overdue: "检查逾期",
  fault: "设备故障",
  repair_overdue: "维修超期",
  idle: "设备闲置",
};

export const WARNING_SEVERITY_TONES: Record<string, StatusTone> = {
  info: "neutral",
  warning: "warning",
  critical: "danger",
};

export const ACTION_LABELS: Record<string, string> = {
  create: "创建",
  update: "更新",
  disable: "停用",
  entry: "进场登记",
  accept_passed: "验收通过",
  accept_rejected: "验收不通过",
  assign: "分配使用",
  workload: "登记工作量",
  end: "结束使用",
  suspend: "停用记录",
  check: "检查",
  convert_to_fault: "转故障",
  convert_to_repair: "转维修",
  plan: "创建计划",
  start: "开始",
  complete: "完成",
  cancel: "取消",
  fault: "故障登记",
  report: "报修",
  finish: "维修完成",
  accept: "验收",
  return: "退回",
  transfer: "调拨",
  exit: "退场",
  approve: "退场通过",
  reject: "退场拒绝",
  restore: "恢复使用",
};

export const DICTIONARY_KINDS = [
  { value: "category", label: "设备分类" },
  { value: "type", label: "设备类型" },
  { value: "usage", label: "设备用途" },
  { value: "status", label: "设备状态" },
  { value: "unit", label: "计量单位" },
  { value: "source", label: "设备来源" },
  { value: "check_type", label: "设备检查类型" },
  { value: "maintenance_type", label: "保养类型" },
  { value: "fault_type", label: "故障类型" },
];

export const DICTIONARY_KIND_LABELS: Record<string, string> = Object.fromEntries(
  DICTIONARY_KINDS.map((item) => [item.value, item.label]),
);

export const ARCHIVE_KINDS = [
  { value: "", label: "全部" },
  { value: "entry", label: "进场" },
  { value: "usage", label: "使用" },
  { value: "check", label: "检查" },
  { value: "maintenance", label: "保养" },
  { value: "fault", label: "故障" },
  { value: "repair", label: "维修" },
  { value: "transfer", label: "调拨" },
  { value: "exit", label: "退场" },
  { value: "cost", label: "费用" },
];

export const ARCHIVE_KIND_LABELS: Record<string, string> = {
  entry: "进场",
  usage: "使用",
  check: "检查",
  maintenance: "保养",
  fault: "故障",
  repair: "维修",
  transfer: "调拨",
  exit: "退场",
  cost: "费用",
};

/* ------------------------------ 格式化 ------------------------------ */

export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export function nowLocalInput(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 16);
}

export function currentMonth(): string {
  return new Date().toISOString().slice(0, 7);
}

export function formatDateTime(value: string | null | undefined): string {
  return value ? value.replace("T", " ").slice(0, 16) : "-";
}

export function formatDate(value: string | null | undefined): string {
  return value ? value.slice(0, 10) : "-";
}

/** 金额只做展示格式化：后端已用 Decimal 计算并返回两位小数文本。 */
export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return "-";
  return numeric.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function formatRate(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return "-";
  return `${numeric.toFixed(2)}%`;
}

export function formatNumber(value: string | number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || value === "") return "-";
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return "-";
  return numeric.toFixed(digits);
}

export function equipmentLabel(id: string | null | undefined, items: Equipment[]): string {
  if (!id) return "-";
  const found = items.find((item) => item.id === id);
  return found ? `${found.code} ${found.name}` : id;
}

export function uniqueOptions(items: { value: string; label: string }[]) {
  const seen = new Set<string>();
  return items.filter((item) => {
    if (!item.value || seen.has(item.value)) return false;
    seen.add(item.value);
    return true;
  });
}
