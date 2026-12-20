"use client";

import * as React from "react";
import Link from "next/link";
import { Lock, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/state-banner";
import { useRetailRole } from "@/components/retail/role-context";
import type { RetailRole } from "@/types/retail";

export function RequireRetailAuth({
  allowedRoles,
  children,
}: {
  allowedRoles: RetailRole[];
  children: React.ReactNode;
}) {
  const { isAuthenticated, isAuthReady, user } = useRetailRole();

  if (!isAuthReady) {
    return <LoadingState label="Verifying retail session..." />;
  }

  if (!isAuthenticated || !user) {
    return (
      <Card className="border-slate-700">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 py-6 text-xs">
          <div className="flex items-start gap-3">
            <Lock className="mt-0.5 h-5 w-5 shrink-0 text-cyan-400" />
            <div>
              <p className="font-semibold text-slate-100">Sign In Required</p>
              <p className="mt-1 text-slate-400">
                Please sign in or register a NEXUS Retail account to access this page.
              </p>
            </div>
          </div>
          <Link href="/retail/login">
            <Button size="sm">Sign In / Register</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  if (!allowedRoles.includes(user.role)) {
    return (
      <Card className="border-amber-500/30 bg-amber-950/15">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 py-6 text-xs">
          <div className="flex items-start gap-3">
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
            <div>
              <p className="font-semibold text-amber-200">Access Restricted</p>
              <p className="mt-1 text-amber-200/80">
                Signed in as <span className="font-mono">{user.email}</span> ({user.role}). This route requires:{" "}
                <span className="font-mono">{allowedRoles.join(", ")}</span>.
              </p>
            </div>
          </div>
          <Link href="/retail">
            <Button variant="secondary" size="sm">
              Back to Storefront
            </Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return <>{children}</>;
}
