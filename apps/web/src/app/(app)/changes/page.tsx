import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { ChangeWorkspace } from "./changes-workspace";

export const metadata: Metadata = {
  title: "工程变更与现场签证管理 · Construction PM",
};

export default function ChangesPage() {
  return (
    <PermissionGate
      permission="change:record:read"
      title="工程变更与现场签证管理"
      description="变更申请、技术评估、审批、现场签证、工程量确认、费用测算、进度影响、实施跟踪、归档与统计"
    >
      <ChangeWorkspace />
    </PermissionGate>
  );
}
