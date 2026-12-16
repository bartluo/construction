"use client";

/** 文件版本管理分区：真实上传落盘 → 登记版本 → 版本历史只追加展示。 */

import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  addDocumentVersion,
  describeApiError,
  listDocumentVersions,
  uploadDocumentFile,
  type DocumentAttachment,
  type DocumentVersion,
} from "@/lib/api-client";

import { labelOf, type SectionProps } from "./types";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";

// 审批通过后后端拒绝新增版本，前端按钮同步禁用，避免无效请求。
const FROZEN_STATUSES = ["approved", "archived", "voided"];

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

function formatSize(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

/** 浏览器端读取文件为 base64，与服务端 JSON 上传接口对应。 */
function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result ?? "");
      resolve(text.slice(text.indexOf(",") + 1));
    };
    reader.onerror = () => reject(new Error("文件读取失败"));
    reader.readAsDataURL(file);
  });
}

export function DocumentVersionSection({ projectId, data, saving, run }: SectionProps) {
  const [documentId, setDocumentId] = useState("");
  const [versions, setVersions] = useState<DocumentVersion[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(false);
  const [versionsError, setVersionsError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [attachment, setAttachment] = useState<DocumentAttachment | null>(null);
  const [changeNote, setChangeNote] = useState("");
  const [operator, setOperator] = useState("");
  const [uploading, setUploading] = useState(false);
  const [formError, setFormError] = useState("");
  const uploadingRef = useRef(false);

  // 项目切换或档案列表变化时，保证选中的档案仍属于当前项目。
  useEffect(() => {
    setDocumentId((value) => (data.documents.some((item) => item.id === value) ? value : ""));
    setAttachment(null);
    setChangeNote("");
    setFormError("");
  }, [data.documents]);

  useEffect(() => {
    if (!projectId || !documentId) {
      setVersions([]);
      setVersionsError(null);
      return;
    }
    let current = true;
    setVersionsLoading(true);
    setVersionsError(null);
    listDocumentVersions(projectId, documentId)
      .then((result) => {
        if (current) setVersions(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setVersionsError(cause);
      })
      .finally(() => {
        if (current) setVersionsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, documentId, refresh]);

  const record = data.documents.find((item) => item.id === documentId);
  const frozen = record ? FROZEN_STATUSES.includes(record.status) : false;

  async function handleUpload(file: File) {
    if (uploadingRef.current) return;
    uploadingRef.current = true;
    setUploading(true);
    setFormError("");
    try {
      const content = await readAsBase64(file);
      const uploaded = await uploadDocumentFile(projectId, {
        name: file.name,
        content_type: file.type || "application/octet-stream",
        content_base64: content,
      });
      // 仅当服务端确认已落盘后才允许登记版本
      setAttachment(uploaded);
    } catch (cause: unknown) {
      setAttachment(null);
      setFormError(`上传失败：${errorText(cause)}`);
    } finally {
      uploadingRef.current = false;
      setUploading(false);
    }
  }

  async function handleSubmit() {
    if (!documentId) return;
    if (!attachment) {
      setFormError("请先上传文件");
      return;
    }
    if (changeNote.trim() === "") {
      setFormError("请填写变更说明");
      return;
    }
    const ok = await run(
      () =>
        addDocumentVersion(projectId, documentId, {
          attachments: [attachment],
          change_note: changeNote.trim(),
          operator: operator.trim(),
        }),
      "文件版本已登记",
    );
    if (ok) {
      setAttachment(null);
      setChangeNote("");
      setRefresh((value) => value + 1);
    }
  }

  const documentOptions = data.documents.map((item) => ({
    value: item.id,
    label: `${item.doc_number} ${item.name}`,
  }));

  return (
    <section role="region" aria-label="文件版本管理" className="space-y-3 rounded-lg border p-4">
      <div>
        <h2 className="text-lg font-semibold">文件版本管理</h2>
        <p className="text-sm text-muted-foreground">
          历史版本只追加不覆盖；审批通过、已归档或已作废的资料不允许再新增版本。
        </p>
      </div>

      <p role="note" className="rounded border border-amber-500 bg-amber-50 p-2 text-sm text-amber-950">
        文件保存于项目内部存储目录，仅用于项目内部管理，不构成法定档案验收。
      </p>

      <label className="flex flex-col gap-1 text-sm sm:max-w-md">
        <span className="text-muted-foreground">选择资料</span>
        <select
          aria-label="选择资料"
          className={FIELD_CLASS}
          value={documentId}
          disabled={saving}
          onChange={(event) => setDocumentId(event.target.value)}
        >
          <option value="">请选择资料</option>
          {documentOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      {record ? (
        <p className="text-sm text-muted-foreground">
          {`当前版本 V${record.current_version}，资料状态：${labelOf(record.status)}`}
        </p>
      ) : null}

      {documentId ? (
        <form
          aria-label="文件版本新增表单"
          className="space-y-2 rounded border p-3"
          onSubmit={(event) => {
            event.preventDefault();
            void handleSubmit();
          }}
        >
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-muted-foreground">选择文件</span>
            <input
              type="file"
              aria-label="选择文件"
              className="text-sm"
              disabled={saving || uploading || frozen}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void handleUpload(file);
              }}
            />
          </label>
          {uploading ? <p role="status">正在上传文件…</p> : null}
          {attachment ? (
            <p className="text-sm text-emerald-700">
              {`已上传：${attachment.file.name}（${formatSize(attachment.file.size)}，SHA256 ${attachment.file.sha256.slice(0, 12)}…）`}
            </p>
          ) : null}

          <div className="grid gap-2 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">
                变更说明<span className="text-destructive"> *</span>
              </span>
              <input
                aria-label="变更说明"
                className={FIELD_CLASS}
                required
                value={changeNote}
                disabled={saving}
                onChange={(event) => {
                  setChangeNote(event.target.value);
                  setFormError("");
                }}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">操作人（演示）</span>
              <input
                aria-label="操作人（演示）"
                className={FIELD_CLASS}
                value={operator}
                disabled={saving}
                onChange={(event) => setOperator(event.target.value)}
              />
            </label>
          </div>

          {formError ? (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          ) : null}

          <Button type="submit" size="sm" disabled={saving || uploading || frozen || !attachment}>
            {saving ? "提交中…" : "登记版本"}
          </Button>
          {frozen ? (
            <p className="text-sm text-muted-foreground">该资料已锁定，不能再新增文件版本。</p>
          ) : null}
        </form>
      ) : null}

      {documentId && versionsLoading ? <p role="status">正在加载版本历史…</p> : null}
      {documentId && !versionsLoading && versionsError !== null ? (
        <p role="alert" className="text-destructive">
          版本历史加载失败：{errorText(versionsError)}{" "}
          <Button type="button" size="sm" disabled={saving} onClick={() => setRefresh((v) => v + 1)}>
            重试
          </Button>
        </p>
      ) : null}
      {documentId && !versionsLoading && versionsError === null && versions.length === 0 ? (
        <p className="text-sm text-muted-foreground">该资料暂无登记版本。</p>
      ) : null}

      {documentId && versions.length > 0 ? (
        <div className="overflow-x-auto">
          <table aria-label="版本历史" className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b text-left">
                <th className="p-2 font-medium">版本</th>
                <th className="p-2 font-medium">文件</th>
                <th className="p-2 font-medium">变更说明</th>
                <th className="p-2 font-medium">操作人</th>
                <th className="p-2 font-medium">登记时间</th>
              </tr>
            </thead>
            <tbody>
              {versions.map((version) => (
                <tr key={version.id} className="border-b">
                  <td className="p-2 align-top">{`V${version.version_no}`}</td>
                  <td className="p-2 align-top">
                    {version.attachments.length
                      ? version.attachments
                          .map((item) => `${item.file.name}（${formatSize(item.file.size)}）`)
                          .join("、")
                      : "—"}
                  </td>
                  <td className="p-2 align-top">{version.change_note || "—"}</td>
                  <td className="p-2 align-top">{version.operator || "—"}</td>
                  <td className="p-2 align-top">{version.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
