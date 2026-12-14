import type { Metadata } from "next";

import { PermissionGate } from "@/lib/permissions/route-guard";

import { QualityWorkspace } from "./quality-workspace";

export const metadata: Metadata = {
  title: "质量管理 · Construction PM",
};

export default function QualityPage() {
  return (
    <PermissionGate
      permission="quality:lot:read"
      title="质量管理"
      description="质量标准、检验批、质量检查、质量问题、整改通知与处理、复查验收、材料质量检查、工程质量验收与质量统计。"
    >
      <QualityWorkspace />
    </PermissionGate>
  );
}
