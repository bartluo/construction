import type { Metadata } from "next";

import { PERMISSIONS } from "@/lib/permissions/codes";
import { PermissionGate } from "@/lib/permissions/route-guard";

import { SettlementWorkspace } from "./settlements-workspace";

export const metadata: Metadata = {
  title: "工程计量、结算与支付申请管理 · Construction PM",
};

export default function SettlementsPage() {
  return (
    <PermissionGate
      permission={PERMISSIONS.SETTLEMENT_VIEW}
      title="工程计量、结算与支付申请管理"
      description="计量清单、计量申报、现场核实、工程量确认、进度款结算、预付款、质量保证金、发票登记、支付申请与支付登记"
    >
      <SettlementWorkspace />
    </PermissionGate>
  );
}
