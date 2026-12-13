"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingState } from "@/components/ui/loading-state";
import { PageHeader } from "@/components/ui/page-header";
import type { PermissionCode } from "./codes";
import { usePermission } from "./permission-provider";

export interface PermissionGateProps {
  permission: PermissionCode;
  title: string;
  description?: string;
  children: ReactNode;
}

/**
 * 路由访问守卫。
 *
 * 规则：
 * - 权限未加载（loading）时按默认拒绝处理，只展示加载态；
 * - 未取得权限时一律拒绝，不渲染受保护内容；
 * - 权限服务不可用/未登录/无权限数据时，给出明确原因而不是静默放行。
 * 前端守卫只影响界面，后端仍必须独立校验权限。
 */
export function PermissionGate({
  permission,
  title,
  description,
  children,
}: PermissionGateProps) {
  const { status, hasPermission, error, reload } = usePermission();

  if (status === "loading") {
    return (
      <div className="space-y-4">
        <PageHeader title={title} description={description} />
        <LoadingState label="正在校验访问权限…" />
      </div>
    );
  }

  if (hasPermission(permission)) {
    return <>{children}</>;
  }

  const requestId = error?.requestId;

  if (status === "unauthenticated") {
    return (
      <div className="space-y-4" data-testid="permission-denied">
        <PageHeader title={title} description={description} />
        <ErrorState
          title="尚未登录"
          description="当前没有有效的登录会话，受保护页面默认拒绝访问。"
          requestId={requestId}
          action={
            <Button asChild size="sm">
              <Link href="/login">前往登录</Link>
            </Button>
          }
        />
      </div>
    );
  }

  if (status === "unavailable") {
    return (
      <div className="space-y-4" data-testid="permission-denied">
        <PageHeader title={title} description={description} />
        <ErrorState
          title="权限服务暂不可用"
          description="未能取得权限数据，按默认拒绝处理；后端权限接口接入后此页面即可使用。"
          requestId={requestId}
          onRetry={reload}
        />
      </div>
    );
  }

  if (status === "forbidden") {
    return (
      <div className="space-y-4" data-testid="permission-denied">
        <PageHeader title={title} description={description} />
        <ErrorState
          title="没有可用的权限数据"
          description="服务端拒绝了权限查询，无法确认访问范围，因此默认拒绝访问。"
          requestId={requestId}
          onRetry={reload}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4" data-testid="permission-denied">
      <PageHeader title={title} description={description} />
      <ErrorState
        title="无权访问"
        description={`当前账号未被授予 ${permission}，如需开通请联系管理员。`}
      />
    </div>
  );
}
