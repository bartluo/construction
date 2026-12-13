"use client";

import type { ReactNode } from "react";

import type { PermissionCode } from "./codes";
import { usePermission } from "./permission-provider";

export interface CanProps {
  /** 所需权限；数组时按 mode 判断。 */
  permission: PermissionCode | readonly PermissionCode[];
  /** all：需要全部权限（默认）；any：具备任一即可。 */
  mode?: "all" | "any";
  fallback?: ReactNode;
  children: ReactNode;
}

/**
 * 按钮/操作级权限控制组件。
 * 未取得权限（含尚未加载）时不渲染子节点；这只是界面控制，后端仍须重复校验。
 */
export function Can({ permission, mode = "all", fallback = null, children }: CanProps) {
  const { hasPermission, hasAnyPermission, hasAllPermissions } = usePermission();
  const required = Array.isArray(permission) ? permission : [permission];

  const allowed =
    required.length === 0
      ? true
      : mode === "any"
        ? hasAnyPermission(required)
        : hasAllPermissions(required);

  return <>{allowed ? children : fallback}</>;
}
