import type { Metadata } from "next";

import { PERMISSIONS } from "@/lib/permissions/codes";
import { PermissionGate } from "@/lib/permissions/route-guard";

import ScheduleWorkspace from "./schedule-workspace";

export const metadata: Metadata = {
  title: "施工计划与关键线路 · Construction PM",
};

export default function SchedulePage() {
  return (
    <PermissionGate
      permission={PERMISSIONS.SCHEDULE_VIEW}
      title="施工计划与关键线路"
      description="计划、任务、逻辑关系、里程碑、基准、关键线路、偏差、变更、预警、版本与归档共 12 个分区，InMemory 数据服务重启后丢失。"
    >
      <ScheduleWorkspace />
    </PermissionGate>
  );
}
