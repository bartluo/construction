"use client";

import Link from "next/link";

import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import { usePermission, type PermissionStatus } from "@/lib/permissions/permission-provider";

const STATUS_LABEL: Record<PermissionStatus, string> = {
  loading: "权限校验中",
  ready: "权限已加载",
  unauthenticated: "未登录",
  forbidden: "无权限数据",
  unavailable: "权限服务不可用",
};

const STATUS_TONE: Record<PermissionStatus, StatusTone> = {
  loading: "neutral",
  ready: "success",
  unauthenticated: "warning",
  forbidden: "warning",
  unavailable: "danger",
};

export interface TopbarProps {
  onToggleSidebar: () => void;
}

export function Topbar({ onToggleSidebar }: TopbarProps) {
  const { status } = usePermission();
  const env = process.env.NEXT_PUBLIC_APP_ENV ?? "development";

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-background/95 px-4 backdrop-blur">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label="打开或关闭导航"
          className="rounded-md border px-2 py-1 text-sm lg:hidden"
        >
          菜单
        </button>
        <span className="text-sm font-semibold">工程建设项目管理系统</span>
      </div>

      <div className="flex items-center gap-2">
        <StatusBadge label={env} tone="info" />
        <StatusBadge label={STATUS_LABEL[status]} tone={STATUS_TONE[status]} />
        <Link
          href="/login"
          className="rounded-md border px-3 py-1.5 text-sm hover:bg-muted"
        >
          登录
        </Link>
      </div>
    </header>
  );
}
