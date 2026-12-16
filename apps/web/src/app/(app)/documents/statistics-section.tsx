"use client";

/** 统计与预警分区：按状态/分类汇总项目资料，并展示内部管理预警。 */

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  describeApiError,
  getDocumentStatistics,
  listDocumentWarnings,
  type DocumentStatistics,
  type DocumentWarning,
} from "@/lib/api-client";

import type { SectionProps } from "./types";

const WARNING_LEVEL_LABELS: Record<string, string> = {
  info: "提示",
  warning: "关注",
  critical: "严重",
};

const WARNING_LEVEL_CLASS: Record<string, string> = {
  info: "text-muted-foreground",
  warning: "text-amber-700",
  critical: "text-destructive",
};

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function DocumentStatisticsSection({ projectId, saving, onRetry }: SectionProps) {
  const [stats, setStats] = useState<DocumentStatistics | null>(null);
  const [warnings, setWarnings] = useState<DocumentWarning[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setLoading(true);
    setError(null);
    Promise.all([getDocumentStatistics(projectId), listDocumentWarnings(projectId)])
      .then(([statistics, warningList]) => {
        if (!current) return;
        setStats(statistics.data);
        setWarnings(warningList.data);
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
  }, [projectId, refresh]);

  return (
    <section role="region" aria-label="统计与预警" className="space-y-4 rounded-lg border p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">统计与预警</h2>
          <p className="text-sm text-muted-foreground">
            统计与预警均为内部管理口径，不代表法定档案验收或合规结论。
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          disabled={loading || saving}
          onClick={() => {
            reload();
            onRetry?.();
          }}
        >
          {loading ? "统计中…" : "重新统计"}
        </Button>
      </div>

      {loading ? <p role="status">正在统计资料…</p> : null}
      {error !== null ? (
        <p role="alert" className="text-destructive">
          统计加载失败：{errorText(error)}{" "}
          <Button type="button" disabled={loading} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {!loading && error === null && stats ? (
        <>
          <dl aria-label="资料统计概览" className="grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">资料总数</dt>
              <dd className="text-xl font-semibold">{stats.total_documents}</dd>
            </div>
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">已审批未归档</dt>
              <dd className="text-xl font-semibold">{stats.pending_archive}</dd>
            </div>
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">归档完整率（内部）</dt>
              <dd className="text-xl font-semibold">
                {`${Math.round(stats.archive_completeness * 100)}%`}
              </dd>
            </div>
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">借阅逾期</dt>
              <dd className="text-xl font-semibold">{stats.overdue_borrows}</dd>
            </div>
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">收文待签收</dt>
              <dd className="text-xl font-semibold">{stats.pending_incoming}</dd>
            </div>
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">发文待确认</dt>
              <dd className="text-xl font-semibold">{stats.pending_outgoing}</dd>
            </div>
            <div className="rounded border p-3">
              <dt className="text-sm text-muted-foreground">文件版本附件数</dt>
              <dd className="text-xl font-semibold">{stats.version_files}</dd>
            </div>
          </dl>

          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <h3 className="text-base font-semibold">按审批状态</h3>
              <table aria-label="按审批状态统计" className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b">
                    <th className="py-2">状态</th>
                    <th>数量</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.by_status.map((item) => (
                    <tr key={item.key} className="border-b">
                      <td className="py-2">{item.label}</td>
                      <td>{item.count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div>
              <h3 className="text-base font-semibold">按资料分类</h3>
              {stats.by_category.length === 0 ? (
                <p className="text-sm text-muted-foreground">暂无已登记资料。</p>
              ) : (
                <table aria-label="按资料分类统计" className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b">
                      <th className="py-2">分类</th>
                      <th>数量</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.by_category.map((item) => (
                      <tr key={item.key} className="border-b">
                        <td className="py-2">{item.label}</td>
                        <td>{item.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </>
      ) : null}

      <div>
        <h3 className="text-base font-semibold">资料预警</h3>
        {!loading && error === null && warnings.length === 0 ? (
          <p className="text-sm text-muted-foreground">当前没有需要关注的资料预警。</p>
        ) : null}
        {warnings.length > 0 ? (
          <ul aria-label="资料预警列表" className="space-y-2">
            {warnings.map((item) => (
              <li key={item.code} className="rounded border p-3">
                <p className={`text-sm font-medium ${WARNING_LEVEL_CLASS[item.level] ?? ""}`}>
                  {`【${WARNING_LEVEL_LABELS[item.level] ?? item.level}】${item.title}（${item.count} 项）`}
                </p>
                <p className="text-sm text-muted-foreground">{item.detail}</p>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}
