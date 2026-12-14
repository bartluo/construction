import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { EquipmentWorkspace } from "./equipment-workspace";

export const metadata: Metadata = {
  title: "设备管理 · Construction PM",
};

export default function EquipmentPage() {
  return (
    <PermissionGate
      permission="equipment:asset:read"
      title="设备管理"
      description="设备档案、分类字典、进场验收、项目分配与使用、设备检查、保养、故障与维修、调拨、退场、费用统计与档案预警。"
    >
      <EquipmentWorkspace />
    </PermissionGate>
  );
}
