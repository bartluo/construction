/** 工程计量、结算与支付申请 API 客户端。金额与工程量均由后端计算，响应中的数字字段固定为字符串；前端不参与任何金额计算，也不提交计算后的金额。支付登记仅代表内部台账登记，不触发银行转账。 */

import { apiGetEnvelope, apiRequest, type ApiEnvelope } from "@/lib/api-client";

export type PageQuery = { page?: number; limit?: number };
export type DecimalText = string;

export type MeasurementStatus =
  | "draft"
  | "submitted"
  | "verifying"
  | "reviewed"
  | "confirmed"
  | "rejected"
  | "withdrawn";
export type SettlementStatus =
  | "draft"
  | "submitted"
  | "reviewing"
  | "reviewed"
  | "approved"
  | "rejected"
  | "withdrawn";
export type PaymentStatus =
  | "draft"
  | "submitted"
  | "reviewed"
  | "approved"
  | "payment_pending"
  | "paid"
  | "rejected"
  | "withdrawn";
export type ReleaseStatus = "draft" | "submitted" | "approved" | "rejected" | "released";

export interface StatusEvent {
  id: string;
  seq: number;
  entity_type: string;
  entity_id: string;
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  reason: string;
  created_at: string;
}

export interface MeasurementItem {
  id: string;
  project_id: string;
  code: string;
  name: string;
  unit: string;
  subcontract_contract_id: string | null;
  subcontract_contract_code: string;
  subcontract_item_id: string | null;
  subcontract_item_code: string;
  contract_quantity: DecimalText;
  contract_unit_price: DecimalText;
  contract_amount: DecimalText;
  cumulative_claimed_quantity: DecimalText;
  cumulative_confirmed_quantity: DecimalText;
  cumulative_claimed_amount: DecimalText;
  cumulative_confirmed_amount: DecimalText;
  remaining_quantity: DecimalText;
  over_contract: boolean;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface ClaimLine {
  id: string;
  seq: number;
  item_id: string;
  item_code: string;
  item_name: string;
  unit: string;
  location: string;
  contract_quantity: DecimalText;
  contract_unit_price: DecimalText;
  claimed_quantity: DecimalText;
  claimed_amount: DecimalText;
  verified_quantity: DecimalText;
  verified_amount: DecimalText;
  confirmed_quantity: DecimalText;
  confirmed_amount: DecimalText;
  over_contract: boolean;
  note: string;
}

export interface Measurement {
  id: string;
  project_id: string;
  code: string;
  batch_no: number;
  period_start: string;
  period_end: string;
  claim_date: string;
  subcontract_contract_id: string | null;
  subcontract_contract_code: string;
  location: string;
  declarant: string;
  description: string;
  status: MeasurementStatus;
  version: number;
  lines: ClaimLine[];
  verification: Record<string, unknown> | null;
  review: Record<string, unknown> | null;
  confirm_operator: string;
  confirmed_on: string | null;
  confirm_opinion: string;
  total_claimed_quantity: DecimalText;
  total_claimed_amount: DecimalText;
  total_verified_quantity: DecimalText;
  total_verified_amount: DecimalText;
  total_confirmed_quantity: DecimalText;
  total_confirmed_amount: DecimalText;
  returned_reason: string;
  settlement_id: string | null;
  note: string;
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface Advance {
  id: string;
  project_id: string;
  code: string;
  subcontract_contract_id: string;
  subcontract_contract_code: string;
  amount: DecimalText;
  recovered_amount: DecimalText;
  remaining_amount: DecimalText;
  current_period_recovery: DecimalText;
  recovery_ratio: DecimalText;
  recovery_rule: string;
  paid_on: string | null;
  records: Array<Record<string, unknown>>;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface RetentionPolicy {
  id: string;
  project_id: string;
  code: string;
  subcontract_contract_id: string;
  subcontract_contract_code: string;
  ratio: DecimalText;
  cap_amount: DecimalText;
  cumulative_retained: DecimalText;
  current_period_retained: DecimalText;
  cumulative_released: DecimalText;
  balance: DecimalText;
  retain_records: Array<Record<string, unknown>>;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface RetentionRelease {
  id: string;
  project_id: string;
  code: string;
  policy_id: string;
  amount: DecimalText;
  reason: string;
  requested_on: string;
  status: ReleaseStatus;
  applicant: string;
  reviewer: string;
  review_opinion: string;
  released_on: string | null;
  release_operator: string;
  release_note: string;
  note: string;
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface SourceLine {
  module: string;
  record_id: string;
  record_code: string;
  record_name: string;
  status: string;
  amount: DecimalText;
  quantity: DecimalText;
  note: string;
}

export interface DeductionLine {
  kind: string;
  label: string;
  amount: DecimalText;
  basis: string;
  source: string;
}

export interface Settlement {
  id: string;
  project_id: string;
  code: string;
  subcontract_contract_id: string;
  subcontract_contract_code: string;
  subcontract_contract_name: string;
  party_name: string;
  period_no: number;
  period_start: string;
  period_end: string;
  status: SettlementStatus;
  measurement_ids: string[];
  measurement_codes: string[];
  sources: SourceLine[];
  declared_amount: DecimalText;
  measured_amount: DecimalText;
  period_output_amount: DecimalText;
  cumulative_output_amount: DecimalText;
  tax_rate: DecimalText;
  tax_amount: DecimalText;
  advance_recovery_amount: DecimalText;
  retention_amount: DecimalText;
  deduction_lines: DeductionLine[];
  other_deduction_amount: DecimalText;
  net_amount: DecimalText;
  approved_amount: DecimalText;
  cumulative_settled_amount: DecimalText;
  contract_amount: DecimalText;
  remaining_contract_amount: DecimalText;
  cumulative_approved_amount: DecimalText;
  cumulative_applied_amount: DecimalText;
  cumulative_paid_amount: DecimalText;
  description: string;
  returned_reason: string;
  note: string;
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface Invoice {
  id: string;
  project_id: string;
  invoice_no: string;
  invoice_code: string;
  invoice_type: string;
  issued_on: string;
  amount_ex_tax: DecimalText;
  tax_rate: DecimalText;
  tax_amount: DecimalText;
  amount_incl_tax: DecimalText;
  issuer: string;
  receiver: string;
  settlement_id: string | null;
  settlement_code: string;
  settlement_amount: DecimalText;
  amount_difference: DecimalText;
  verify_status: "registered" | "verified" | "mismatch" | "rejected";
  verifier: string;
  verify_opinion: string;
  verified_at: string | null;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface PaymentApplication {
  id: string;
  project_id: string;
  code: string;
  settlement_id: string;
  settlement_code: string;
  settlement_approved_amount: DecimalText;
  payee_name: string;
  payee_account_name: string;
  payee_bank: string;
  payee_account_no: string;
  apply_amount: DecimalText;
  approved_amount: DecimalText;
  status: PaymentStatus;
  approvals: Array<Record<string, unknown>>;
  paid_on: string | null;
  paid_amount: DecimalText;
  paid_operator: string;
  voucher_no: string;
  description: string;
  returned_reason: string;
  note: string;
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface SettlementStatistics {
  project_id: string;
  contract_amount: DecimalText;
  cumulative_claimed_quantity: DecimalText;
  cumulative_confirmed_quantity: DecimalText;
  cumulative_claimed_amount: DecimalText;
  cumulative_confirmed_amount: DecimalText;
  cumulative_applied_amount: DecimalText;
  cumulative_approved_amount: DecimalText;
  cumulative_payment_applied_amount: DecimalText;
  cumulative_paid_amount: DecimalText;
  unpaid_balance: DecimalText;
  advance_total_amount: DecimalText;
  advance_recovered_amount: DecimalText;
  advance_balance: DecimalText;
  retention_retained_amount: DecimalText;
  retention_released_amount: DecimalText;
  retention_balance: DecimalText;
  over_contract_item_count: number;
  invoice_total_amount: DecimalText;
  invoice_difference_amount: DecimalText;
  item_count: number;
  measurement_count: number;
  settlement_count: number;
  payment_count: number;
}

export interface SettlementWarning {
  kind: string;
  level: string;
  entity_type: string;
  entity_id: string;
  code: string;
  message: string;
}

export interface OperationInput {
  operator?: string;
  note?: string;
  reason?: string;
  idempotency_key?: string;
}

export interface ReviewInput {
  reviewer: string;
  opinion: string;
  reviewed_on?: string;
  note?: string;
}

export interface MeasurementItemInput {
  code: string;
  name: string;
  unit: string;
  cost_contract_id?: string;
  subcontract_contract_id?: string;
  subcontract_item_id?: string;
  contract_quantity: DecimalText;
  contract_unit_price: DecimalText;
  note?: string;
  idempotency_key?: string;
}

export interface MeasurementCreate {
  period_start: string;
  period_end: string;
  claim_date: string;
  subcontract_contract_id?: string;
  location?: string;
  declarant: string;
  description?: string;
  lines: Array<{ item_id: string; location?: string; claimed_quantity: DecimalText; note?: string }>;
  idempotency_key?: string;
}

export interface AdvanceInput {
  subcontract_contract_id: string;
  amount: DecimalText;
  recovery_ratio?: DecimalText;
  recovery_rule?: string;
  paid_on?: string;
  note?: string;
  idempotency_key?: string;
}

export interface RetentionPolicyInput {
  subcontract_contract_id: string;
  ratio: DecimalText;
  cap_amount: DecimalText;
  note?: string;
  idempotency_key?: string;
}

export interface ReleaseInput {
  amount: DecimalText;
  reason: string;
  requested_on?: string;
  note?: string;
  idempotency_key?: string;
}

export interface SettlementCreate {
  subcontract_contract_id: string;
  period_no: number;
  period_start: string;
  period_end: string;
  measurement_ids: string[];
  sources?: Array<{
    module: string;
    record_id: string;
    amount: DecimalText;
    quantity?: DecimalText;
    note?: string;
  }>;
  declared_amount?: DecimalText;
  tax_rate?: DecimalText;
  advance_recovery_amount?: DecimalText;
  retention_amount?: DecimalText;
  deductions?: Array<{ kind: string; amount: DecimalText; basis?: string }>;
  description?: string;
  note?: string;
  idempotency_key?: string;
}

export interface InvoiceCreate {
  invoice_no: string;
  invoice_code?: string;
  invoice_type?: string;
  issued_on: string;
  amount_ex_tax: DecimalText;
  tax_rate: DecimalText;
  tax_amount?: DecimalText;
  amount_incl_tax?: DecimalText;
  issuer: string;
  receiver: string;
  settlement_id?: string;
  note?: string;
  idempotency_key?: string;
}

export interface PaymentCreate {
  settlement_id: string;
  payee_name: string;
  payee_account_name?: string;
  payee_bank?: string;
  payee_account_no?: string;
  apply_amount: DecimalText;
  description?: string;
  note?: string;
  idempotency_key?: string;
}

const settlementPath = (projectId: string) =>
  `/projects/${encodeURIComponent(projectId)}/settlements`;

function query(params: Record<string, string | number | boolean | null | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

function write<T>(path: string, method: "POST" | "PATCH" | "DELETE", body?: unknown) {
  return apiRequest<ApiEnvelope<T>>(path, { method, body });
}

export function listMeasurementItems(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<MeasurementItem[]>(
    `${settlementPath(projectId)}/items${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createMeasurementItem(projectId: string, input: MeasurementItemInput) {
  return write<MeasurementItem>(
    `${settlementPath(projectId)}/items`,
    "POST",
    input,
  );
}

export function updateMeasurementItem(projectId: string, itemId: string, input: Partial<MeasurementItemInput>) {
  return write<MeasurementItem>(
    `${settlementPath(projectId)}/items/${encodeURIComponent(itemId)}`,
    "PATCH",
    input,
  );
}

export function deleteMeasurementItem(projectId: string, itemId: string) {
  return write<MeasurementItem>(
    `${settlementPath(projectId)}/items/${encodeURIComponent(itemId)}`,
    "DELETE",
  );
}

export function listMeasurements(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<Measurement[]>(
    `${settlementPath(projectId)}/measurements${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createMeasurement(projectId: string, input: MeasurementCreate) {
  return write<Measurement>(`${settlementPath(projectId)}/measurements`, "POST", input);
}

export function updateMeasurement(projectId: string, measurementId: string, input: Record<string, unknown>) {
  return write<Measurement>(
    `${settlementPath(projectId)}/measurements/${encodeURIComponent(measurementId)}`,
    "PATCH",
    input,
  );
}

export function deleteMeasurement(projectId: string, measurementId: string) {
  return write<Measurement>(
    `${settlementPath(projectId)}/measurements/${encodeURIComponent(measurementId)}`,
    "DELETE",
  );
}

export function measurementAction(
  projectId: string,
  measurementId: string,
  action: string,
  body: OperationInput | Record<string, unknown> = {},
) {
  return write<Measurement>(
    `${settlementPath(projectId)}/measurements/${encodeURIComponent(measurementId)}/${action}`,
    "POST",
    body,
  );
}

export function listAdvances(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<Advance[]>(
    `${settlementPath(projectId)}/advances${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createAdvance(projectId: string, input: AdvanceInput) {
  return write<Advance>(`${settlementPath(projectId)}/advances`, "POST", input);
}

export function updateAdvance(projectId: string, advanceId: string, input: Partial<AdvanceInput>) {
  return write<Advance>(
    `${settlementPath(projectId)}/advances/${encodeURIComponent(advanceId)}`,
    "PATCH",
    input,
  );
}

export function listRetentions(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<RetentionPolicy[]>(
    `${settlementPath(projectId)}/retentions${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createRetention(projectId: string, input: RetentionPolicyInput) {
  return write<RetentionPolicy>(`${settlementPath(projectId)}/retentions`, "POST", input);
}

export function listReleases(projectId: string, policyId: string, page: PageQuery = {}) {
  return apiGetEnvelope<RetentionRelease[]>(
    `${settlementPath(projectId)}/retentions/${encodeURIComponent(policyId)}/releases${query({
      page: page.page,
      limit: page.limit,
    })}`,
  );
}

export function createRelease(projectId: string, policyId: string, input: ReleaseInput, operator = "") {
  return write<RetentionRelease>(
    `${settlementPath(projectId)}/retentions/${encodeURIComponent(policyId)}/releases${query({ operator })}`,
    "POST",
    input,
  );
}

export function releaseAction(
  projectId: string,
  releaseId: string,
  action: string,
  body: OperationInput | ReviewInput | Record<string, unknown> = {},
) {
  return write<RetentionRelease>(
    `${settlementPath(projectId)}/releases/${encodeURIComponent(releaseId)}/${action}`,
    "POST",
    body,
  );
}

export function listSettlements(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<Settlement[]>(
    `${settlementPath(projectId)}/settlements${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createSettlement(projectId: string, input: SettlementCreate) {
  return write<Settlement>(`${settlementPath(projectId)}/settlements`, "POST", input);
}

export function updateSettlement(projectId: string, settlementId: string, input: Record<string, unknown>) {
  return write<Settlement>(
    `${settlementPath(projectId)}/settlements/${encodeURIComponent(settlementId)}`,
    "PATCH",
    input,
  );
}

export function deleteSettlement(projectId: string, settlementId: string) {
  return write<Settlement>(
    `${settlementPath(projectId)}/settlements/${encodeURIComponent(settlementId)}`,
    "DELETE",
  );
}

export function settlementAction(
  projectId: string,
  settlementId: string,
  action: string,
  body: OperationInput | Record<string, unknown> = {},
) {
  return write<Settlement>(
    `${settlementPath(projectId)}/settlements/${encodeURIComponent(settlementId)}/${action}`,
    "POST",
    body,
  );
}

export function listInvoices(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<Invoice[]>(
    `${settlementPath(projectId)}/invoices${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createInvoice(projectId: string, input: InvoiceCreate) {
  return write<Invoice>(`${settlementPath(projectId)}/invoices`, "POST", input);
}

export function verifyInvoice(projectId: string, invoiceId: string, body: Record<string, unknown>) {
  return write<Invoice>(
    `${settlementPath(projectId)}/invoices/${encodeURIComponent(invoiceId)}/verify`,
    "POST",
    body,
  );
}

export function deleteInvoice(projectId: string, invoiceId: string) {
  return write<Invoice>(
    `${settlementPath(projectId)}/invoices/${encodeURIComponent(invoiceId)}`,
    "DELETE",
  );
}

export function listPayments(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<PaymentApplication[]>(
    `${settlementPath(projectId)}/payments${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createPayment(projectId: string, input: PaymentCreate) {
  return write<PaymentApplication>(
    `${settlementPath(projectId)}/payments`,
    "POST",
    input,
  );
}

export function updatePayment(projectId: string, paymentId: string, input: Record<string, unknown>) {
  return write<PaymentApplication>(
    `${settlementPath(projectId)}/payments/${encodeURIComponent(paymentId)}`,
    "PATCH",
    input,
  );
}

export function deletePayment(projectId: string, paymentId: string) {
  return write<PaymentApplication>(
    `${settlementPath(projectId)}/payments/${encodeURIComponent(paymentId)}`,
    "DELETE",
  );
}

export function paymentAction(
  projectId: string,
  paymentId: string,
  action: string,
  body: OperationInput | Record<string, unknown> = {},
) {
  return write<PaymentApplication>(
    `${settlementPath(projectId)}/payments/${encodeURIComponent(paymentId)}/${action}`,
    "POST",
    body,
  );
}

export function getSettlementStatistics(projectId: string) {
  return apiGetEnvelope<SettlementStatistics>(`${settlementPath(projectId)}/statistics`);
}

export function getSettlementWarnings(projectId: string) {
  return apiGetEnvelope<SettlementWarning[]>(`${settlementPath(projectId)}/warnings`);
}

export function listSettlementEvents(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<StatusEvent[]>(
    `${settlementPath(projectId)}/events${query({ page: page.page, limit: page.limit })}`,
  );
}

