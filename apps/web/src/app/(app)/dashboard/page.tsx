import type { Metadata } from "next";

import { DashboardOverview } from "@/components/dashboard/dashboard-overview";

export const metadata: Metadata = {
  title: "工作台 · Construction PM",
};

export default function DashboardPage() {
  return <DashboardOverview />;
}
