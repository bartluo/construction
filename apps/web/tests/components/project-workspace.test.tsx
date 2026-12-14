import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectWorkspace } from "@/app/(app)/projects/project-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return { ...original, listProjects: vi.fn(), getProject: vi.fn(), createProject: vi.fn(), updateProject: vi.fn(), listProjectMembers: vi.fn(), addProjectMember: vi.fn(), updateProjectMember: vi.fn(), removeProjectMember: vi.fn() };
});

const project = { id: "p1", code: "A1", name: "示例项目", status: "active", start_date: null, end_date: null, description: null };
const member = { id: "m1", name: "小王", role: "member", status: "active" };

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.listProjects).mockResolvedValue({ data: [project], page: { has_more: true, total_pages: 2 } });
  vi.mocked(api.getProject).mockResolvedValue({ data: project });
  vi.mocked(api.listProjectMembers).mockResolvedValue({ data: [member] });
  vi.mocked(api.createProject).mockResolvedValue({ data: project });
  vi.mocked(api.updateProject).mockResolvedValue({ data: project });
  vi.mocked(api.addProjectMember).mockResolvedValue({ data: member });
  vi.mocked(api.updateProjectMember).mockResolvedValue({ data: member });
  vi.mocked(api.removeProjectMember).mockResolvedValue({ data: null });
});

describe("项目交互", () => {
  it("展示临时演示声明、搜索筛选和分页", async () => {
    render(<ProjectWorkspace />);
    expect(screen.getByRole("note")).toHaveTextContent("没有真实身份认证或授权");
    await screen.findByText("示例项目");
    fireEvent.change(screen.getByLabelText("搜索项目"), { target: { value: "示例" } });
    fireEvent.click(screen.getByRole("button", { name: "搜索" }));
    await waitFor(() => expect(api.listProjects).toHaveBeenCalledWith(expect.objectContaining({ search: "示例" })));
    fireEvent.change(screen.getByLabelText("项目状态筛选"), { target: { value: "active" } });
    await waitFor(() => expect(api.listProjects).toHaveBeenCalledWith(expect.objectContaining({ status: "active" })));
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    await waitFor(() => expect(api.listProjects).toHaveBeenCalledWith(expect.objectContaining({ page: 2, limit: 10 })));
  });

  it("查看详情并编辑项目和成员", async () => {
    render(<ProjectWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: "查看详情" }));
    await screen.findByText("小王");
    fireEvent.change(screen.getByLabelText("搜索成员"), { target: { value: "王" } });
    fireEvent.click(screen.getByRole("button", { name: "搜索成员" }));
    await waitFor(() => expect(api.listProjectMembers).toHaveBeenCalledWith("p1", "王"));
    fireEvent.change(screen.getByLabelText("小王角色"), { target: { value: "manager" } });
    await waitFor(() => expect(api.updateProjectMember).toHaveBeenCalledWith("p1", "m1", { role: "manager", status: "active" }));
    fireEvent.click(screen.getByRole("button", { name: "编辑项目" }));
    fireEvent.change(screen.getByLabelText("项目名称"), { target: { value: "更新项目" } });
    fireEvent.click(screen.getByRole("button", { name: "保存项目" }));
    await waitFor(() => expect(api.updateProject).toHaveBeenCalledWith("p1", expect.objectContaining({ name: "更新项目" })));
  });

  it("新建项目、添加与移除成员", async () => {
    render(<ProjectWorkspace />);
    fireEvent.click(screen.getByRole("button", { name: "新建项目" }));
    fireEvent.change(screen.getByLabelText("项目编码"), { target: { value: "A1" } });
    fireEvent.change(screen.getByLabelText("项目名称"), { target: { value: "示例项目" } });
    fireEvent.click(screen.getByRole("button", { name: "保存项目" }));
    await waitFor(() => expect(api.createProject).toHaveBeenCalled());
    await screen.findByText("小王");
    fireEvent.change(screen.getByLabelText("成员姓名"), { target: { value: "小李" } });
    fireEvent.click(screen.getByRole("button", { name: "添加成员" }));
    await waitFor(() => expect(api.addProjectMember).toHaveBeenCalledWith("p1", expect.objectContaining({ name: "小李" })));
    fireEvent.click(screen.getByRole("button", { name: "移除 小王" }));
    await waitFor(() => expect(api.removeProjectMember).toHaveBeenCalledWith("p1", "m1"));
  });

  it("列表加载期间显示加载状态，完成后显示空状态", async () => {
    let resolve!: (value: Awaited<ReturnType<typeof api.listProjects>>) => void;
    vi.mocked(api.listProjects).mockImplementationOnce(() => new Promise((done) => { resolve = done; }));
    render(<ProjectWorkspace />);
    expect(screen.getByText("正在加载数据…")).toBeInTheDocument();
    resolve({ data: [], page: { has_more: false } });
    await screen.findByText("暂无项目");
  });

  it("详情与成员加载失败可重试，操作失败不掩盖现有成员", async () => {
    vi.mocked(api.getProject).mockRejectedValueOnce(new api.ApiClientError(503, "UNAVAILABLE", "详情暂不可用"));
    vi.mocked(api.listProjectMembers).mockRejectedValueOnce(new api.ApiClientError(503, "UNAVAILABLE", "成员暂不可用"));
    render(<ProjectWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: "查看详情" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("详情暂不可用");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    expect(await screen.findByTestId("error-state")).toHaveTextContent("成员暂不可用");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await screen.findByText("小王");
    vi.mocked(api.removeProjectMember).mockRejectedValueOnce(new api.ApiClientError(403, "PERMISSION_DENIED", "禁止移除"));
    fireEvent.click(screen.getByRole("button", { name: "移除 小王" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("当前账号缺少所需权限");
    expect(screen.getByText("小王")).toBeInTheDocument();
  });

  it("请求失败展示错误、空结果展示空状态", async () => {
    vi.mocked(api.listProjects).mockRejectedValueOnce(new api.ApiClientError(503, "UNAVAILABLE", "失败"));
    render(<ProjectWorkspace />);
    await screen.findByTestId("error-state");
    vi.mocked(api.listProjects).mockResolvedValue({ data: [], page: { has_more: false } });
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await screen.findByText("暂无项目");
  });
});
