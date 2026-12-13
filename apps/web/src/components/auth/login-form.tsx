"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { FormField, formFieldInputClassName } from "@/components/ui/form-field";
import { PageHeader } from "@/components/ui/page-header";
import { describeApiError } from "@/lib/api-client";
import {
  AuthServiceUnavailableError,
  authAdapter,
  loginInputSchema,
  type LoginInput,
} from "@/lib/auth/adapter";
import { useZodForm } from "@/lib/forms/use-zod-form";

interface ServiceError {
  title: string;
  description: string;
  requestId?: string;
}

export function LoginForm() {
  const [serviceError, setServiceError] = useState<ServiceError | null>(null);

  const form = useZodForm<LoginInput, LoginInput>({
    schema: loginInputSchema,
    initialValues: { username: "", password: "" },
    onSubmit: async (values) => {
      setServiceError(null);
      try {
        await authAdapter.login(values);
      } catch (cause) {
        if (cause instanceof AuthServiceUnavailableError) {
          setServiceError({
            title: "认证服务暂不可用",
            description: cause.message,
            requestId: cause.requestId,
          });
          return;
        }
        setServiceError(describeApiError(cause));
      }
    },
  });

  return (
    <div className="mx-auto w-full max-w-sm space-y-6">
      <PageHeader title="登录" description="使用公司账号登录工程建设项目管理系统。" />

      <form onSubmit={form.handleSubmit} noValidate className="space-y-4">
        <FormField id="username" label="账号" required error={form.errors.username}>
          <input
            id="username"
            name="username"
            autoComplete="username"
            value={form.values.username}
            aria-invalid={Boolean(form.errors.username)}
            onChange={(event) => form.setValue("username", event.target.value)}
            className={formFieldInputClassName}
          />
        </FormField>

        <FormField id="password" label="密码" required error={form.errors.password}>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={form.values.password}
            aria-invalid={Boolean(form.errors.password)}
            onChange={(event) => form.setValue("password", event.target.value)}
            className={formFieldInputClassName}
          />
        </FormField>

        {form.formError ? <ErrorState title="提交失败" description={form.formError} /> : null}

        {serviceError ? (
          <ErrorState
            title={serviceError.title}
            description={serviceError.description}
            requestId={serviceError.requestId}
          />
        ) : null}

        <Button type="submit" className="w-full" disabled={form.isSubmitting}>
          {form.isSubmitting ? "提交中…" : "登录"}
        </Button>
      </form>

      <div className="space-y-2 rounded-lg border border-dashed p-4 text-xs text-muted-foreground">
        <p>本轮未接入真实认证后端：登录接口不可用时明确提示，不伪造 JWT 或登录成功。</p>
        <p>
          认证适配层：<code className="rounded bg-muted px-1 py-0.5">POST /api/v1/auth/login</code>
        </p>
        <Link href="/dashboard" className="inline-block underline underline-offset-2">
          返回工作台
        </Link>
      </div>
    </div>
  );
}
