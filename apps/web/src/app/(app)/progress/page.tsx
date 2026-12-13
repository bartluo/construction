import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "工程进度 · Construction PM",
};

export default function ProgressPage() {
  return (
    <PermissionGate
      permission="progress:task:read"
      title="工程进度"
      description="WBS、任务、基线与进度报告。"
    >
      <ModulePlaceholder
        title="工程进度"
        description="WBS、任务、基线与进度报告。"
        permission="progress:task:read"
        planned={["WBS 与任务列表", "计划基线", "周计划与进度报告"]}
      />
    </PermissionGate>
  );
}
