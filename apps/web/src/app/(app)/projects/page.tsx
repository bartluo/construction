import type { Metadata } from "next";

import { ProjectWorkspace } from "./project-workspace";

export const metadata: Metadata = {
  title: "项目管理 · Construction PM",
};

export default function ProjectsPage() {
  return (
    <ProjectWorkspace />
  );
}
