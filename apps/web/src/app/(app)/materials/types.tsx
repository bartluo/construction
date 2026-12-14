/** 物料工作区共享的数据容器与展示组件。 */

import type { ReactNode } from "react";

import type { StatusTone } from "@/components/ui/status-badge";
import type {
  Material,
  MaterialAlert,
  MaterialCategory,
  MaterialIssue,
  MaterialReceipt,
  MaterialRequisition,
  MaterialReturn,
  MaterialStocktake,
  MaterialTransfer,
  MaterialsOverview,
  RequisitionSummary,
  Stock,
  StockMovement,
  UnitOfMeasure,
  Warehouse,
} from "@/lib/api-client";

export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface MaterialsData {
  overview: MaterialsOverview | null;
  categories: MaterialCategory[];
  units: UnitOfMeasure[];
  materials: Material[];
  warehouses: Warehouse[];
  stocks: Stock[];
  movements: StockMovement[];
  receipts: MaterialReceipt[];
  issues: MaterialIssue[];
  transfers: MaterialTransfer[];
  stocktakes: MaterialStocktake[];
  alerts: MaterialAlert[];
  requisitions: MaterialRequisition[];
  requisitionSummary: RequisitionSummary | null;
  returns: MaterialReturn[];
}

export const emptyMaterialsData: MaterialsData = {
  overview: null,
  categories: [],
  units: [],
  materials: [],
  warehouses: [],
  stocks: [],
  movements: [],
  receipts: [],
  issues: [],
  transfers: [],
  stocktakes: [],
  alerts: [],
  requisitions: [],
  requisitionSummary: null,
  returns: [],
};

export const MATERIAL_SECTIONS = [
  "物料总览",
  "物料档案",
  "分类与单位",
  "仓库管理",
  "库存查询",
  "入库管理",
  "出库管理",
  "仓库调拨",
  "库存盘点",
  "库存预警",
  "项目领用与退库",
  "库存流水",
] as const;

export type MaterialSectionName = (typeof MATERIAL_SECTIONS)[number];

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
  error?: unknown;
}

export interface StatItem {
  label: string;
  value: string;
}

export function StatCard({ label, value }: StatItem) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
    </div>
  );
}

export interface BadgeLike {
  tone: StatusTone;
  label: string;
}

export function badge(
  toneMap: Record<string, StatusTone>,
  labelMap: Record<string, string>,
  key: string | undefined,
): BadgeLike {
  const value = key ?? "";
  return { tone: toneMap[value] ?? "neutral", label: labelMap[value] ?? value ?? "未知" };
}

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2 text-sm">
      <span className="min-w-24 shrink-0 text-muted-foreground">{label}</span>
      <span className="break-all">{children}</span>
    </div>
  );
}

export function DetailPanel({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div role="region" aria-label={title} className="space-y-3 rounded-lg border p-4">
      <div className="flex items-center justify-between">
        <h3 className="font-medium">{title}</h3>
        <button
          type="button"
          onClick={onClose}
          className="text-sm text-muted-foreground underline"
        >
          关闭详情
        </button>
      </div>
      {children}
    </div>
  );
}
