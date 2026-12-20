"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-banner";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useAdminBranches } from "@/hooks/use-retail";

export default function RetailAdminBranchesPage() {
  const branchesQuery = useAdminBranches();
  const [search, setSearch] = React.useState("");
  const [region, setRegion] = React.useState("");

  const filtered = React.useMemo(() => {
    const list = branchesQuery.data ?? [];
    const q = search.trim().toLowerCase();
    return list.filter((b) => {
      if (region && b.region !== region) return false;
      if (!q) return true;
      return (
        b.name.toLowerCase().includes(q) ||
        b.branch_code.toLowerCase().includes(q) ||
        b.city.toLowerCase().includes(q) ||
        String(b.branch_id) === q
      );
    });
  }, [branchesQuery.data, search, region]);

  const regions = React.useMemo(() => {
    const set = new Set((branchesQuery.data ?? []).map((b) => b.region));
    return Array.from(set).sort();
  }, [branchesQuery.data]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">Branch & Inventory Management</h1>
        <p className="mt-1 text-xs text-slate-400">
          Inspect all 50 retail branches, their assigned logical shards, and low-stock counts.
        </p>
      </div>

      <RequireRetailAuth allowedRoles={["admin"]}>
        {branchesQuery.isLoading ? (
          <LoadingState label="Loading all 50 branches..." />
        ) : branchesQuery.error ? (
          <ErrorState title="Could not load branches" message={branchesQuery.error.message} />
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>All Branches ({filtered.length} shown)</CardTitle>
              <CardDescription>Select a branch to manage its shard-local inventory</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                  <Input
                    className="pl-8"
                    placeholder="Filter by ID, code, name, or city"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
                <Select value={region} onChange={(e) => setRegion(e.target.value)}>
                  <option value="">All Regions</option>
                  {regions.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </Select>
              </div>

              {filtered.length === 0 ? (
                <EmptyState title="No matching branches" description="Try clearing your search or region filter." />
              ) : (
                <div className="overflow-auto rounded-lg border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-900 text-slate-400">
                      <tr>
                        <th className="px-3 py-2">ID</th>
                        <th className="px-3 py-2">Code</th>
                        <th className="px-3 py-2">Name</th>
                        <th className="px-3 py-2">City / Region</th>
                        <th className="px-3 py-2">Shard</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2 text-right">Low Stock</th>
                        <th className="px-3 py-2 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80">
                      {filtered.map((b) => (
                        <tr key={b.branch_id} className="hover:bg-slate-900/40">
                          <td className="px-3 py-2 font-mono text-slate-200">{b.branch_id}</td>
                          <td className="px-3 py-2 font-mono text-slate-400">{b.branch_code}</td>
                          <td className="px-3 py-2 text-slate-100">{b.name}</td>
                          <td className="px-3 py-2 text-slate-400">
                            {b.city} · {b.region}
                          </td>
                          <td className="px-3 py-2 font-mono text-cyan-300">{b.shard_name}</td>
                          <td className="px-3 py-2">
                            <Badge variant={b.is_active ? "success" : "neutral"}>
                              {b.is_active ? "Active" : "Inactive"}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-right">
                            <Badge variant={b.low_stock_count > 0 ? "warning" : "neutral"}>
                              {b.low_stock_count}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-right">
                            <Link href={`/retail/admin/branches/${b.branch_id}`}>
                              <Button variant="secondary" size="sm">
                                Inventory
                                <ArrowRight className="h-3.5 w-3.5" />
                              </Button>
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </RequireRetailAuth>
    </div>
  );
}
