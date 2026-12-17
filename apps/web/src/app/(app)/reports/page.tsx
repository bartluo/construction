import type { Metadata } from "next";

import { PERMISSIONS } from "@/lib/permissions/codes";
import { PermissionGate } from "@/lib/permissions/route-guard";

import { ReportsWorkspace } from "./reports-workspace";

export const metadata: Metadata = {
  title: "项目综合报表与经营驾驶舱 · Construction PM",
};

export default function ReportsPage() {
  return (
    <PermissionGate
      permission={PERMISSIONS.SETTLEMENT_VIEW}
      title="项目综合报表与经营驾驶舱"
      description="基于各业务模块真实台账的只读聚合：进度、成本、质量、安全、设备、劳务、合同、变更、结算、资料与风险预警"
    >
      <ReportsWorkspace />
    </PermissionGate>
  );
}
