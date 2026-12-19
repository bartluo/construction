import type {
  Project,
  SubcontractArchive,
  SubcontractCertificate,
  SubcontractChange,
  SubcontractContract,
  SubcontractContractTotals,
  SubcontractEntry,
  SubcontractEvaluation,
  SubcontractExit,
  SubcontractIssueLink,
  SubcontractItem,
  SubcontractLaborLink,
  SubcontractMeasurement,
  SubcontractOverview,
  SubcontractParty,
  SubcontractPayment,
  SubcontractRelation,
  SubcontractStatistics,
  SubcontractStatusEvent,
  SubcontractWarning,
} from "@/lib/api-client";

export const SUBCONTRACT_SECTIONS = [
  "分包总览",
  "单位档案",
  "资质证照",
  "合同管理",
  "清单管理",
  "变更与补充协议",
  "进退场与履约范围",
  "工程量申报",
  "审核与计量",
  "付款申请与应付台账",
  "履约预警与问题关联",
  "履约评价与档案",
] as const;

export type SubcontractSectionName = (typeof SUBCONTRACT_SECTIONS)[number];

export interface SubcontractData {
  overview: SubcontractOverview | null;
  statistics: SubcontractStatistics | null;
  archive: SubcontractArchive | null;
  contractTotals: SubcontractContractTotals | null;
  parties: SubcontractParty[];
  certificates: SubcontractCertificate[];
  contracts: SubcontractContract[];
  items: SubcontractItem[];
  changes: SubcontractChange[];
  entries: SubcontractEntry[];
  exits: SubcontractExit[];
  measurements: SubcontractMeasurement[];
  payments: SubcontractPayment[];
  relations: SubcontractRelation[];
  issueLinks: SubcontractIssueLink[];
  laborLinks: SubcontractLaborLink[];
  evaluations: SubcontractEvaluation[];
  warnings: SubcontractWarning[];
  events: SubcontractStatusEvent[];
}

export const emptySubcontractData: SubcontractData = {
  overview: null,
  statistics: null,
  archive: null,
  contractTotals: null,
  parties: [],
  certificates: [],
  contracts: [],
  items: [],
  changes: [],
  entries: [],
  exits: [],
  measurements: [],
  payments: [],
  relations: [],
  issueLinks: [],
  laborLinks: [],
  evaluations: [],
  warnings: [],
  events: [],
};

/** 工作区统一执行写操作：同一时刻只允许一个写请求，成功后触发重新加载。 */
export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface SectionProps {
  projectId: string;
  data: SubcontractData;
  saving?: boolean;
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  run: RunAction;
  /** 深链 ?relationId=：在履约记录证据区定位指定履约记录。 */
  focusRelationId?: string;
}

export interface DataSectionProps extends SectionProps {
  data: SubcontractData;
}

export const PROJECT_TYPE_LABELS: Record<string, string> = {
  professional: "专业分包",
  labor: "劳务分包",
  special: "专项分包",
};

export const STATUS_LABELS: Record<string, string> = {
  active: "生效",
  inactive: "未生效",
  draft: "草稿",
  submitted: "待审核",
  pending: "待处理",
  pending_review: "待审核",
  approved: "已批准",
  reviewed: "已复核",
  confirmed: "已确认",
  verifying: "核验中",
  verified: "已核验",
  rejected: "已驳回",
  expired: "已过期",
  archived: "已归档",
  disabled: "已停用",
  cancelled: "已取消",
  voided: "已作废",
  returned: "已退回",
  finalized: "已定稿",
  on_site: "在场",
  exited: "已退场",
  planned: "计划中",
  in_progress: "进行中",
  completed: "已完成",
  paid: "已支付",
  partial: "部分完成",
  payable: "应付",
};

export const CONTRACT_STATUS_LABELS = STATUS_LABELS;
export const CHANGE_STATUS_LABELS = STATUS_LABELS;
export const MEASUREMENT_STATUS_LABELS = STATUS_LABELS;
export const PAYMENT_STATUS_LABELS = STATUS_LABELS;
export const EVALUATION_STATUS_LABELS = STATUS_LABELS;
export const CERTIFICATE_STATUS_LABELS = STATUS_LABELS;
export const WARNING_LEVEL_LABELS: Record<string, string> = {
  info: "提示",
  warning: "预警",
  critical: "严重",
  low: "低",
  medium: "中",
  high: "高",
};

export const CHANGE_KIND_LABELS: Record<string, string> = {
  variation: "变更",
  supplementary: "补充协议",
};

export const PRICING_METHOD_LABELS: Record<string, string> = {
  fixed_total: "总价包干",
  unit_price: "单价合同",
  provisional: "暂定合同",
  other: "其他",
};

export const ISSUE_KIND_LABELS: Record<string, string> = {
  quality: "质量问题",
  safety: "安全问题",
};

/** 后端状态值优先使用中文映射；未映射的新状态原样显示，避免丢失信息。 */
export function labelOf(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return STATUS_LABELS[value] ?? value;
}

export function moneyOrZero(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0.00";
  const amount = Number(value);
  return Number.isFinite(amount) ? amount.toFixed(2) : "0.00";
}

export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export type { Project, SubcontractArchive };
