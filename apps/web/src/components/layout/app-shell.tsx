"use client";

import { useState, type ReactNode } from "react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";

export interface AppShellProps {
  children: ReactNode;
}

/**
 * 登录后主应用布局：顶部导航 + 侧边栏 + 面包屑 + 内容容器，窄屏折叠为抽屉。
 */
export function AppShell({ children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen lg:flex">
      <div className="hidden lg:sticky lg:top-0 lg:block lg:h-screen">
        <Sidebar />
      </div>

      {mobileOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            aria-label="关闭导航"
            className="absolute inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
          />
          <div className="absolute inset-y-0 left-0 h-full bg-background shadow-xl">
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </div>
        </div>
      ) : null}

      <div className="flex min-h-screen flex-1 flex-col">
        <Topbar onToggleSidebar={() => setMobileOpen((open) => !open)} />
        <main className="flex-1">
          <div className="container space-y-4 py-6">
            <Breadcrumbs />
            {children}
          </div>
        </main>
        <footer className="border-t px-4 py-3 text-xs text-muted-foreground">
          开发阶段：布局、路由与权限基础设施已就绪，业务功能尚未实现。
        </footer>
      </div>
    </div>
  );
}
