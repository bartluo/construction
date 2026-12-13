import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { FilterPanel } from "@/components/ui/filter-panel";
import { LoadingState } from "@/components/ui/loading-state";
import { PageHeader } from "@/components/ui/page-header";
import { SearchBar } from "@/components/ui/search-bar";
import { StatusBadge } from "@/components/ui/status-badge";
import { ApiClientError } from "@/lib/api-client";

interface Row {
  id: string;
  name: string;
}

const rows: Row[] = [
  { id: "1", name: "项目甲" },
  { id: "2", name: "项目乙" },
];

const columns = [{ key: "name", header: "名称" }];
const noRows: Row[] = [];

describe("通用组件", () => {
  it("PageHeader 渲染标题与描述", () => {
    render(<PageHeader title="项目管理" description="项目台账" />);
    expect(screen.getByRole("heading", { level: 1, name: "项目管理" })).toBeInTheDocument();
    expect(screen.getByText("项目台账")).toBeInTheDocument();
  });

  it("DataTable 渲染数据行", () => {
    render(<DataTable columns={columns} rows={rows} rowKey={(row) => row.id} caption="项目列表" />);
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("项目甲")).toBeInTheDocument();
    expect(screen.getByText("项目乙")).toBeInTheDocument();
  });

  it("DataTable 无数据时显示空状态", () => {
    render(<DataTable columns={columns} rows={noRows} rowKey={(row) => row.id} emptyTitle="暂无项目" />);
    expect(screen.getByTestId("empty-state")).toHaveTextContent("暂无项目");
  });

  it("DataTable 加载中显示加载状态", () => {
    render(<DataTable columns={columns} rows={rows} rowKey={(row) => row.id} isLoading />);
    expect(screen.getByRole("status")).toHaveTextContent("正在加载数据…");
  });

  it("DataTable 请求失败时显示统一错误提示", () => {
    render(
      <DataTable
        columns={columns}
        rows={rows}
        rowKey={(row) => row.id}
        error={new ApiClientError(500, "INTERNAL_ERROR", "boom", "req-1")}
      />,
    );
    expect(screen.getByTestId("error-state")).toHaveTextContent("服务内部错误");
    expect(screen.getByText(/req-1/)).toBeInTheDocument();
  });

  it("SearchBar 支持输入、提交与清空", () => {
    const onChange = vi.fn();
    const onSubmit = vi.fn();
    render(<SearchBar value="钢材" onChange={onChange} onSubmit={onSubmit} />);

    const input = screen.getByRole("searchbox");
    fireEvent.change(input, { target: { value: "水泥" } });
    expect(onChange).toHaveBeenCalledWith("水泥");

    fireEvent.click(screen.getByRole("button", { name: "搜索" }));
    expect(onSubmit).toHaveBeenCalledWith("钢材");

    fireEvent.click(screen.getByRole("button", { name: "清空搜索" }));
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("FilterPanel 更新筛选值并支持应用与重置", () => {
    const onChange = vi.fn();
    const onApply = vi.fn();
    const onReset = vi.fn();

    render(
      <FilterPanel
        fields={[
          {
            id: "status",
            label: "状态",
            type: "select",
            options: [{ value: "active", label: "进行中" }],
          },
          { id: "keyword", label: "关键词" },
        ]}
        values={{ status: "active" }}
        onChange={onChange}
        onApply={onApply}
        onReset={onReset}
      />,
    );

    expect(screen.getByText("已启用筛选：1")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("关键词"), { target: { value: "钢筋" } });
    expect(onChange).toHaveBeenCalledWith({ status: "active", keyword: "钢筋" });

    fireEvent.click(screen.getByRole("button", { name: "应用筛选" }));
    expect(onApply).toHaveBeenCalledWith({ status: "active" });

    fireEvent.click(screen.getByRole("button", { name: "重置" }));
    expect(onReset).toHaveBeenCalled();
  });

  it("ConfirmDialog 支持确认、取消与 Esc 关闭", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();

    const { rerender } = render(
      <ConfirmDialog open title="确认删除" description="删除后不可恢复" onConfirm={onConfirm} onCancel={onCancel} />,
    );

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "确认" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "取消" }));
    expect(onCancel).toHaveBeenCalledTimes(1);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(2);

    rerender(<ConfirmDialog open={false} title="确认删除" onConfirm={onConfirm} onCancel={onCancel} />);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("StatusBadge 渲染状态文案", () => {
    render(<StatusBadge label="进行中" tone="success" />);
    expect(screen.getByTestId("status-badge")).toHaveTextContent("进行中");
  });

  it("EmptyState / LoadingState / ErrorState 渲染统一状态", () => {
    const { rerender } = render(<EmptyState title="暂无数据" />);
    expect(screen.getByTestId("empty-state")).toHaveTextContent("暂无数据");

    rerender(<LoadingState label="加载中" />);
    expect(screen.getByRole("status")).toHaveTextContent("加载中");

    rerender(<ErrorState title="加载失败" description="请重试" />);
    expect(screen.getByTestId("error-state")).toHaveTextContent("加载失败");
  });
});
