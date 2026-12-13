import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ApiClientError } from "@/lib/api-client";
import type { PermissionAdapter } from "@/lib/permissions/adapter";
import { PermissionProvider } from "@/lib/permissions/permission-provider";
import { PermissionGate } from "@/lib/permissions/route-guard";

vi.mock("next/navigation", () => ({
  usePathname: () => "/projects",
}));

function ProtectedContent() {
  return <p>受保护内容</p>;
}

describe("路由访问守卫", () => {
  it("权限未加载时默认拒绝，不渲染受保护内容", () => {
    render(
      <PermissionGate permission="core:project:read" title="项目管理">
        <ProtectedContent />
      </PermissionGate>,
    );

    expect(screen.getByText("正在校验访问权限…")).toBeInTheDocument();
    expect(screen.queryByText("受保护内容")).not.toBeInTheDocument();
  });

  it("已取得权限时渲染受保护内容", () => {
    render(
      <PermissionProvider initialSnapshot={{ permissions: ["core:project:read"] }}>
        <PermissionGate permission="core:project:read" title="项目管理">
          <ProtectedContent />
        </PermissionGate>
      </PermissionProvider>,
    );

    expect(screen.getByText("受保护内容")).toBeInTheDocument();
  });

  it("权限已加载但未授予时拒绝访问", () => {
    render(
      <PermissionProvider initialSnapshot={{ permissions: ["core:user:read"] }}>
        <PermissionGate permission="core:project:read" title="项目管理">
          <ProtectedContent />
        </PermissionGate>
      </PermissionProvider>,
    );

    expect(screen.getByTestId("permission-denied")).toBeInTheDocument();
    expect(screen.getByText("无权访问")).toBeInTheDocument();
    expect(screen.queryByText("受保护内容")).not.toBeInTheDocument();
  });

  it("未登录时拒绝并提示前往登录", () => {
    const adapter: PermissionAdapter = {
      fetchPermissions: () => Promise.reject(new ApiClientError(401, "UNAUTHENTICATED", "未登录")),
    };

    render(
      <PermissionProvider adapter={adapter}>
        <PermissionGate permission="core:project:read" title="项目管理">
          <ProtectedContent />
        </PermissionGate>
      </PermissionProvider>,
    );

    expect(screen.queryByText("受保护内容")).not.toBeInTheDocument();
    return screen.findByText("尚未登录").then((element) => {
      expect(element).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "前往登录" })).toBeInTheDocument();
    });
  });

  it("权限服务不可用时默认拒绝并提示重试", async () => {
    const adapter: PermissionAdapter = {
      fetchPermissions: () => Promise.reject(new ApiClientError(502, "NETWORK_ERROR", "不可达")),
    };

    render(
      <PermissionProvider adapter={adapter}>
        <PermissionGate permission="core:project:read" title="项目管理">
          <ProtectedContent />
        </PermissionGate>
      </PermissionProvider>,
    );

    expect(await screen.findByText("权限服务暂不可用")).toBeInTheDocument();
    expect(screen.queryByText("受保护内容")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "重试" })).toBeInTheDocument();
  });
});
