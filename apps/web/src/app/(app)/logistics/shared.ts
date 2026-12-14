/** 后勤工作区共享的状态标签、格式化与表单工具。 */

import type { StatusTone } from "@/components/ui/status-badge";
import type {
  LogisticsActionEvent,
  LogisticsFacilityEvent,
  LogisticsRequestEvent,
} from "@/lib/api-client";

import type { TimelineEntry } from "./types";

export const RESOURCE_CATEGORY_LABELS: Record<string, string> = {
  office_facility: "办公设施",
  living_facility: "生活设施",
  temporary_facility: "临建设施",
  public_facility: "公共设施",
  logistics_equipment: "后勤设备",
};

export const RESOURCE_STATUS_LABELS: Record<string, string> = {
  normal: "正常",
  repairing: "维修中",
  disabled: "停用",
  scrapped: "报废",
};

export const RESOURCE_STATUS_TONES: Record<string, StatusTone> = {
  normal: "success",
  repairing: "warning",
  disabled: "neutral",
  scrapped: "danger",
};

export const FACILITY_TYPE_LABELS: Record<string, string> = {
  office_area: "办公区",
  living_area: "生活区",
  dormitory: "宿舍",
  canteen: "食堂",
  sanitation: "卫生设施",
  temporary_warehouse: "临时仓储",
  public_area: "公共区域",
  other: "其他",
};

export const FACILITY_STATUS_LABELS: Record<string, string> = {
  active: "启用",
  repairing: "维修中",
  disabled: "停用",
  scrapped: "报废",
};

export const FACILITY_STATUS_TONES: Record<string, StatusTone> = {
  active: "success",
  repairing: "warning",
  disabled: "neutral",
  scrapped: "danger",
};

export const FACILITY_ACTION_LABELS: Record<string, string> = {
  enable: "启用设施",
  disable: "停用设施",
  repair: "转入维修",
  scrap: "报废设施",
};

export const REQUEST_TYPE_LABELS: Record<string, string> = {
  accommodation: "住宿",
  office_facility: "办公设施",
  living_support: "生活保障",
  environmental_sanitation: "环境卫生",
  water_electricity: "用水用电",
  facility_repair: "设施维修",
  other: "其他",
};

export const URGENCY_LABELS: Record<string, string> = {
  normal: "一般",
  urgent: "紧急",
  emergency: "特急",
};

export const URGENCY_TONES: Record<string, StatusTone> = {
  normal: "neutral",
  urgent: "warning",
  emergency: "danger",
};

export const REQUEST_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  withdrawn: "已撤回",
  converted: "已转任务",
  cancelled: "已取消",
};

export const REQUEST_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  submitted: "info",
  withdrawn: "warning",
  converted: "success",
  cancelled: "danger",
};

export const TASK_STATUS_LABELS: Record<string, string> = {
  pending_dispatch: "待派发",
  pending: "待处理",
  processing: "处理中",
  pending_acceptance: "待验收",
  completed: "已完成",
  cancelled: "已取消",
};

export const TASK_STATUS_TONES: Record<string, StatusTone> = {
  pending_dispatch: "neutral",
  pending: "warning",
  processing: "info",
  pending_acceptance: "warning",
  completed: "success",
  cancelled: "danger",
};

export const TASK_ACTION_LABELS: Record<string, string> = {
  dispatch: "派发任务",
  start: "接收处理",
  complete: "提交完成",
  accept: "验收通过",
  return: "退回处理",
  cancel: "取消任务",
};

export const MAINTENANCE_STATUS_LABELS: Record<string, string> = {
  pending: "待处理",
  processing: "维修中",
  completed: "已完工",
  accepted: "已验收",
  cancelled: "已取消",
};

export const MAINTENANCE_STATUS_TONES: Record<string, StatusTone> = {
  pending: "warning",
  processing: "info",
  completed: "success",
  accepted: "success",
  cancelled: "danger",
};

export const MAINTENANCE_ACTION_LABELS: Record<string, string> = {
  dispatch: "派发维修",
  start: "开始维修",
  complete: "完工登记",
  accept: "维修验收",
};

export const INSPECTION_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  scheduled: "已排期",
  completed: "已完成",
};

export const INSPECTION_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  scheduled: "info",
  completed: "success",
};

export const INSPECTION_RESULT_LABELS: Record<string, string> = {
  normal: "正常",
  abnormal: "异常",
  needs_repair: "需维修",
};

export const INSPECTION_RESULT_TONES: Record<string, StatusTone> = {
  normal: "success",
  abnormal: "warning",
  needs_repair: "danger",
};

export const EXPENSE_CATEGORY_LABELS: Record<string, string> = {
  water: "水费",
  electricity: "电费",
  gas: "燃气费",
  property: "物业费",
  maintenance: "维修费",
  cleaning: "保洁费",
  accommodation: "住宿费",
  other: "其他",
};

export const EXPENSE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
  adjusted: "已调整",
};

export const EXPENSE_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  confirmed: "success",
  adjusted: "warning",
};

export const fieldClass = "rounded border bg-background px-3 py-2 text-sm";

export const MONEY_PATTERN = /^-?\d+(\.\d{1,2})?$/;
export const QUANTITY_PATTERN = /^\d+(\.\d{1,3})?$/;

export function label(map: Record<string, string>, key: string | null | undefined): string {
  if (!key) return "—";
  return map[key] ?? key;
}

export function options(map: Record<string, string>) {
  return Object.entries(map).map(([value, text]) => ({ value, label: text }));
}

export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export function currentMonth(): string {
  return today().slice(0, 7);
}

/** 把日期输入（YYYY-MM-DD）转为 UTC 时间戳，避免时区偏移导致日期漂移。 */
export function isoFromDate(value: string): string {
  return `${value}T00:00:00Z`;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return value.replace("T", " ").slice(0, 16);
}

export function formatMoney(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return `¥${value}`;
}

export function formatRate(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return `${value}%`;
}

export function formatQuantity(value: string | null | undefined): string {
  return value === null || value === undefined || value === "" ? "—" : value;
}

export function requestEvents(events: LogisticsRequestEvent[]): TimelineEntry[] {
  return events.map((event, index) => ({
    key: `request-${index}`,
    action: event.action,
    from: event.from_status,
    to: event.to_status,
    operator: event.operator,
    note: event.note,
    at: formatDateTime(event.created_at),
  }));
}

export function actionEvents(events: LogisticsActionEvent[]): TimelineEntry[] {
  return events.map((event, index) => ({
    key: `action-${index}`,
    action: TASK_ACTION_LABELS[event.action] ?? MAINTENANCE_ACTION_LABELS[event.action] ?? event.action,
    operator: event.operator,
    note: event.note,
    at: formatDateTime(event.created_at),
  }));
}

export function facilityEvents(events: LogisticsFacilityEvent[]): TimelineEntry[] {
  return events.map((event, index) => ({
    key: `facility-${index}`,
    action: FACILITY_ACTION_LABELS[event.action] ?? event.action,
    from: event.from_status,
    to: event.to_status,
    operator: event.operator,
    note: event.note,
    at: formatDateTime(event.created_at),
  }));
}

/** 任务可执行的动作：全部由后端状态机决定，前端只做展示与提示。 */
export function taskActions(status: string): string[] {
  if (status === "pending") return ["start", "cancel"];
  if (status === "processing") return ["complete"];
  if (status === "pending_acceptance") return ["accept", "return"];
  return [];
}

export function maintenanceActions(status: string): string[] {
  if (status === "pending") return ["dispatch", "start"];
  if (status === "processing") return ["complete"];
  if (status === "completed") return ["accept"];
  return [];
}
