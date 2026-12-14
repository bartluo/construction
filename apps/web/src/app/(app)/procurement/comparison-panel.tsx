"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { describeApiError, getProcurementComparison, type Comparison } from "@/lib/api-client";

import { formatMoney, formatQuantity } from "./shared";

interface ComparisonPanelProps {
  projectId: string;
  inquiryId: string;
  onClose: () => void;
}

/**
 * 多供应商比价：按采购申请明细逐行对照，单价与计量单位来自后端，
 * 前端不做合并或跨物料比较；最低总价仅作参考标注。
 */
export function ComparisonPanel({ projectId, inquiryId, onClose }: ComparisonPanelProps) {
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    getProcurementComparison(projectId, inquiryId)
      .then((result) => {
        if (current) setComparison(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setError(cause);
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, inquiryId, refresh]);

  const suppliers = comparison?.quotes ?? [];

  return (
    <section aria-label="报价比较" className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-medium">
          报价比较{comparison ? ` · ${comparison.inquiry_code}` : ""}
        </h3>
        <div className="flex gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => setRefresh((v) => v + 1)}>
            刷新
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            关闭
          </Button>
        </div>
      </div>

      {loading ? <p role="status">正在加载比价结果…</p> : null}
      {error !== null ? (
        <p role="alert" className="text-destructive">
          比价结果加载失败：{describeApiError(error).description}
          <Button type="button" variant="outline" size="sm" onClick={() => setRefresh((v) => v + 1)}>
            重试
          </Button>
        </p>
      ) : null}
      {!loading && !error && suppliers.length === 0 ? (
        <p className="text-sm text-muted-foreground">该询价尚无供应商报价，无法比较。</p>
      ) : null}

      {comparison && suppliers.length > 0 ? (
        <>
          <div className="overflow-x-auto rounded border">
            <table className="w-full text-sm">
              <caption className="sr-only">供应商报价总额对照</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">供应商</th>
                  <th className="px-3 py-2 text-right font-medium">报价总额</th>
                  <th className="px-3 py-2 text-right font-medium">交货周期</th>
                  <th className="px-3 py-2 text-left font-medium">报价有效期</th>
                  <th className="px-3 py-2 text-right font-medium">已报价明细</th>
                  <th className="px-3 py-2 text-right font-medium">版本</th>
                </tr>
              </thead>
              <tbody>
                {suppliers.map((quote) => (
                  <tr key={quote.quote_id} className="border-t">
                    <td className="px-3 py-2">
                      {quote.supplier_name}
                      {comparison.lowest_total_quote_id === quote.quote_id ? (
                        <span className="ml-2 text-xs text-muted-foreground">（最低总价，仅供参考）</span>
                      ) : null}
                    </td>
                    <td className="px-3 py-2 text-right">{formatMoney(quote.total_amount)}</td>
                    <td className="px-3 py-2 text-right">{quote.delivery_days} 天</td>
                    <td className="px-3 py-2">{quote.valid_until}</td>
                    <td className="px-3 py-2 text-right">{quote.priced_lines}</td>
                    <td className="px-3 py-2 text-right">{quote.revision}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="overflow-x-auto rounded border">
            <table className="w-full text-sm">
              <caption className="sr-only">按明细的分项单价对照</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">明细</th>
                  {suppliers.map((quote) => (
                    <th key={quote.quote_id} className="px-3 py-2 text-left font-medium">
                      {quote.supplier_name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {comparison.rows.map((row) => (
                  <tr key={row.request_line_id} className="border-t">
                    <td className="px-3 py-2">
                      <div className="font-medium">
                        {row.line_no}. {row.name}
                      </div>
                      <div className="text-xs text-muted-foreground">
                        {row.specification || "无规格"} · 需求 {formatQuantity(row.quantity)} {row.unit}
                      </div>
                    </td>
                    {suppliers.map((quote) => {
                      const cell = row.suppliers.find((item) => item.supplier_id === quote.supplier_id);
                      return (
                        <td key={quote.quote_id} className="px-3 py-2 align-top">
                          {cell && cell.quoted === "true" ? (
                            <div className="text-xs">
                              <div>
                                单价 {formatMoney(cell.unit_price)} / {cell.unit}
                              </div>
                              <div>
                                数量 {formatQuantity(cell.quantity)} {cell.unit}
                              </div>
                              <div>金额 {formatMoney(cell.amount)}</div>
                              <div>
                                交货 {cell.delivery_days} 天 · 有效期 {cell.valid_until}
                              </div>
                            </div>
                          ) : (
                            <span className="text-xs text-muted-foreground">未报价</span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p role="note" className="text-xs text-muted-foreground">
            {comparison.rule}
          </p>
        </>
      ) : null}
    </section>
  );
}
