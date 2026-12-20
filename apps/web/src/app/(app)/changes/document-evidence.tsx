"use client";

/** 工程变更 ↔ 工程资料只读证据组件：变更详情「关联工程资料」摘要卡片。 */

import Link from "next/link";
import { useEffect, useState } from "react";

import { getChangeDetail, type DocumentAttachmentSummary } from "@/lib/change-api";

import { labelOf } from "./types";

function documentDetailHref(projectId: string, documentId: string): string {
  return `/documents?projectId=${encodeURIComponent(projectId)}&documentId=${encodeURIComponent(documentId)}`;
}

/** 变更详情关联工程资料：多份资料、空状态、加载失败与资料不可用严格区分。 */
export function ChangeDocumentEvidenceCard({
  projectId,
  changeId,
}: {
  projectId: string;
  changeId: string;
}) {
  const [documents, setDocuments] = useState<DocumentAttachmentSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    if (!projectId || !changeId) {
      setDocuments([]);
      setError("");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    setDocuments([]);
    getChangeDetail(projectId, changeId)
      .then((result) => {
        if (current) setDocuments(result.data.documents ?? []);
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
  }, [projectId, changeId]);

  return (
    <section aria-label="关联工程资料" className="space-y-2 rounded border p-3 text-sm">
      <h3 className="font-medium">关联工程资料</h3>
      <p className="text-muted-foreground">只读引用工程资料档案，不复制档案记录，也不代表资料审批或归档状态。</p>
      {loading ? <p role="status">正在加载关联工程资料…</p> : null}
      {!loading && error ? (
        <p role="alert" className="text-destructive">
          关联工程资料加载失败：{error}
        </p>
      ) : null}
      {!loading && !error && documents.length === 0 ? (
        <p className="text-muted-foreground">该工程变更未关联工程资料。</p>
      ) : null}
      {!loading && !error && documents.length > 0 ? (
        <ul className="space-y-2">
          {documents.map((item) => (
            <li key={item.document_id} className="rounded border p-2">
              {item.available ? (
                <Link
                  className="text-primary underline"
                  href={documentDetailHref(projectId, item.document_id)}
                >
                  {`${item.document_code} ${item.document_name}`}
                </Link>
              ) : (
                <p role="alert" className="text-destructive">
                  {`资料不可用：${item.document_code || item.document_id}`}
                </p>
              )}
              <dl className="grid grid-cols-[6rem_1fr] gap-x-3 gap-y-1">
                <dt className="text-muted-foreground">资料编号</dt>
                <dd>{item.document_code || "—"}</dd>
                <dt className="text-muted-foreground">资料名称</dt>
                <dd>{item.document_name || "—"}</dd>
                <dt className="text-muted-foreground">资料分类</dt>
                <dd>{item.available ? item.category_name || "—" : "不可用"}</dd>
                <dt className="text-muted-foreground">资料状态</dt>
                <dd>{item.available ? labelOf(item.status) : "不可用"}</dd>
                <dt className="text-muted-foreground">归档状态</dt>
                <dd>
                  {item.available
                    ? item.archived
                      ? `已归档${item.archived_date ? `（${item.archived_date}）` : ""}`
                      : "未归档"
                    : "不可用"}
                </dd>
                <dt className="text-muted-foreground">附件数量</dt>
                <dd>{item.available ? item.attachment_count : "不可用"}</dd>
              </dl>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
