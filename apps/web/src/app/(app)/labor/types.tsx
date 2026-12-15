/** 劳务工作区共享的数据容器、枚举标签与展示辅助函数。业务类型统一来自 API 客户端。 */

import type {
  LaborArchiveEntry,
  LaborAttendance,
  LaborCertificate,
  LaborCompany,
  LaborEntry,
  LaborExit,
  LaborLeave,
  LaborOverview,
  LaborPerson,
  LaborStatistics,
  LaborTeam,
  LaborTraining,
  LaborWarning,
  LaborWage,
} from "@/lib/api-client";

export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface LaborData {
  overview: LaborOverview | null;
  statistics: LaborStatistics | null;
  warnings: LaborWarning[];
  archives: LaborArchiveEntry[];
  companies: LaborCompany[];
  teams: LaborTeam[];
  persons: LaborPerson[];
  entries: LaborEntry[];
  exits: LaborExit[];
  certificates: LaborCertificate[];
  attendance: LaborAttendance[];
  leaves: LaborLeave[];
  trainings: LaborTraining[];
  wages: LaborWage[];
}

export const emptyLaborData: LaborData = {
  overview: null,
  statistics: null,
  warnings: [],
  archives: [],
  companies: [],
  teams: [],
  persons: [],
  entries: [],
  exits: [],
  certificates: [],
  attendance: [],
  leaves: [],
  trainings: [],
  wages: [],
};

export const LABOR_SECTIONS = [
  "劳务总览",
  "人员档案",
  "劳务公司",
  "班组管理",
  "人员进场",
  "人员退场",
  "工种与证书",
  "考勤管理",
  "月度考勤",
  "请假管理",
  "教育培训",
  "安全交底",
  "工资台账",
  "人员档案与预警",
] as const;

export type LaborSectionName = (typeof LABOR_SECTIONS)[number];

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
  error?: unknown;
}

export interface DataSectionProps extends SectionProps {
  data: LaborData;
}

export const FIELD_CLASS = "rounded border px-2 py-1 text-sm";

/* ------------------------------ 枚举标签 ------------------------------ */

export const PERSON_STATUS_LABELS: Record<string, string> = {
  registered: "已登记",
  pending_entry: "待进场",
  active: "在场",
  exited: "已退场",
  disabled: "停用",
};

export const COMPANY_STATUS_LABELS: Record<string, string> = {
  active: "启用",
  inactive: "停用",
};

export const TEAM_STATUS_LABELS: Record<string, string> = {
  active: "启用",
  inactive: "停用",
};

export const RESULT_LABELS: Record<string, string> = {
  pending: "待处理",
  passed: "通过",
  rejected: "驳回",
  approved: "已通过",
};

export const VERIFY_STATUS_LABELS: Record<string, string> = {
  unverified: "未核验",
  pending: "核验中",
  verified: "已核验",
  rejected: "核验驳回",
};

export const CERTIFICATE_TYPE_LABELS: Record<string, string> = {
  special_operation: "特种作业",
  vocational: "职业技能",
  position: "岗位资格",
  other: "其他",
};

export const ATTENDANCE_STATUS_LABELS: Record<string, string> = {
  normal: "正常",
  late: "迟到",
  early_leave: "早退",
  late_and_early: "迟到且早退",
  absent: "缺勤",
  leave: "请假",
  rest: "休息",
  overtime: "加班",
};

export const LEAVE_TYPE_LABELS: Record<string, string> = {
  personal: "事假",
  sick: "病假",
  annual: "年假",
  marriage: "婚假",
  bereavement: "丧假",
  other: "其他",
};

export const TRAINING_TYPE_LABELS: Record<string, string> = {
  safety: "安全培训",
  pre_shift: "班前教育",
  disclosure: "安全交底",
  skill: "技能培训",
  other: "其他",
};

export const TRAINING_RESULT_LABELS: Record<string, string> = {
  pending: "待登记",
  completed: "已完成",
  failed: "不合格",
};

export const WAGE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  pending_confirm: "待确认",
  confirmed: "已确认",
  pending_payment: "待支付",
  paid: "已支付",
  cancelled: "已作废",
};

export const WARNING_LABELS: Record<string, string> = {
  cert_expiring: "证书即将到期",
  cert_expired: "证书已过期",
  cert_unverified: "证书未核验",
  training_incomplete: "培训未完成",
  wage_unconfirmed: "工资未确认",
};

export const PERSON_STATUS_OPTIONS = Object.entries(PERSON_STATUS_LABELS).map(([value, label]) => ({
  value,
  label,
}));

export const CERTIFICATE_TYPE_OPTIONS = Object.entries(CERTIFICATE_TYPE_LABELS).map(
  ([value, label]) => ({ value, label }),
);

export const ATTENDANCE_STATUS_OPTIONS = Object.entries(ATTENDANCE_STATUS_LABELS).map(
  ([value, label]) => ({ value, label }),
);

export const LEAVE_TYPE_OPTIONS = Object.entries(LEAVE_TYPE_LABELS).map(([value, label]) => ({
  value,
  label,
}));

export const TRAINING_TYPE_OPTIONS = Object.entries(TRAINING_TYPE_LABELS).map(([value, label]) => ({
  value,
  label,
}));

export function labelOf(labels: Record<string, string>, value: unknown): string {
  const key = value === null || value === undefined ? "" : String(value);
  return key ? labels[key] ?? key : "-";
}

export function personStatusLabel(value: unknown): string {
  return labelOf(PERSON_STATUS_LABELS, value);
}

export function warningLabel(value: unknown): string {
  return labelOf(WARNING_LABELS, value);
}

/** 金额字段统一先归一为可解析文本，再由 formatMoney 格式化。 */
export function moneyOrZero(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0";
  return String(value);
}

/** 后端已脱敏，前端再做一次长数字截断，避免任何未脱敏值直接出现在表格里。 */
export function maskedValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  const text = String(value);
  if (/[*•●xX]{2,}/.test(text) || /\*/.test(text)) return text;
  const digits = text.replace(/\D/g, "");
  if (digits.length >= 15) return `${digits.slice(0, 6)}********${digits.slice(-4)}`;
  if (digits.length === 11) return `${digits.slice(0, 3)}****${digits.slice(-4)}`;
  if (text.length > 12) return `${text.slice(0, 4)}***${text.slice(-4)}`;
  return text;
}

/** 将未知展示值安全转成文本，不输出对象结构。 */
export function textValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return "-";
}

export function personName(id: string | null | undefined, persons: LaborPerson[]): string {
  if (!id) return "-";
  return persons.find((item) => item.id === id)?.name ?? id;
}

export function companyName(id: string | null | undefined, companies: LaborCompany[]): string {
  if (!id) return "-";
  return companies.find((item) => item.id === id)?.name ?? id;
}

export function teamName(id: string | null | undefined, teams: LaborTeam[]): string {
  if (!id) return "-";
  return teams.find((item) => item.id === id)?.name ?? id;
}

/** 预警要求同时展示来源 id 与来源单据编码；编码从当前项目已加载列表反查。 */
export function sourceCode(id: string | null | undefined, data: LaborData): string {
  if (!id) return "-";
  const collections: { id: string; code?: string }[][] = [
    data.persons,
    data.companies,
    data.teams,
    data.entries,
    data.exits,
    data.certificates,
    data.attendance,
    data.leaves,
    data.trainings,
    data.wages,
  ];
  for (const collection of collections) {
    const found = collection.find((item) => item.id === id);
    if (found?.code) return found.code;
  }
  return "-";
}

export function uniquePersonOptions(persons: LaborPerson[]): { value: string; label: string }[] {
  const seen = new Set<string>();
  return persons.flatMap((person) => {
    if (!person.id || seen.has(person.id)) return [];
    seen.add(person.id);
    return [{ value: person.id, label: `${person.name}（${person.code}）` }];
  });
}
