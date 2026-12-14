import type { Metadata } from "next";

import { ProgressWorkspace } from "./progress-workspace";

export const metadata: Metadata = {
  title: "工程进度 · Construction PM",
};

export default function ProgressPage() {
  return <ProgressWorkspace />;
}
