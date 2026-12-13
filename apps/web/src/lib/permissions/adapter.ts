import { z } from "zod";

import { ApiClientError, apiGet } from "@/lib/api-client";
import { isPermissionCode, type PermissionCode } from "./codes";

/**
 * 权限接口适配层。
 * 统一封装 GET /api/v1/me/permissions；后端尚未实现时由调用方降级为"未取得权限"。
 * 本层只返回服务端结果，不在前端推断或补全权限。
 */

export const permissionResponseSchema = z.object({
  data: z.object({
    permissions: z.array(z.string()),
  }),
  request_id: z.string().optional(),
});

export interface PermissionSnapshot {
  permissions: PermissionCode[];
  requestId?: string;
}

export interface PermissionAdapter {
  fetchPermissions(): Promise<PermissionSnapshot>;
}

export const permissionAdapter: PermissionAdapter = {
  async fetchPermissions(): Promise<PermissionSnapshot> {
    const response = await apiGet<unknown>("/api/v1/me/permissions");
    const parsed = permissionResponseSchema.safeParse(response);

    if (!parsed.success) {
      throw new ApiClientError(
        502,
        "INVALID_RESPONSE",
        "权限接口返回结构不符合 API 约定",
        response && typeof response === "object" && "request_id" in response
          ? String((response as { request_id?: unknown }).request_id)
          : undefined,
      );
    }

    return {
      permissions: parsed.data.data.permissions.filter(isPermissionCode),
      requestId: parsed.data.request_id,
    };
  },
};
