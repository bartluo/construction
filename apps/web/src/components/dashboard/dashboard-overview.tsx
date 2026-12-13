"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import { describeApiError, fetchHealth } from "@/lib/api-client";
import { usePermission, type PermissionStatus } from "@/lib/permissions/permission-provider";

const PERMISSION_STATUS_LABEL: Record<PermissionStatus, string> = {
  loading: "校验中",
  ready: "已取得权限数据",
  unauthenticated: "未登录",
  forbidden: "无权限数据",
  unavailable: "权限服务不可用",
};

const PERMISSION_STATUS_TONE: Record<PermissionStatus, StatusTone> = {
  loading: "neutral",
  ready: "success",
  unauthenticated: "warning",
  forbidden: "warning",
  unavailable: "danger",
};

export function DashboardOverview() {
  const { status, permissions, error, reload } = usePermission();
  const healthQuery = useQuery({
    queryKey: ["system", "health"],
    queryFn: () => fetchHealth(),
  });

  const healthError = healthQuery.error ? describeApiError(healthQuery.error) : null;

  return (
    <div className="space-y-4">
      <PageHeader
        title="工作台"
        description="展示系统运行状态与权限基础设施状态，不包含业务数据。"
      />

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">运行环境</CardTitle>
          </CardHeader>
          <CardContent>
            <p data-testid="dashboard-env" className="font-medium">
              {process.env.NEXT_PUBLIC_APP_ENV ?? "development"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">API 健康检查</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            {healthQuery.isPending ? (
              <p className="text-muted-foreground">检查中…</p>
            ) : healthError ? (
              <p className="text-muted-foreground">{healthError.title}</p>
            ) : (
              <p data-testid="dashboard-health" className="font-medium">
                {healthQuery.data?.status ?? "unknown"}
              </p>
            )}
            <p className="text-xs text-muted-foreground">GET /api/v1/health</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">权限服务</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <StatusBadge
              label={PERMISSION_STATUS_LABEL[status]}
              tone={PERMISSION_STATUS_TONE[status]}
            />
            <p className="text-xs text-muted-foreground">
              已取得权限 {permissions.size} 项；未取得权限的操作默认拒绝。
            </p>
            <p className="text-xs text-muted-foreground">GET /api/v1/me/permissions</p>
          </CardContent>
        </Card>
      </div>

      {status === "unavailable" ? (
        <ErrorState
          title="权限服务暂不可用"
          description="后端权限接口尚未接入，受保护页面按默认拒绝处理。"
          requestId={error?.requestId}
          onRetry={reload}
        />
      ) : null}

      <EmptyState
        title="业务模块尚未开放"
        description="导航中的业务页面目前只有可运行的框架，未接入真实业务接口与数据。"
        action={
          <Button asChild variant="outline" size="sm">
            <Link href="/projects">查看项目管理框架</Link>
          </Button>
        }
      />
    </div>
  );
}
