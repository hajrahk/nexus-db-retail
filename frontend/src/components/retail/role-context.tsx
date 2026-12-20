"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { fetchApi } from "@/lib/api";
import type { RetailAuthResponse, RetailRole, RetailUser } from "@/types/retail";

const TOKEN_STORAGE_KEY = "nexus_retail_token";

interface RoleContextValue {
  user: RetailUser | null;
  token: string | null;
  role: RetailRole;
  isAuthenticated: boolean;
  isAuthReady: boolean;
  selectedBranchId: number;
  setSelectedBranchId: (branchId: number) => void;
  login: (email: string, password: string) => Promise<RetailUser>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    role: RetailRole;
    admin_code?: string;
  }) => Promise<RetailUser>;
  logout: () => Promise<void>;
}

const RoleContext = React.createContext<RoleContextValue | null>(null);

export function RoleProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [user, setUser] = React.useState<RetailUser | null>(null);
  const [token, setToken] = React.useState<string | null>(null);
  const [isAuthReady, setIsAuthReady] = React.useState<boolean>(false);
  const [selectedBranchId, setSelectedBranchId] = React.useState<number>(1);

  React.useEffect(() => {
    let active = true;
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(TOKEN_STORAGE_KEY) : null;
    const verify = async () => {
      if (!saved) {
        if (active) setIsAuthReady(true);
        return;
      }
      try {
        const me = await fetchApi<RetailUser>("/api/retail/auth/me", {
          headers: { Authorization: `Bearer ${saved}` },
        });
        if (active) {
          setToken(saved);
          setUser(me);
        }
      } catch {
        window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      } finally {
        if (active) setIsAuthReady(true);
      }
    };
    void verify();
    return () => {
      active = false;
    };
  }, []);

  const persistAuth = (res: RetailAuthResponse): RetailUser => {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    qc.invalidateQueries({ queryKey: ["retail"] });
    return res.user;
  };

  const login = async (email: string, password: string): Promise<RetailUser> => {
    const res = await fetchApi<RetailAuthResponse>("/api/retail/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    return persistAuth(res);
  };

  const register = async (payload: {
    email: string;
    full_name: string;
    password: string;
    role: RetailRole;
    admin_code?: string;
  }): Promise<RetailUser> => {
    const res = await fetchApi<RetailAuthResponse>("/api/retail/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return persistAuth(res);
  };

  const logout = async (): Promise<void> => {
    if (token) {
      try {
        await fetchApi("/api/retail/auth/logout", {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        });
      } catch {
        // clear local session even if backend call fails
      }
    }
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
    qc.invalidateQueries({ queryKey: ["retail"] });
  };

  return (
    <RoleContext.Provider
      value={{
        user,
        token,
        role: user?.role ?? "customer",
        isAuthenticated: Boolean(user && token),
        isAuthReady,
        selectedBranchId,
        setSelectedBranchId,
        login,
        register,
        logout,
      }}
    >
      {children}
    </RoleContext.Provider>
  );
}

export function useRetailRole(): RoleContextValue {
  const ctx = React.useContext(RoleContext);
  if (!ctx) {
    throw new Error("useRetailRole must be used inside RoleProvider");
  }
  return ctx;
}
