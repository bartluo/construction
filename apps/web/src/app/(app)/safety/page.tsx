import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { SafetyWorkspace } from "./safety-workspace";

export const metadata: Metadata = {
  title: "安全管理 · Construction PM",
};

export default function SafetyPage() {
  return (
    <PermissionGate
      permission="safety:risk:read"
      title="安全管理"
      description="安全风险辨识、危险源台账、安全检查、安全隐患、整改通知与处理、复查验收、专项施工方案、危大工程监测、安全教育培训、应急演练、安全事件、安全档案与统计。"
    >
      <SafetyWorkspace />
    </PermissionGate>
  );
}
