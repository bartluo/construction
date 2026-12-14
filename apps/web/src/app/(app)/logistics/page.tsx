import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { LogisticsWorkspace } from "./logistics-workspace";

export const metadata: Metadata = {
  title: "后勤管理 · Construction PM",
};

export default function LogisticsPage() {
  return (
    <PermissionGate
      permission="logistics:site_diary:read"
      title="后勤管理"
      description="后勤资源档案、临建设施、服务申请、任务派发、维修维护、巡检、后勤费用、服务评价与统计。"
    >
      <LogisticsWorkspace />
    </PermissionGate>
  );
}
