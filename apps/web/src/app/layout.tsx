import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";
import { AppNav } from "@/components/app-nav";

export const metadata: Metadata = {
  title: "Construction PM",
  description: "工程建设项目管理系统",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen antialiased">
        <AppNav />
        <main className="container py-8">{children}</main>
      </body>
    </html>
  );
}
