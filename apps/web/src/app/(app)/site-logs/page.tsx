import type { Metadata } from "next";

import { PERMISSIONS } from "@/lib/permissions/codes";
import { PermissionGate } from "@/lib/permissions/route-guard";

import { SiteLogsWorkspace } from "./site-logs-workspace";

export const metadata: Metadata = {
  title: "施工日志与现场日报 · Construction PM",
};

export default function SiteLogsPage() {
  return (
    <PermissionGate
      permission={PERMISSIONS.SITE_LOG_VIEW}
      title="施工日志与现场日报"
      description="施工日志登记、状态流转、质量安全、现场协调、附件管理与统计分析"
    >
      <SiteLogsWorkspace />
    </PermissionGate>
  );
}
