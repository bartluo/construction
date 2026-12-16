import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { DocumentWorkspace } from "./documents-workspace";

export const metadata: Metadata = {
  title: "工程资料与档案管理 · Construction PM",
};

export default function DocumentsPage() {
  return (
    <PermissionGate
      permission="document:record:read"
      title="工程资料与档案管理"
      description="资料分类、目录、档案、版本、审批、收发文、借阅、归档、移交与统计"
    >
      <DocumentWorkspace />
    </PermissionGate>
  );
}
