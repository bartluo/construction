import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "项目管理 · Construction PM",
};

export default function ProjectsPage() {
  return (
    <PermissionGate
      permission="core:project:read"
      title="项目管理"
      description="项目台账、项目范围与项目状态。"
    >
      <ModulePlaceholder
        title="项目管理"
        description="项目台账、项目范围与项目状态。"
        permission="core:project:read"
        planned={["项目列表与检索", "项目详情与基本信息", "项目成员入口"]}
      />
    </PermissionGate>
  );
}
