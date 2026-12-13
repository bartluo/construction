import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "角色管理 · Construction PM",
};

export default function OrganizationRolesPage() {
  return (
    <PermissionGate
      permission="core:role:read"
      title="角色管理"
      description="角色定义与权限点分配。"
    >
      <ModulePlaceholder
        title="角色管理"
        description="角色定义与权限点分配。"
        permission="core:role:read"
        planned={["角色列表", "角色权限点查看", "角色权限点调整"]}
      />
    </PermissionGate>
  );
}
