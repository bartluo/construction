import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Sidebar } from "@/components/layout/sidebar";
import { ApiClientError } from "@/lib/api-client";
import type { PermissionAdapter } from "@/lib/permissions/adapter";
import { Can } from "@/lib/permissions/can";
import {
  PermissionProvider,
  usePermission,
} from "@/lib/permissions/permission-provider";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
}));

function StatusProbe() {
  const { status, permissions } = usePermission();
  return <p data-testid="probe">{`${status}:${permissions.size}`}</p>;
}

describe("权限上下文", () => {
  it("没有 Provider 时视为未加载权限，默认拒绝", () => {
    render(
      <div>
        <StatusProbe />
        <Can permission="core:user:create">
          <button type="button">新增用户</button>
        </Can>
      </div>,
    );

    expect(screen.getByTestId("probe")).toHaveTextContent("loading:0");
    expect(screen.queryByRole("button", { name: "新增用户" })).not.toBeInTheDocument();
  });

  it("已取得权限时才显示按钮级操作", () => {
    render(
      <PermissionProvider initialSnapshot={{ permissions: ["core:user:create"] }}>
        <Can permission="core:user:create">
          <button type="button">新增用户</button>
        </Can>
        <Can permission="core:user:disable">
          <button type="button">停用用户</button>
        </Can>
      </PermissionProvider>,
    );

    expect(screen.getByRole("button", { name: "新增用户" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "停用用户" })).not.toBeInTheDocument();
  });

  it("菜单只显示已取得权限的入口，未取得权限的入口隐藏", () => {
    render(
      <PermissionProvider initialSnapshot={{ permissions: ["core:user:read"] }}>
        <Sidebar />
      </PermissionProvider>,
    );

    expect(screen.getByRole("link", { name: "用户管理" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "项目管理" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "工程进度" })).not.toBeInTheDocument();
  });

  it("适配层返回 401 时标记为未登录且权限为空", async () => {
    const adapter: PermissionAdapter = {
      fetchPermissions: () => Promise.reject(new ApiClientError(401, "UNAUTHENTICATED", "未登录")),
    };

    render(
      <PermissionProvider adapter={adapter}>
        <StatusProbe />
      </PermissionProvider>,
    );

    expect(await screen.findByTestId("probe")).toHaveTextContent("unauthenticated:0");
  });

  it("适配层不可用时标记为不可用且权限为空", async () => {
    const adapter: PermissionAdapter = {
      fetchPermissions: () => Promise.reject(new ApiClientError(502, "NETWORK_ERROR", "不可达")),
    };

    render(
      <PermissionProvider adapter={adapter}>
        <StatusProbe />
      </PermissionProvider>,
    );

    expect(await screen.findByTestId("probe")).toHaveTextContent("unavailable:0");
  });

  it("适配层返回权限时进入 ready 状态", async () => {
    const adapter: PermissionAdapter = {
      fetchPermissions: () => Promise.resolve({ permissions: ["core:project:read"] }),
    };

    render(
      <PermissionProvider adapter={adapter}>
        <StatusProbe />
      </PermissionProvider>,
    );

    expect(await screen.findByTestId("probe")).toHaveTextContent("ready:1");
  });
});
