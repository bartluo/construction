import { z } from "zod";

import { ApiClientError, apiRequest, toApiClientError } from "@/lib/api-client";

/**
 * 认证适配层。
 *
 * 本轮只定义接口与调用方式，不实现真实认证后端：
 * - 不伪造 JWT，不伪造登录成功；
 * - 后端未实现或不可达时抛出 AuthServiceUnavailableError，由页面明确提示"服务暂不可用"。
 */

export const loginInputSchema = z.object({
  username: z.string().trim().min(1, "请输入账号").max(64, "账号长度不超过 64"),
  password: z.string().min(8, "密码至少 8 位").max(128, "密码长度不超过 128"),
});

export type LoginInput = z.infer<typeof loginInputSchema>;

export class AuthServiceUnavailableError extends Error {
  readonly requestId?: string;

  constructor(message: string, requestId?: string) {
    super(message);
    this.name = "AuthServiceUnavailableError";
    this.requestId = requestId;
  }
}

export interface AuthAdapter {
  login(input: LoginInput): Promise<void>;
}

export const authAdapter: AuthAdapter = {
  async login(input: LoginInput): Promise<void> {
    let response: unknown;

    try {
      response = await apiRequest<unknown>("/api/v1/auth/login", {
        method: "POST",
        body: input,
      });
    } catch (cause) {
      const apiError = toApiClientError(cause);

      if (apiError.status === 401) {
        throw apiError;
      }

      if (
        apiError.status === 404 ||
        apiError.status === 408 ||
        apiError.status === 502 ||
        apiError.code === "INVALID_RESPONSE"
      ) {
        throw new AuthServiceUnavailableError(
          "认证服务暂不可用：后端登录接口尚未实现或当前不可达。",
          apiError.requestId,
        );
      }

      throw cause instanceof ApiClientError ? cause : apiError;
    }

    // 后端返回了响应，但前端会话存储（Token 保存、刷新、登出）尚未实现。
    // 为避免伪造登录状态，此处明确告知能力缺口。
    void response;
    throw new AuthServiceUnavailableError(
      "登录接口已响应，但前端会话存储尚未实现，本轮不会建立登录状态。",
    );
  },
};
