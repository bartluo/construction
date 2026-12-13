import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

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
      <ModulePlaceholder
        title="物料管理"
        description="库存、出入库与领料。"
        permission="material:stock:read"
        planned={["库存台账", "出入库与调整", "领料与退料"]}
      />
    </PermissionGate>
  );
}
