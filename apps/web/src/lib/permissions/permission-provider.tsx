"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ApiClientError, toApiClientError } from "@/lib/api-client";
import type { PermissionCode } from "./codes";
import {
  permissionAdapter,
  type PermissionAdapter,
  type PermissionSnapshot,
} from "./adapter";

/**
 * 前端权限上下文。
 *
 * 安全边界：
 * - 前端权限只用于界面展示与导航控制，不能替代后端授权；
 * - 未加载或未取得权限时一律默认拒绝；
 * - 不在前端硬编码任何"用户拥有某角色/权限"的结果。
 */

export type PermissionStatus =
  | "loading"
  | "ready"
  | "unauthenticated"
  | "forbidden"
  | "unavailable";

const EMPTY_PERMISSIONS: ReadonlySet<PermissionCode> = new Set<PermissionCode>();

export interface PermissionContextValue {
  status: PermissionStatus;
  permissions: ReadonlySet<PermissionCode>;
  error: ApiClientError | null;
  hasPermission: (code: PermissionCode) => boolean;
  hasAnyPermission: (codes: readonly PermissionCode[]) => boolean;
  hasAllPermissions: (codes: readonly PermissionCode[]) => boolean;
  reload: () => void;
}

/**
 * 无 Provider 时使用的默认上下文：权限为空且视为未加载，因此一切受保护操作默认拒绝。
 */
export const DEFAULT_PERMISSION_CONTEXT: PermissionContextValue = {
  status: "loading",
  permissions: EMPTY_PERMISSIONS,
  error: null,
  hasPermission: () => false,
  hasAnyPermission: () => false,
  hasAllPermissions: () => false,
  reload: () => undefined,
};

const PermissionContext = createContext<PermissionContextValue | null>(null);

export function usePermission(): PermissionContextValue {
  return useContext(PermissionContext) ?? DEFAULT_PERMISSION_CONTEXT;
}

function mapStatus(error: ApiClientError): PermissionStatus {
  if (error.status === 401) {
    return "unauthenticated";
  }
  if (error.status === 403) {
    return "forbidden";
  }
  return "unavailable";
}

export interface PermissionProviderProps {
  children: ReactNode;
  /** 测试或后续替换实现时注入；默认走统一适配层。 */
  adapter?: PermissionAdapter;
  /** 测试用初始快照；正式运行时不传，由适配层拉取。 */
  initialSnapshot?: PermissionSnapshot;
}

export function PermissionProvider({
  children,
  adapter = permissionAdapter,
  initialSnapshot,
}: PermissionProviderProps) {
  const [status, setStatus] = useState<PermissionStatus>(
    initialSnapshot ? "ready" : "loading",
  );
  const [permissions, setPermissions] = useState<ReadonlySet<PermissionCode>>(
    initialSnapshot ? new Set(initialSnapshot.permissions) : EMPTY_PERMISSIONS,
  );
  const [error, setError] = useState<ApiClientError | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    if (initialSnapshot) {
      return;
    }

    let cancelled = false;
    setStatus("loading");

    adapter
      .fetchPermissions()
      .then((snapshot) => {
        if (cancelled) {
          return;
        }
        setPermissions(new Set(snapshot.permissions));
        setError(null);
        setStatus("ready");
      })
      .catch((cause: unknown) => {
        if (cancelled) {
          return;
        }
        const apiError = toApiClientError(cause);
        setPermissions(EMPTY_PERMISSIONS);
        setError(apiError);
        setStatus(mapStatus(apiError));
      });

    return () => {
      cancelled = true;
    };
  }, [adapter, initialSnapshot, reloadToken]);

  const reload = useCallback(() => {
    setReloadToken((token) => token + 1);
  }, []);

  const value = useMemo<PermissionContextValue>(() => {
    const hasPermission = (code: PermissionCode) =>
      status === "ready" && permissions.has(code);

    return {
      status,
      permissions,
      error,
      hasPermission,
      hasAnyPermission: (codes) => codes.some(hasPermission),
      hasAllPermissions: (codes) => codes.every(hasPermission),
      reload,
    };
  }, [status, permissions, error, reload]);

  return <PermissionContext.Provider value={value}>{children}</PermissionContext.Provider>;
}
