import { QueryClient } from "@tanstack/react-query";

import { ApiClientError } from "@/lib/api-client";

/**
 * 统一 QueryClient 配置。
 * - 401/403/404 不重试（重试无意义且会放大权限噪音）；
 * - 5xx/超时/网络错误最多重试 2 次；
 * - 写操作默认不重试，避免重复提交。
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (failureCount, error) => {
          if (error instanceof ApiClientError) {
            if ([401, 403, 404].includes(error.status)) {
              return false;
            }
            if (error.status >= 500 || error.status === 408) {
              return failureCount < 2;
            }
            return false;
          }
          return failureCount < 1;
        },
      },
      mutations: {
        retry: false,
      },
    },
  });
}
