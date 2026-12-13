"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { buildBreadcrumbs } from "@/lib/navigation/menu";

export function Breadcrumbs() {
  const pathname = usePathname() ?? "/dashboard";
  const crumbs = buildBreadcrumbs(pathname);

  return (
    <nav aria-label="面包屑" className="text-sm text-muted-foreground">
      <ol className="flex flex-wrap items-center gap-1">
        {crumbs.map((crumb, index) => (
          <li key={`${crumb.label}-${index}`} className="flex items-center gap-1">
            {index > 0 ? <span aria-hidden>/</span> : null}
            {crumb.href && index < crumbs.length - 1 ? (
              <Link href={crumb.href} className="hover:text-foreground">
                {crumb.label}
              </Link>
            ) : (
              <span aria-current="page" className="text-foreground">
                {crumb.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
