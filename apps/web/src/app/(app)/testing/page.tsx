"use client";

/** 工程试验与检测管理入口页：接入权限门控。 */

import { PermissionGate } from "@/lib/permissions/route-guard";
import { PERMISSIONS } from "@/lib/permissions/codes";

import { TestingWorkspace } from "./testing-workspace";

export default function TestingPage() {
  return (
    <PermissionGate permission={PERMISSIONS.TESTING_VIEW} title="工程试验与检测管理">
      <TestingWorkspace />
    </PermissionGate>
  );
}
