import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/layout/module-placeholder";
import { PermissionGate } from "@/lib/permissions/route-guard";

export const metadata: Metadata = {
  title: "用户管理 · Construction PM",
};

export default function OrganizationUsersPage() {
  return (
    <PermissionGate
      permission="core:user:read"
      title="用户管理"
      description="租户内用户账号与状态管理。"
    >
      <ModulePlaceholder
        title="用户管理"
        description="租户内用户账号与状态管理。"
        permission="core:user:read"
        planned={["用户列表与检索", "新增用户", "停用用户"]}
      />
    </PermissionGate>
  );
}
