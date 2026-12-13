import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "项目成员 · Construction PM",
};

export default function OrganizationMembersPage() {
  return (
    <PermissionGate
      permission="core:member:read"
      title="项目成员"
      description="项目成员任职与退出管理。"
    >
      <ModulePlaceholder
        title="项目成员"
        description="项目成员任职与退出管理。"
        permission="core:member:read"
        planned={["成员列表与项目范围", "成员任职登记", "成员退出"]}
      />
    </PermissionGate>
  );
}
