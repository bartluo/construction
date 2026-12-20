"use client";

/** 资料档案 ↔ 施工日志只读证据组件：来源日志选择器与来源日志摘要卡片。 */

import Link from "next/link";
import { useEffect, useState } from "react";

import { getDocumentSiteLog, type DocumentSiteLogBrief } from "@/lib/api-client";
import { listSiteLogs, type SiteLog } from "@/lib/site-log-api";

import type { FieldOption } from "./resource-section";

/** 施工日志选择入口：只加载当前项目的日志，失败时返回空并暴露真实错误。 */
export function useSiteLogOptions(projectId: string): {
  options: FieldOption[];
  error: string;
} {
  const [options, setOptions] = useState<FieldOption[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    if (!projectId) {
      setOptions([]);
      setError("");
      return;
    }
    setError("");
    listSiteLogs(projectId, { page: 1, limit: 100 })
      .then((result) => {
        if (!current) return;
        setOptions(
          result.data.items.map((item: SiteLog) => ({
            value: item.id,
            label: [item.log_no, item.log_date, item.construction_location]
              .filter(Boolean)
              .join(" "),
          })),
        );
      })
      .catch((cause: unknown) => {
        if (!current) return;
        setOptions([]);
        setError(cause instanceof Error ? cause.message : String(cause));
      });
    return () => {
      current = false;
    };
  }, [projectId]);

  return { options, error };
}

/** 资料详情来源施工日志：未关联、加载失败与无数据三种状态严格区分。 */
export function SourceSiteLogCard({
  projectId,
  documentId,
}: {
  projectId: string;
  documentId: string;
}) {
  const [brief, setBrief] = useState<DocumentSiteLogBrief | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    if (!projectId || !documentId) {
      setBrief(null);
      setError("");
      return;
    }
    setLoading(true);
    setError("");
    getDocumentSiteLog(projectId, documentId)
      .then((result) => {
        if (current) setBrief(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setError(cause instanceof Error ? cause.message : String(cause));
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, documentId]);

  return (
    <section aria-label="来源施工日志" className="space-y-2 rounded border p-3 text-sm">
      <h3 className="font-medium">来源施工日志</h3>
      {loading ? <p role="status">正在加载来源施工日志…</p> : null}
      {!loading && error ? (
        <p role="alert" className="text-destructive">
          来源施工日志加载失败：{error}
        </p>
      ) : null}
      {!loading && !error && brief === null ? (
        <p className="text-muted-foreground">该资料未关联施工日志。</p>
      ) : null}
      {!loading && !error && brief !== null ? (
        <>
          <dl className="grid grid-cols-[6rem_1fr] gap-x-3 gap-y-1">
            <dt className="text-muted-foreground">日志编号</dt>
            <dd>{brief.log_no || brief.log_id}</dd>
            <dt className="text-muted-foreground">施工日期</dt>
            <dd>{brief.log_date ?? "—"}</dd>
            <dt className="text-muted-foreground">施工部位</dt>
            <dd>{brief.construction_location || "—"}</dd>
            <dt className="text-muted-foreground">施工内容</dt>
            <dd>{brief.content_summary || "—"}</dd>
          </dl>
          <Link
            className="text-primary underline"
            href={`/site-logs?projectId=${encodeURIComponent(projectId)}&logId=${encodeURIComponent(brief.log_id)}`}
          >
            {`查看施工日志 ${brief.log_no || brief.log_id}`}
          </Link>
        </>
      ) : null}
    </section>
  );
}
