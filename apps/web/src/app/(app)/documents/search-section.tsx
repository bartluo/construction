"use client";

/** 资料检索分区：多条件组合检索，命中结果只读展示，不触发任何写操作。 */

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  describeApiError,
  listDocumentLinks,
  searchDocumentRecords,
  type DocumentLink,
  type DocumentRecord,
  type DocumentSearchInput,
} from "@/lib/api-client";

import { confidentialityOf, labelOf, type SectionProps } from "./types";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

interface SearchForm {
  keyword: string;
  category_id: string;
  status: string;
  confidentiality: string;
  responsible_dept: string;
  keyword_tag: string;
  doc_date_from: string;
  doc_date_to: string;
}

const EMPTY_FORM: SearchForm = {
  keyword: "",
  category_id: "",
  status: "",
  confidentiality: "",
  responsible_dept: "",
  keyword_tag: "",
  doc_date_from: "",
  doc_date_to: "",
};

const STATUS_OPTIONS = [
  { value: "draft", label: "草稿" },
  { value: "submitted", label: "已提交" },
  { value: "reviewing", label: "审核中" },
  { value: "approved", label: "已通过" },
  { value: "rejected", label: "已退回" },
  { value: "archived", label: "已归档" },
  { value: "voided", label: "已作废" },
] as const;

const CONFIDENTIALITY_OPTIONS = [
  { value: "public", label: "公开" },
  { value: "internal", label: "内部" },
  { value: "confidential", label: "秘密" },
  { value: "secret", label: "机密" },
] as const;

function toPayload(form: SearchForm): DocumentSearchInput {
  const payload: DocumentSearchInput = {
    keyword: form.keyword.trim(),
    responsible_dept: form.responsible_dept.trim(),
    keyword_tag: form.keyword_tag.trim(),
  };
  if (form.category_id) payload.category_id = form.category_id;
  if (form.status) payload.status = form.status;
  if (form.confidentiality) payload.confidentiality = form.confidentiality;
  if (form.doc_date_from) payload.doc_date_from = form.doc_date_from;
  if (form.doc_date_to) payload.doc_date_to = form.doc_date_to;
  return payload;
}

export function DocumentSearchSection({ projectId, data, saving }: SectionProps) {
  const [form, setForm] = useState<SearchForm>(EMPTY_FORM);
  const [results, setResults] = useState<DocumentRecord[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [links, setLinks] = useState<Record<string, DocumentLink[]>>({});
  const [linkError, setLinkError] = useState<unknown>(null);
  const [linkLoadingId, setLinkLoadingId] = useState("");

  function update(name: keyof SearchForm, value: string) {
    setForm((current) => ({ ...current, [name]: value }));
  }

  async function runSearch() {
    if (searching || saving) return;
    setSearching(true);
    setError(null);
    setLinks({});
    setLinkError(null);
    try {
      const result = await searchDocumentRecords(projectId, toPayload(form));
      setResults(result.data);
    } catch (cause) {
      setError(cause);
    } finally {
      setSearching(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void runSearch();
  }

  async function loadLinks(record: DocumentRecord) {
    if (searching || saving || linkLoadingId) return;
    setLinkLoadingId(record.id);
    setLinkError(null);
    try {
      const result = await listDocumentLinks(projectId, record.id);
      setLinks((current) => ({ ...current, [record.id]: result.data }));
    } catch (cause) {
      setLinkError(cause);
    } finally {
      setLinkLoadingId("");
    }
  }

  return (
    <section role="region" aria-label="资料检索" className="space-y-3 rounded-lg border p-4">
      <div>
        <h2 className="text-lg font-semibold">资料检索</h2>
        <p className="text-sm text-muted-foreground">
          按关键字、分类、状态、密级、责任部门、主题词与资料日期组合检索，条件之间为“且”关系。
        </p>
      </div>

      <form aria-label="资料检索条件" className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4" onSubmit={submit}>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">关键字</span>
          <input
            aria-label="关键字"
            className={FIELD_CLASS}
            value={form.keyword}
            placeholder="名称、编号或编码"
            onChange={(event) => update("keyword", event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">资料分类</span>
          <select
            aria-label="资料分类"
            className={FIELD_CLASS}
            value={form.category_id}
            onChange={(event) => update("category_id", event.target.value)}
          >
            <option value="">全部分类</option>
            {data.categories.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">审批状态</span>
          <select
            aria-label="审批状态"
            className={FIELD_CLASS}
            value={form.status}
            onChange={(event) => update("status", event.target.value)}
          >
            <option value="">全部状态</option>
            {STATUS_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">密级</span>
          <select
            aria-label="密级"
            className={FIELD_CLASS}
            value={form.confidentiality}
            onChange={(event) => update("confidentiality", event.target.value)}
          >
            <option value="">全部密级</option>
            {CONFIDENTIALITY_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">责任部门</span>
          <input
            aria-label="责任部门"
            className={FIELD_CLASS}
            value={form.responsible_dept}
            onChange={(event) => update("responsible_dept", event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">主题词</span>
          <input
            aria-label="主题词"
            className={FIELD_CLASS}
            value={form.keyword_tag}
            onChange={(event) => update("keyword_tag", event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">资料日期起</span>
          <input
            aria-label="资料日期起"
            type="date"
            className={FIELD_CLASS}
            value={form.doc_date_from}
            onChange={(event) => update("doc_date_from", event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">资料日期止</span>
          <input
            aria-label="资料日期止"
            type="date"
            className={FIELD_CLASS}
            value={form.doc_date_to}
            onChange={(event) => update("doc_date_to", event.target.value)}
          />
        </label>
        <div className="flex items-end gap-2">
          <Button type="submit" disabled={searching || saving}>
            {searching ? "检索中…" : "检索"}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={searching || saving}
            onClick={() => {
              setForm(EMPTY_FORM);
              setResults(null);
              setLinks({});
              setError(null);
              setLinkError(null);
            }}
          >
            清空条件
          </Button>
        </div>
      </form>

      {searching ? <p role="status">正在检索资料…</p> : null}
      {error !== null ? (
        <p role="alert" className="text-destructive">
          检索失败：{errorText(error)}{" "}
          <Button type="button" disabled={searching} onClick={() => void runSearch()}>
            重试
          </Button>
        </p>
      ) : null}
      {linkError !== null ? (
        <p role="alert" className="text-destructive">
          关联信息加载失败：{errorText(linkError)}
        </p>
      ) : null}

      {results === null ? (
        <p className="text-sm text-muted-foreground">设置条件后点击“检索”，结果将在此展示。</p>
      ) : results.length === 0 ? (
        <p className="text-sm text-muted-foreground">没有符合条件的资料，可放宽条件后重试。</p>
      ) : (
        <div className="overflow-x-auto">
          <p role="status" className="text-sm text-muted-foreground">
            {`共检索到 ${results.length} 条资料`}
          </p>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-2">资料编号</th>
                <th>名称</th>
                <th>分类</th>
                <th>密级</th>
                <th>责任部门</th>
                <th>资料日期</th>
                <th>状态</th>
                <th>关联</th>
              </tr>
            </thead>
            <tbody>
              {results.map((record) => (
                <tr key={record.id} className="border-b">
                  <td className="py-2">{record.doc_number}</td>
                  <td>{record.name}</td>
                  <td>{record.category_name || "—"}</td>
                  <td>{confidentialityOf(record.confidentiality)}</td>
                  <td>{record.responsible_dept || "—"}</td>
                  <td>{record.doc_date || "—"}</td>
                  <td>{labelOf(record.status)}</td>
                  <td>
                    <Button
                      type="button"
                      variant="outline"
                      aria-label={`查看关联-${record.id}`}
                      disabled={searching || saving || linkLoadingId !== ""}
                      onClick={() => loadLinks(record)}
                    >
                      {linkLoadingId === record.id ? "加载中…" : "查看关联"}
                    </Button>
                    {links[record.id] ? (
                      <span aria-label={`关联信息-${record.id}`} className="ml-2 text-muted-foreground">
                        {links[record.id].length
                          ? links[record.id]
                              .map((link) =>
                                link.exists
                                  ? `${link.module_label}：${link.code} ${link.name}`.trim()
                                  : `${link.module_label}：上游记录已不存在`,
                              )
                              .join("；")
                          : "无跨模块关联"}
                      </span>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
