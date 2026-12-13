import type { ReactNode } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { PermissionProvider } from "@/lib/permissions/permission-provider";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <PermissionProvider>
      <AppShell>{children}</AppShell>
    </PermissionProvider>
  );
}
