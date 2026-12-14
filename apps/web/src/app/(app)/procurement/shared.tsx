/** 采购工作区共享的工具函数与展示常量。 */

import type { StatusTone } from "@/components/ui/status-badge";
import type {
  InquiryStatus,
  LineResult,
  OrderStatus,
  ProcurementAction,
  ReceiptStatus,
  RequestStatus,
  SupplierStatus,
} from "@/lib/api-client";

export const fieldClass = "rounded border bg-background px-3 py-2 text-sm";
export const AMOUNT_PATTERN = /^\d+(\.\d{1,2})?$/;
export const QUANTITY_PATTERN = /^\d+(\.\d{1,3})?$/;

export const SUPPLIER_STATUS_LABELS: Record<SupplierStatus, string> = {
  active: "启用",
  disabled: "停用",
};

export const REQUEST_STATUS_LABELS: Record<RequestStatus, string> = {
  draft: "草稿",
  submitted: "已提交",
  approved: "已批准",
  rejected: "已驳回",
  cancelled: "已取消",
};

export const INQUIRY_STATUS_LABELS: Record<InquiryStatus, string> = {
  draft: "草稿",
  open: "询价中",
  closed: "已结束",
  cancelled: "已取消",
};

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  draft: "草稿",
  issued: "已发出",
  partially_received: "部分到货",
  received: "已到货",
  closed: "已关闭",
  cancelled: "已取消",
};

export const RECEIPT_STATUS_LABELS: Record<ReceiptStatus, string> = {
  pending: "待验收",
  accepted: "验收通过",
  rejected: "验收拒收",
};

export const LINE_RESULT_LABELS: Record<LineResult, string> = {
  accepted: "合格",
  partial: "部分合格",
  rejected: "不合格",
};

export const REQUEST_STATUS_TONES: Record<RequestStatus, StatusTone> = {
  draft: "neutral",
  submitted: "info",
  approved: "success",
  rejected: "danger",
  cancelled: "warning",
};

export const INQUIRY_STATUS_TONES: Record<InquiryStatus, StatusTone> = {
  draft: "neutral",
  open: "info",
  closed: "success",
  cancelled: "warning",
};

export const ORDER_STATUS_TONES: Record<OrderStatus, StatusTone> = {
  draft: "neutral",
  issued: "info",
  partially_received: "warning",
  received: "success",
  closed: "neutral",
  cancelled: "danger",
};

export const RECEIPT_STATUS_TONES: Record<ReceiptStatus, StatusTone> = {
  pending: "warning",
  accepted: "success",
  rejected: "danger",
};

/** 各业务状态允许的下一步动作，与后端状态机保持一致；实际校验仍以后端为准。 */
export const REQUEST_ACTIONS: Record<RequestStatus, ProcurementAction[]> = {
  draft: ["submit", "cancel"],
  submitted: ["approve", "reject", "cancel"],
  approved: ["cancel"],
  rejected: ["reopen", "cancel"],
  cancelled: [],
};

export const INQUIRY_ACTIONS: Record<InquiryStatus, ProcurementAction[]> = {
  draft: ["open", "cancel"],
  open: ["close", "cancel"],
  closed: [],
  cancelled: [],
};

export const ORDER_ACTIONS: Record<OrderStatus, ProcurementAction[]> = {
  draft: ["issue", "cancel"],
  issued: ["close", "cancel"],
  partially_received: ["close"],
  received: ["close"],
  closed: [],
  cancelled: [],
};

export const ACTION_LABELS: Record<ProcurementAction, string> = {
  submit: "提交申请",
  approve: "批准",
  reject: "驳回",
  cancel: "取消",
  reopen: "退回草稿",
  open: "发起询价",
  close: "结束询价",
  issue: "发出订单",
  confirm_received: "确认到货完成",
};

/** 需要二次确认的高风险动作文案；普通流转同样走确认对话框。 */
export const ACTION_CONFIRM_TEXT: Record<ProcurementAction, string> = {
  submit: "提交后将锁定关键内容，不能再直接修改。",
  approve: "批准后可发起询价并创建采购订单。",
  reject: "驳回后可退回草稿修改，或取消申请。",
  cancel: "取消为终态，不能再次恢复。",
  reopen: "退回草稿后可重新编辑明细。",
  open: "发起后供应商可以录入报价。",
  close: "结束询价后不能再录入或修改报价。",
  issue: "订单发出后关键内容不得直接修改，取消须校验到货记录。",
  confirm_received: "仅当全部批次验收完成且合格到货等于订单数量时才可确认。",
};

/** 后端返回精确 Decimal 字符串；展示统一两位小数，不做累计运算。 */
export function formatMoney(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0.00";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/** 数量展示保留三位小数，去掉无意义的尾随零。 */
export function formatQuantity(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { maximumFractionDigits: 3 });
}

export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}
