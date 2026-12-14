"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { DataTable } from "@/components/ui/data-table";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { describeApiError, listProjects, getProject, createProject, updateProject, listProjectMembers, addProjectMember, updateProjectMember, removeProjectMember, type Project, type ProjectInput, type ProjectMember, type ProjectMemberInput } from "@/lib/api-client";

const blankProject: ProjectInput = { code: "", name: "", status: "planning", start_date: null, end_date: null, description: null };
const blankMember: ProjectMemberInput = { name: "", role: "member", status: "active" };
const fieldClass = "rounded border bg-background px-3 py-2 text-sm";

export function ProjectWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [search, setSearch] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState<Project | null>(null);
  const selectedId = selected?.id;
  const [detailId, setDetailId] = useState<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<unknown>(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<ProjectInput>(blankProject);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [memberSearch, setMemberSearch] = useState("");
  const [submittedMemberSearch, setSubmittedMemberSearch] = useState("");
  const [memberLoading, setMemberLoading] = useState(false);
  const [memberError, setMemberError] = useState<unknown>(null);
  const [memberForm, setMemberForm] = useState<ProjectMemberInput>(blankMember);
  const [actionError, setActionError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [memberRefresh, setMemberRefresh] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    listProjects({ search: submittedSearch, status, page, limit: 10 }).then((result) => {
      if (!current) return;
      setProjects(result.data);
      setTotalPages(result.page?.total_pages ?? (result.page?.total ? Math.ceil(result.page.total / 10) : page));
      setHasMore(result.page?.has_more ?? (result.page?.total_pages !== undefined ? page < result.page.total_pages : false));
    }).catch((cause: unknown) => { if (current) setError(cause); }).finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [submittedSearch, status, page, refresh]);

  const loadDetail = useCallback((id: string) => {
    setDetailId(id);
    setDetailLoading(true);
    setDetailError(null);
    getProject(id).then((result) => setSelected(result.data)).catch(setDetailError).finally(() => setDetailLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    let current = true;
    setMemberLoading(true);
    setMemberError(null);
    listProjectMembers(selectedId, submittedMemberSearch).then((result) => { if (current) setMembers(result.data); }).catch((cause: unknown) => { if (current) setMemberError(cause); }).finally(() => { if (current) setMemberLoading(false); });
    return () => { current = false; };
  }, [selectedId, submittedMemberSearch, memberRefresh]);

  async function saveProject(event: FormEvent) {
    event.preventDefault();
    setSaving(true); setActionError(null);
    try {
      const result = editing && selected ? await updateProject(selected.id, form) : await createProject(form);
      setSelected(result.data); setEditing(false); setRefresh((value) => value + 1);
    } catch (cause) { setActionError(cause); } finally { setSaving(false); }
  }

  async function runMemberAction(action: () => Promise<unknown>) {
    setSaving(true); setActionError(null);
    try { await action(); setMemberRefresh((value) => value + 1); }
    catch (cause) { setActionError(cause); }
    finally { setSaving(false); }
  }

  return <div className="space-y-5">
    <PageHeader title="项目管理" description="项目台账、基本信息和项目成员" />
    <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
      <strong>演示界面 · 临时数据</strong>：数据可能随服务重启消失。本页面没有真实身份认证或授权；界面可见不代表拥有服务端权限，所有操作以 API 实际响应为准。
    </div>
    <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); setPage(1); setSubmittedSearch(search.trim()); }}>
      <input aria-label="搜索项目" className={fieldClass} value={search} onChange={(event) => setSearch(event.target.value)} placeholder="名称或编码" />
      <Button type="submit">搜索</Button>
      <select aria-label="项目状态筛选" className={fieldClass} value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
        <option value="">全部状态</option><option value="planning">筹备中</option><option value="active">进行中</option><option value="completed">已完成</option><option value="paused">已暂停</option>
      </select>
      <Button type="button" onClick={() => { setSelected(null); setDetailId(null); setForm(blankProject); setEditing(true); setActionError(null); }}>新建项目</Button>
    </form>
    <DataTable rows={projects} rowKey={(row) => row.id} isLoading={loading} error={error} onRetry={() => setRefresh((value) => value + 1)} emptyTitle="暂无项目" emptyDescription="当前筛选条件下没有项目" columns={[
      { key: "code", header: "编码" }, { key: "name", header: "名称" }, { key: "status", header: "状态" },
      { key: "action", header: "操作", render: (row) => <Button type="button" variant="outline" onClick={() => { setEditing(false); setSelected(null); setActionError(null); loadDetail(row.id); }}>查看详情</Button> },
    ]} />
    {!loading && !error && <div className="flex items-center gap-3 text-sm"><Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>上一页</Button><span>第 {page} 页{totalPages > page ? ` / 共 ${totalPages} 页` : ""}</span><Button variant="outline" disabled={!hasMore} onClick={() => setPage(page + 1)}>下一页</Button></div>}
    {detailLoading && <p role="status">正在加载项目详情…</p>}
    {detailError !== null && <p role="alert">详情加载失败：{describeApiError(detailError).description} <Button onClick={() => { if (detailId) loadDetail(detailId); }}>重试</Button></p>}
    {actionError !== null && <p role="alert" className="text-destructive">操作失败：{describeApiError(actionError).description}</p>}
    {editing && <form onSubmit={saveProject} className="grid max-w-xl gap-3 rounded border p-4">
      <h2 className="text-lg font-semibold">{selected ? "编辑项目" : "新建项目"}</h2>
      <label>项目编码<input required className={`${fieldClass} ml-2`} value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} /></label>
      <label>项目名称<input required className={`${fieldClass} ml-2`} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
      <label>状态<select className={`${fieldClass} ml-2`} value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}><option value="planning">筹备中</option><option value="active">进行中</option><option value="paused">已暂停</option><option value="completed">已完成</option></select></label>
      <label>开始日期<input type="date" className={`${fieldClass} ml-2`} value={form.start_date ?? ""} onChange={(event) => setForm({ ...form, start_date: event.target.value || null })} /></label>
      <label>结束日期<input type="date" className={`${fieldClass} ml-2`} value={form.end_date ?? ""} onChange={(event) => setForm({ ...form, end_date: event.target.value || null })} /></label>
      <label>描述<textarea className={`${fieldClass} ml-2`} value={form.description ?? ""} onChange={(event) => setForm({ ...form, description: event.target.value || null })} /></label>
      <div className="flex gap-2"><Button disabled={saving} type="submit">保存项目</Button><Button type="button" variant="outline" onClick={() => setEditing(false)}>取消</Button></div>
    </form>}
    {selected && !editing && <section className="space-y-4 rounded border p-4" aria-label="项目详情">
      <div className="flex justify-between"><h2 className="text-lg font-semibold">{selected.name}（{selected.code}）</h2><Button variant="outline" onClick={() => { setForm({ code: selected.code, name: selected.name, status: selected.status, start_date: selected.start_date, end_date: selected.end_date, description: selected.description }); setEditing(true); }}>编辑项目</Button></div>
      <p>状态：{selected.status} · 起止日期：{selected.start_date || "未设置"} — {selected.end_date || "未设置"}</p><p>{selected.description || "暂无描述"}</p>
      <h3 className="font-semibold">项目成员</h3>
      <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); setSubmittedMemberSearch(memberSearch.trim()); }}><input aria-label="搜索成员" className={fieldClass} value={memberSearch} onChange={(event) => setMemberSearch(event.target.value)} /><Button type="submit">搜索成员</Button></form>
      <DataTable rows={members} rowKey={(row) => row.id} isLoading={memberLoading} error={memberError} onRetry={() => setMemberRefresh((value) => value + 1)} emptyTitle="暂无成员" columns={[
        { key: "name", header: "姓名" },
        { key: "role", header: "角色", render: (row) => <select aria-label={`${row.name}角色`} className={fieldClass} value={row.role} disabled={saving} onChange={(event) => runMemberAction(() => updateProjectMember(selected.id, row.id, { role: event.target.value, status: row.status }))}><option value="member">成员</option><option value="manager">负责人</option><option value="viewer">查看者</option></select> },
        { key: "status", header: "状态", render: (row) => <select aria-label={`${row.name}状态`} className={fieldClass} value={row.status} disabled={saving} onChange={(event) => runMemberAction(() => updateProjectMember(selected.id, row.id, { role: row.role, status: event.target.value }))}><option value="active">启用</option><option value="inactive">停用</option></select> },
        { key: "action", header: "操作", render: (row) => <Button variant="outline" disabled={saving} onClick={() => runMemberAction(() => removeProjectMember(selected.id, row.id))}>移除 {row.name}</Button> },
      ]} />
      <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); runMemberAction(async () => { await addProjectMember(selected.id, memberForm); setMemberForm(blankMember); }); }}>
        <input aria-label="成员姓名" required className={fieldClass} value={memberForm.name} onChange={(event) => setMemberForm({ ...memberForm, name: event.target.value })} />
        <select aria-label="新增成员角色" className={fieldClass} value={memberForm.role} onChange={(event) => setMemberForm({ ...memberForm, role: event.target.value })}><option value="member">成员</option><option value="manager">负责人</option><option value="viewer">查看者</option></select>
        <select aria-label="新增成员状态" className={fieldClass} value={memberForm.status} onChange={(event) => setMemberForm({ ...memberForm, status: event.target.value })}><option value="active">启用</option><option value="inactive">停用</option></select>
        <Button disabled={saving} type="submit">添加成员</Button>
      </form>
    </section>}
  </div>;
}
