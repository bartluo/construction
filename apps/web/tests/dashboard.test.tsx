import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppProviders } from "@/components/providers/app-providers";
import { DashboardOverview } from "@/components/dashboard/dashboard-overview";
import { PermissionProvider } from "@/lib/permissions/permission-provider";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
}));

describe("工作台", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("展示环境与真实健康检查结果，且不虚构业务数据", async () => {
    vi.stubGlobal("fetch", () =>
      Promise.resolve(
        new Response(
          JSON.stringify({ data: { status: "ok", env: "test" }, request_id: "req-dashboard" }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      ),
    );

    render(
      <AppProviders>
        <PermissionProvider initialSnapshot={{ permissions: [] }}>
          <DashboardOverview />
        </PermissionProvider>
      </AppProviders>,
    );

    expect(screen.getByRole("heading", { level: 1, name: "工作台" })).toBeInTheDocument();
    expect(await screen.findByTestId("dashboard-health")).toHaveTextContent("ok");
    expect(screen.getByText("业务模块尚未开放")).toBeInTheDocument();
  });
});
