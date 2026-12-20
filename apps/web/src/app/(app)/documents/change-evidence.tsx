"use client";

/** 工程资料 ↔ 工程变更只读证据组件：资料详情「关联工程变更」列表。 */

import Link from "next/link";
import { useEffect, useState } from "react";

import { getDocumentChangeRecords, type DocumentChangeLink } from "@/lib/api-client";
import { CHANGE_STATUS_OPTIONS, CHANGE_TYPE_OPTIONS } from "@/lib/change-api";

function optionLabel(options: readonly { value: string; label: string }[], value: string) {
  return options.find((item) => item.value === value)?.label ?? (value || "—");
}

function changeDetailHref(projectId: string, changeId: string): string {
  return `/changes?projectId=${encodeURIComponent(projectId)}&changeId=${encodeURIComponent(changeId)}`;
}

/** 资料详情关联工程变更：未被引用、查询失败与关联记录不可用严格区分。 */
export function SourceChangeCard({
  projectId,
  documentId,
}: {
  projectId: string;
  documentId: string;
}) {
  const [records, setRecords] = useState<DocumentChangeLink[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    if (!projectId || !documentId) {
      setRecords([]);
      setError("");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    setRecords([]);
    getDocumentChangeRecords(projectId, documentId)
      .then((result) => {
        if (current) setRecords(result.data);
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
    <section aria-label="关联工程变更" className="space-y-2 rounded border p-3 text-sm">
      <h3 className="font-medium">关联工程变更</h3>
      <p className="text-muted-foreground">按工程变更已保存的资料引用反向查询，只读展示，不改变变更审批状态。</p>
      {loading ? <p role="status">正在加载关联工程变更…</p> : null}
      {!loading && error ? (
        <p role="alert" className="text-destructive">
          关联工程变更加载失败：{error}
        </p>
      ) : null}
      {!loading && !error && records.length === 0 ? (
        <p className="text-muted-foreground">该资料未被任何工程变更引用。</p>
      ) : null}
      {!loading && !error && records.length > 0 ? (
        <ul className="space-y-2">
          {records.map((item) => (
            <li key={item.change_id} className="rounded border p-2">
              <Link
                className="text-primary underline"
                href={changeDetailHref(projectId, item.change_id)}
              >
                {`${item.code || item.change_id} ${item.title}`.trim()}
              </Link>
              <dl className="grid grid-cols-[6rem_1fr] gap-x-3 gap-y-1">
                <dt className="text-muted-foreground">变更编号</dt>
                <dd>{item.code || "—"}</dd>
                <dt className="text-muted-foreground">变更标题</dt>
                <dd>{item.title || "—"}</dd>
                <dt className="text-muted-foreground">变更类型</dt>
                <dd>{optionLabel(CHANGE_TYPE_OPTIONS, item.change_type)}</dd>
                <dt className="text-muted-foreground">当前状态</dt>
                <dd>{optionLabel(CHANGE_STATUS_OPTIONS, item.status)}</dd>
                <dt className="text-muted-foreground">提出日期</dt>
                <dd>{item.proposed_on ?? "—"}</dd>
              </dl>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
