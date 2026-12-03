import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { apiFetch, ensureCsrf } from "@/services/api";
import type { Me } from "@/types/api";

interface AuthContextValue {
  user: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<Me>;
  register: (input: { email: string; password: string; full_name: string; mobility_profile?: string }) => Promise<Me>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  hasRole: (...roles: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const next = await apiFetch<Me>("/auth/me");
      setUser(next);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void ensureCsrf()
      .then(refresh)
      .catch(() => {
        setLoading(false);
      });
  }, [refresh]);

  useEffect(() => {
    const handler = () => { queryClient.clear(); setUser(null); };
    window.addEventListener("accessgrid:unauthorized", handler);
    return () => window.removeEventListener("accessgrid:unauthorized", handler);
  }, [queryClient]);

  const login = useCallback(async (email: string, password: string) => {
    const response = await apiFetch<Omit<Me, "officer_id" | "department_id" | "jurisdiction_id" | "city_id" | "mobility_profiles">>(
      "/auth/login",
      { method: "POST", body: { email, password } },
    );
    const next = await apiFetch<Me>("/auth/me");
    queryClient.clear();
    setUser(next);
    void response;
    return next;
  }, [queryClient]);

  const register = useCallback(
    async (input: { email: string; password: string; full_name: string; mobility_profile?: string }) => {
      await apiFetch("/auth/register", { method: "POST", body: input });
      const next = await apiFetch<Me>("/auth/me");
      queryClient.clear();
      setUser(next);
      return next;
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } finally {
      queryClient.clear();
      setUser(null);
    }
  }, [queryClient]);

  const hasRole = useCallback(
    (...roles: string[]) => Boolean(user && roles.some((role) => user.roles.includes(role as Me["roles"][number]))),
    [user],
  );

  const value = useMemo<AuthContextValue>(
    () => ({ user, loading, login, register, logout, refresh, hasRole }),
    [user, loading, login, register, logout, refresh, hasRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
