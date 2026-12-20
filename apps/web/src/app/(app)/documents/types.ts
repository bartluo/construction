import type {
  ArchiveRecord,
  BorrowRecord,
  DocumentCategory,
  DocumentDirectory,
  DocumentRecord,
  DocumentStatusEvent,
  IncomingRecord,
  OutgoingRecord,
  Project,
  TransferRecord,
} from "@/lib/api-client";

export const DOCUMENT_SECTIONS = [
  "资料总览",
  "资料分类与目录",
  "资料档案",
  "文件版本管理",
  "资料审批",
  "收文管理",
  "发文管理",
  "资料借阅",
  "资料归档",
  "资料移交",
  "资料检索",
  "统计与预警",
] as const;

export type DocumentSectionName = (typeof DOCUMENT_SECTIONS)[number];

export interface DocumentData {
  categories: DocumentCategory[];
  directories: DocumentDirectory[];
  documents: DocumentRecord[];
  events: DocumentStatusEvent[];
  incoming: IncomingRecord[];
  outgoing: OutgoingRecord[];
  borrows: BorrowRecord[];
  archives: ArchiveRecord[];
  transfers: TransferRecord[];
}

export const emptyDocumentData: DocumentData = {
  categories: [],
  directories: [],
  documents: [],
  events: [],
  incoming: [],
  outgoing: [],
  borrows: [],
  archives: [],
  transfers: [],
};

/** 工作区统一执行写操作：同一时刻只允许一个写请求，成功后触发重新加载。 */
export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface SectionProps {
  projectId: string;
  data: DocumentData;
  saving?: boolean;
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  run: RunAction;
  /** 深链带来的资料定位：资料详情来源日志跳转后直接选中该资料。 */
  focusDocumentId?: string;
}

export const DOCUMENT_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  reviewing: "审核中",
  approved: "已通过",
  rejected: "已退回",
  archived: "已归档",
  voided: "已作废",
  active: "启用",
  inactive: "停用",
  registered: "已登记",
  received: "已签收",
  issued: "已发出",
  acknowledged: "已签收确认",
  requested: "待审批",
  lent: "已借出",
};

export const CONFIDENTIALITY_LABELS: Record<string, string> = {
  public: "公开",
  internal: "内部",
  confidential: "秘密",
  secret: "机密",
};

/** 后端状态值优先使用中文映射；未映射的新状态原样显示，避免丢失信息。 */
export function labelOf(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return DOCUMENT_STATUS_LABELS[value] ?? value;
}

export function confidentialityOf(value: string | null | undefined): string {
  if (!value) return "—";
  return CONFIDENTIALITY_LABELS[value] ?? value;
}

export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export type { Project };
