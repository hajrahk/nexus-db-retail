"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Database,
  HardDrive,
  LayoutDashboard,
  Package,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Store,
  Terminal,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useCart } from "@/components/retail/cart-context";
import { useRetailRole } from "@/components/retail/role-context";
import { useHealth } from "@/hooks/use-nexus";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/sharding", label: "Sharding Explorer", icon: Database },
  { href: "/query", label: "Query Console", icon: Terminal },
  { href: "/cache", label: "Cache Management", icon: HardDrive },
  { href: "/workload", label: "Workload Intelligence", icon: Activity },
  { href: "/benchmarks", label: "Benchmark Analytics", icon: BarChart3 },
];

const RETAIL_NAV_ITEMS = [
  { href: "/retail", label: "Storefront", icon: Store },
  { href: "/retail/catalog", label: "Catalog", icon: ShoppingBag },
  { href: "/retail/cart", label: "Cart", icon: ShoppingCart },
  { href: "/retail/orders", label: "Orders", icon: Package },
  { href: "/retail/admin", label: "Retail Admin", icon: ShieldCheck, adminOnly: true },
  { href: "/retail/admin/branches", label: "Branches & Stock", icon: Database, adminOnly: true },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { data: health, isError } = useHealth();
  const { user, role, isAuthenticated, logout } = useRetailRole();
  const { totalItems } = useCart();

  return (
    <div className="flex min-h-screen bg-[#090E17] text-slate-100">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-800/90 bg-[#0C1320] md:flex">
        <div className="border-b border-slate-800/90 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-500/15 text-cyan-400">
              <Database className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-bold tracking-tight text-slate-100">NEXUS DB</p>
              <p className="text-[11px] text-slate-400">Optimization Platform</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto p-3">
          <div className="space-y-1">
            <p className="px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              DB Optimization
            </p>
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition-colors",
                    active
                      ? "bg-cyan-500/10 text-cyan-300 border border-cyan-500/25"
                      : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent"
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>

          <div className="space-y-1 border-t border-slate-800/80 pt-4">
            <div className="flex items-center justify-between px-3">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                NEXUS Retail
              </p>
              <Badge variant={role === "admin" ? "warning" : "neutral"} className="text-[10px]">
                {role}
              </Badge>
            </div>
            {RETAIL_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center justify-between rounded-lg px-3 py-2 text-xs font-medium transition-colors",
                    active
                      ? "bg-cyan-500/10 text-cyan-300 border border-cyan-500/25"
                      : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent"
                  )}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </span>
                  {item.adminOnly ? (
                    <span className="text-[10px] text-slate-500">Admin</span>
                  ) : item.href === "/retail/cart" && totalItems > 0 ? (
                    <Badge variant="default" className="text-[10px]">
                      {totalItems}
                    </Badge>
                  ) : null}
                </Link>
              );
            })}

            <div className="px-3 pt-2">
              {isAuthenticated && user ? (
                <div className="space-y-2 rounded-lg border border-slate-800 bg-[#090E17] p-2.5 text-[11px]">
                  <p className="truncate font-medium text-slate-200">{user.full_name}</p>
                  <p className="truncate text-slate-400">{user.email}</p>
                  <button
                    type="button"
                    onClick={() => void logout()}
                    className="w-full rounded-md border border-slate-700 bg-slate-800/80 py-1 text-[11px] text-slate-200 hover:bg-slate-800 cursor-pointer"
                  >
                    Sign Out
                  </button>
                </div>
              ) : (
                <Link
                  href="/retail/login"
                  className="block w-full rounded-lg border border-cyan-500/30 bg-cyan-500/10 py-1.5 text-center text-[11px] font-medium text-cyan-300 hover:bg-cyan-500/20"
                >
                  Sign In / Register
                </Link>
              )}
            </div>
          </div>
        </nav>

        <div className="border-t border-slate-800/90 p-4 text-[11px] text-slate-500">
          4 Logical Shards · Local Mode
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/90 bg-[#0C1320]/80 px-6 py-3">
          <div className="flex items-center gap-2 md:hidden">
            <Database className="h-4 w-4 text-cyan-400" />
            <span className="text-sm font-bold">NEXUS DB</span>
          </div>
          <div className="hidden text-xs text-slate-400 md:block">
            Intelligent, Workload-Aware Distributed Database Optimization
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isError ? (
              <Badge variant="danger">API Offline</Badge>
            ) : !health ? (
              <Badge variant="neutral">Checking Services...</Badge>
            ) : (
              <>
                <Badge variant={health.postgres_ok ? "success" : "danger"}>
                  PostgreSQL: {health.postgres_ok ? "Connected" : "Unavailable"}
                </Badge>
                <Badge variant={health.mongo_ok ? "success" : "warning"}>
                  MongoDB: {health.mongo_ok ? "Connected" : "Offline (Optional)"}
                </Badge>
                <Badge variant={health.active_strategy ? "default" : "neutral"}>
                  Strategy: {health.active_strategy ?? "Unavailable"}
                </Badge>
              </>
            )}
          </div>
        </header>

        <nav className="flex gap-1 overflow-x-auto border-b border-slate-800/90 bg-[#0C1320] px-4 py-2 md:hidden">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs font-medium",
                  active ? "bg-cyan-500/15 text-cyan-300" : "text-slate-400"
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
