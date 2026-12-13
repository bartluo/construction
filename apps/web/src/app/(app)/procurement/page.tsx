import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "采购管理 · Construction PM",
};

export default function ProcurementPage() {
  return (
    <PermissionGate
      permission="procurement:req:read"
      title="采购管理"
      description="请购、询价、订单与结算。"
    >
      <ModulePlaceholder
        title="采购管理"
        description="请购、询价、订单与结算。"
        permission="procurement:req:read"
        planned={["请购单", "询价与报价", "采购订单与到货"]}
      />
    </PermissionGate>
  );
}
