import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { LaborWorkspace } from "./labor-workspace";

export const metadata: Metadata = {
  title: "劳务与人员管理 · Construction PM",
};

export default function LaborPage() {
  return (
    <PermissionGate
      permission="labor:base:read"
      title="劳务与人员管理"
      description="劳务公司、班组、人员档案、进退场、证书、考勤、请假、培训交底、工资台账、统计、预警与档案共 14 个分区，演示数据保存在内存中，刷新后清空。"
    >
      <LaborWorkspace />
    </PermissionGate>
  );
}
