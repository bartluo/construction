import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "后勤管理 · Construction PM",
};

export default function LogisticsPage() {
  return (
    <PermissionGate
      permission="logistics:site_diary:read"
      title="后勤管理"
      description="机械台时、交付预约与现场记录。"
    >
      <ModulePlaceholder
        title="后勤管理"
        description="机械台时、交付预约与现场记录。"
        permission="logistics:site_diary:read"
        planned={["机械台时", "交付预约", "施工日志"]}
      />
    </PermissionGate>
  );
}
