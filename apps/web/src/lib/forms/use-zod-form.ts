"use client";

import { useCallback, useState } from "react";
import type { ZodType, ZodTypeDef } from "zod";

/**
 * 基于 Zod 的轻量表单状态。
 * 只做校验与提交状态管理，不绑定具体 UI 组件。
 */

export interface UseZodFormOptions<Input, Output> {
  schema: ZodType<Output, ZodTypeDef, Input>;
  initialValues: Input;
  onSubmit?: (values: Output) => Promise<void> | void;
}

export interface ZodFormApi<Input, Output> {
  values: Input;
  errors: Record<string, string>;
  formError: string | null;
  isSubmitting: boolean;
  setValue: (name: keyof Input & string, value: Input[keyof Input]) => void;
  setFormError: (message: string | null) => void;
  handleSubmit: (event?: { preventDefault: () => void }) => Promise<void>;
  reset: () => void;
}

export function useZodForm<Input, Output>({
  schema,
  initialValues,
  onSubmit,
}: UseZodFormOptions<Input, Output>): ZodFormApi<Input, Output> {
  const [values, setValues] = useState<Input>(initialValues);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const setValue = useCallback((name: keyof Input & string, value: Input[keyof Input]) => {
    setValues((previous) => ({ ...previous, [name]: value }));
    setErrors((previous) => {
      if (!(name in previous)) {
        return previous;
      }
      const next = { ...previous };
      delete next[name];
      return next;
    });
  }, []);

  const reset = useCallback(() => {
    setValues(initialValues);
    setErrors({});
    setFormError(null);
  }, [initialValues]);

  const handleSubmit = useCallback(
    async (event?: { preventDefault: () => void }) => {
      event?.preventDefault();
      setFormError(null);

      const parsed = schema.safeParse(values);
      if (!parsed.success) {
        const nextErrors: Record<string, string> = {};
        for (const issue of parsed.error.issues) {
          const key = issue.path.join(".") || "form";
          if (!nextErrors[key]) {
            nextErrors[key] = issue.message;
          }
        }
        setErrors(nextErrors);
        return;
      }

      setErrors({});
      setIsSubmitting(true);
      try {
        await onSubmit?.(parsed.data);
      } catch (cause) {
        setFormError(cause instanceof Error ? cause.message : "提交失败，请稍后重试。");
      } finally {
        setIsSubmitting(false);
      }
    },
    [schema, values, onSubmit],
  );

  return {
    values,
    errors,
    formError,
    isSubmitting,
    setValue,
    setFormError,
    handleSubmit,
    reset,
  };
}
