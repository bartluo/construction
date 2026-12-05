"use client";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="py-24 text-center space-y-4">
      <h1 className="text-2xl font-semibold">页面出错了</h1>
      <p className="text-muted-foreground">请稍后重试，或凭请求 ID 联系管理员。</p>
      <button
        type="button"
        onClick={reset}
        className="rounded-md bg-primary px-4 py-2 text-sm text-primary-foreground"
      >
        重试
      </button>
    </div>
  );
}
