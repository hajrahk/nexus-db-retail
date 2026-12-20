"use client";

import Link from "next/link";
import { Package, ShieldCheck, ShoppingBag, Store } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form-controls";
import { ErrorState, LoadingState, MetricCard } from "@/components/ui/state-banner";
import { useRetailRole } from "@/components/retail/role-context";
import { useRetailBranches, useRetailStatus } from "@/hooks/use-retail";
import { formatNumber } from "@/lib/utils";

export default function RetailStorefrontPage() {
  const { role, selectedBranchId, setSelectedBranchId } = useRetailRole();
  const statusQuery = useRetailStatus();
  const branchesQuery = useRetailBranches();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">NEXUS Retail</h1>
          <p className="mt-1 text-xs text-slate-400">
            Retail storefront and operations foundation backed by existing PostgreSQL shards and telemetry.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={role === "admin" ? "warning" : "default"}>Role: {role}</Badge>
          {statusQuery.data?.active_strategy ? (
            <Badge variant="neutral">Strategy: {statusQuery.data.active_strategy}</Badge>
          ) : null}
        </div>
      </div>

      {statusQuery.isLoading ? (
        <LoadingState label="Loading NEXUS Retail status..." />
      ) : statusQuery.error ? (
        <ErrorState title="Retail API unavailable" message={statusQuery.error.message} />
      ) : statusQuery.data ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Active Branches"
              value={formatNumber(statusQuery.data.branches_count)}
              hint="Shared from shard_1.branches"
              icon={<Store className="h-4 w-4 text-cyan-400" />}
            />
            <MetricCard
              label="Catalog Products"
              value={formatNumber(statusQuery.data.products_count)}
              hint="Shared from shard_1.products"
              icon={<ShoppingBag className="h-4 w-4 text-cyan-400" />}
            />
            <MetricCard
              label="Current Role"
              value={role.toUpperCase()}
              hint="Switchable in sidebar"
              icon={<ShieldCheck className="h-4 w-4 text-amber-400" />}
            />
            <MetricCard
              label="Selected Branch"
              value={`#${selectedBranchId}`}
              hint="Used as future shard key"
              icon={<Package className="h-4 w-4 text-emerald-400" />}
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Active Branch Context</CardTitle>
              <CardDescription>
                Select a retail branch to target single-shard routing in upcoming catalog and order modules.
              </CardDescription>
            </CardHeader>
            <CardContent className="max-w-md">
              <Select
                value={String(selectedBranchId)}
                onChange={(e) => setSelectedBranchId(Number(e.target.value))}
                disabled={!branchesQuery.data || branchesQuery.data.length === 0}
              >
                {!branchesQuery.data || branchesQuery.data.length === 0 ? (
                  <option value="1">Branch #1</option>
                ) : (
                  branchesQuery.data.map((b) => (
                    <option key={b.branch_id} value={b.branch_id}>
                      {b.branch_code} — {b.name} ({b.city})
                    </option>
                  ))
                )}
              </Select>
            </CardContent>
          </Card>

          <div className="grid gap-4 md:grid-cols-3">
            <Link href="/retail/catalog" className="block">
              <Card className="h-full transition-colors hover:border-cyan-500/40">
                <CardHeader>
                  <CardTitle className="flex items-center justify-between">
                    <span>Product Catalog</span>
                    <Badge variant="neutral">Foundation</Badge>
                  </CardTitle>
                  <CardDescription>Browse products and branch-specific stock levels.</CardDescription>
                </CardHeader>
              </Card>
            </Link>

            <Link href="/retail/orders" className="block">
              <Card className="h-full transition-colors hover:border-cyan-500/40">
                <CardHeader>
                  <CardTitle className="flex items-center justify-between">
                    <span>Customer Orders</span>
                    <Badge variant="neutral">Foundation</Badge>
                  </CardTitle>
                  <CardDescription>Place orders and track status across branches.</CardDescription>
                </CardHeader>
              </Card>
            </Link>

            <Link href="/retail/admin" className="block">
              <Card className="h-full transition-colors hover:border-amber-500/40">
                <CardHeader>
                  <CardTitle className="flex items-center justify-between">
                    <span>Retail Admin</span>
                    <Badge variant="warning">Admin Role</Badge>
                  </CardTitle>
                  <CardDescription>Manage inventory restocks, low-stock alerts, and orders.</CardDescription>
                </CardHeader>
              </Card>
            </Link>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Planned Retail Capabilities</CardTitle>
              <CardDescription>Architecture foundation ready; features will be built incrementally</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs text-slate-300">
              {statusQuery.data.planned_capabilities.map((item) => (
                <div key={item} className="rounded-lg border border-slate-800 bg-[#090E17] px-3 py-2">
                  {item}
                </div>
              ))}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
