"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NAV_DEVELOPMENT_NOTICE, NAV_SECTIONS } from "@/lib/navigation/menu";
import { usePermission } from "@/lib/permissions/permission-provider";
import { cn } from "@/lib/utils";

export interface SidebarProps {
  onNavigate?: () => void;
}

export function Sidebar({ onNavigate }: SidebarProps) {
  const pathname = usePathname();
  const { status, hasPermission } = usePermission();

  return (
    <aside className="flex h-full w-60 shrink-0 flex-col border-r bg-muted/20">
      <div className="flex h-14 items-center border-b px-4">
        <Link href="/dashboard" className="text-sm font-semibold" onClick={onNavigate}>
          Construction PM
        </Link>
      </div>

      <nav aria-label="主导航" className="flex-1 space-y-6 overflow-y-auto p-3">
        {NAV_SECTIONS.map((section) => {
          const items = section.items.filter(
            (item) => !item.permission || hasPermission(item.permission),
          );

          if (items.length === 0) {
            return null;
          }

          return (
            <div key={section.id} className="space-y-1">
              <p className="px-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
                {section.label}
              </p>
              {items.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "block rounded-md px-2 py-2 text-sm transition-colors hover:bg-muted",
                      active ? "bg-muted font-medium text-foreground" : "text-muted-foreground",
                    )}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>

      <div className="border-t p-3">
        <p className="text-xs leading-relaxed text-muted-foreground">
          {NAV_DEVELOPMENT_NOTICE}
        </p>
        <p data-testid="sidebar-permission-status" className="mt-1 text-xs text-muted-foreground">
          权限状态：{status}
        </p>
      </div>
    </aside>
  );
}
