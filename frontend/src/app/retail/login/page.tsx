"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { LogIn, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { ErrorState } from "@/components/ui/state-banner";
import { useRetailRole } from "@/components/retail/role-context";
import type { RetailRole } from "@/types/retail";

export default function RetailLoginPage() {
  const router = useRouter();
  const { login, register } = useRetailRole();

  const [mode, setMode] = React.useState<"login" | "register">("login");
  const [email, setEmail] = React.useState("");
  const [fullName, setFullName] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [role, setRole] = React.useState<RetailRole>("customer");
  const [adminCode, setAdminCode] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user =
        mode === "login"
          ? await login(email, password)
          : await register({
              email,
              full_name: fullName,
              password,
              role,
              admin_code: adminCode,
            });
      router.push(user.role === "admin" ? "/retail/admin" : "/retail");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md space-y-6 py-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">
          {mode === "login" ? "Sign In to NEXUS Retail" : "Create Retail Account"}
        </h1>
        <p className="mt-1 text-xs text-slate-400">
          Authenticate with your customer or administrator account. Passwords are hashed with scrypt.
        </p>
      </div>

      <Card>
        <CardHeader>
          <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-800 bg-[#090E17] p-1">
            {(["login", "register"] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => {
                  setMode(tab);
                  setError(null);
                }}
                className={`rounded-md py-1.5 text-xs font-medium capitalize cursor-pointer ${
                  mode === tab ? "bg-cyan-500/20 text-cyan-300" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {tab === "login" ? "Sign In" : "Register"}
              </button>
            ))}
          </div>
          <CardTitle className="pt-2">{mode === "login" ? "Account Credentials" : "New Account"}</CardTitle>
          <CardDescription>
            {mode === "login"
              ? "Enter your email and password to start a signed session."
              : "Minimum 8-character password required."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4 text-xs">
            {error ? <ErrorState title="Authentication Error" message={error} /> : null}

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Email</label>
              <Input
                type="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            {mode === "register" ? (
              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Full Name</label>
                <Input
                  required
                  minLength={2}
                  placeholder="Ayesha Khan"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
            ) : null}

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Password</label>
              <Input
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {mode === "register" ? (
              <>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Role</label>
                  <Select value={role} onChange={(e) => setRole(e.target.value as RetailRole)}>
                    <option value="customer">Customer (Shopping)</option>
                    <option value="admin">Administrator (Management)</option>
                  </Select>
                </div>
                {role === "admin" ? (
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Admin Invite Code (if configured in .env)
                    </label>
                    <Input
                      type="password"
                      placeholder="Optional unless RETAIL_ADMIN_CODE is set"
                      value={adminCode}
                      onChange={(e) => setAdminCode(e.target.value)}
                    />
                  </div>
                ) : null}
              </>
            ) : null}

            <Button type="submit" className="w-full" disabled={submitting}>
              {mode === "login" ? <LogIn className="h-3.5 w-3.5" /> : <UserPlus className="h-3.5 w-3.5" />}
              {submitting ? "Please wait..." : mode === "login" ? "Sign In" : "Create Account"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
