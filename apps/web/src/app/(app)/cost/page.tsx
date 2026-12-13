import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "工程成本 · Construction PM",
};

export default function CostPage() {
  return (
    <PermissionGate
      permission="cost:actual_cost:read"
      title="工程成本"
      description="预算、实际成本、变更与挣值分析。"
    >
      <ModulePlaceholder
        title="工程成本"
        description="预算、实际成本、变更与挣值分析。"
        permission="cost:actual_cost:read"
        planned={["预算与科目", "实际成本归集", "挣值分析"]}
      />
    </PermissionGate>
  );
}
