import type { Metadata } from "next";

import { CostWorkspace } from "./cost-workspace";

export const metadata: Metadata = {
  title: "成本管理 · Construction PM",
};

export default function CostPage() {
  return <CostWorkspace />;
}
