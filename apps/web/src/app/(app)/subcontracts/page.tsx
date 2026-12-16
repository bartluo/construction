import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { SubcontractWorkspace } from "./subcontract-workspace";

export const metadata: Metadata = {
  title: "分包合同与履约管理 · Construction PM",
};

export default function SubcontractsPage() {
  return (
    <PermissionGate
      permission="cost:sub_contract:read"
      title="分包合同与履约管理"
      description="分包单位、资质证照、合同清单、变更计量、付款台账、履约预警与评价档案"
    >
      <SubcontractWorkspace />
    </PermissionGate>
  );
}
