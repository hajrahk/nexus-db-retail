import type { Metadata } from "next";
import * as React from "react";
import "./globals.css";
import { Providers } from "@/components/providers";
import { AppShell } from "@/components/layout/app-shell";

export const metadata: Metadata = {
  title: "NEXUS DB — Distributed Database Optimization Platform",
  description: "Logical sharding, query routing, adaptive caching, workload intelligence, and benchmarking.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark h-full antialiased">
      <body className="min-h-full bg-[#090E17] text-slate-100">
        <Providers>
          <React.Suspense fallback={<div className="min-h-screen bg-[#090E17]" />}>
            <AppShell>{children}</AppShell>
          </React.Suspense>
        </Providers>
      </body>
    </html>
  );
}
