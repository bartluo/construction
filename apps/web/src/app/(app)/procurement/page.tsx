import type { Metadata } from "next";

import { ProcurementWorkspace } from "./procurement-workspace";

export const metadata: Metadata = {
  title: "采购管理 · Construction PM",
};

export default function ProcurementPage() {
  return <ProcurementWorkspace />;
}
