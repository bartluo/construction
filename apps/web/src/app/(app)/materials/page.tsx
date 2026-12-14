import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { MaterialsWorkspace } from "./materials-workspace";

export const metadata: Metadata = {
  title: "物料管理 · Construction PM",
};

export default function MaterialsPage() {
  return (
    <PermissionGate
      permission="material:stock:read"
      title="物料管理"
      description="库存、出入库与领料。"
    >
      <MaterialsWorkspace />
    </PermissionGate>
  );
}
