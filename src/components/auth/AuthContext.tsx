import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

import {
  ApiClientError,
  getAuthStatus,
  getCurrentSession,
  logoutUser,
  setCsrfToken,
  type AuthUser,
} from "@/lib/api";

interface AuthContextValue {
  hasAuthProvider: boolean;
  user: AuthUser | null;
  setupRequired: boolean;
  demoMode: boolean;
  isLoading: boolean;
  isOffline: boolean;
  sessionExpiredNotice: string | null;
  clearSessionNotice: () => void;
  applySession: (user: AuthUser, csrfToken: string) => void;
  signOut: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const DEFAULT_AUTH_CTX: AuthContextValue = {
  hasAuthProvider: false,
  user: null,
  setupRequired: false,
  demoMode: false,
  isLoading: false,
  isOffline: false,
  sessionExpiredNotice: null,
  clearSessionNotice: () => undefined,
  applySession: () => undefined,
  signOut: async () => undefined,
  refreshSession: async () => undefined,
};

const AuthContext = createContext<AuthContextValue>(DEFAULT_AUTH_CTX);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [sessionExpiredNotice, setSessionExpiredNotice] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ["auth-status"],
    queryFn: ({ signal }) => getAuthStatus(signal),
    retry: false,
  });

  const meQuery = useQuery({
    queryKey: ["auth-me"],
    queryFn: async ({ signal }) => {
      try {
        return await getCurrentSession(signal);
      } catch (err) {
        if (err instanceof ApiClientError && err.code === "session_expired") {
          setSessionExpiredNotice(err.message);
        }
        throw err;
      }
    },
    enabled: statusQuery.isSuccess && !statusQuery.data.setup_required,
    retry: false,
  });

  const isOffline =
    (statusQuery.isError &&
      (!(statusQuery.error instanceof ApiClientError) || statusQuery.error.isOffline)) ||
    (meQuery.isError && (!(meQuery.error instanceof ApiClientError) || meQuery.error.isOffline));

  const setupRequired = Boolean(statusQuery.data?.setup_required);
  const demoMode = Boolean(statusQuery.data?.demo_mode);
  const user = meQuery.data?.user ?? null;
  const isLoading =
    statusQuery.isPending || (statusQuery.isSuccess && !setupRequired && meQuery.isPending);

  const applySession = useCallback(
    (nextUser: AuthUser, csrfToken: string) => {
      setCsrfToken(csrfToken);
      setSessionExpiredNotice(null);
      queryClient.setQueryData(["auth-status"], {
        setup_required: false,
        demo_mode: statusQuery.data?.demo_mode ?? false,
        app_version: statusQuery.data?.app_version ?? "1.0.0",
      });
      queryClient.setQueryData(["auth-me"], {
        user: nextUser,
        csrf_token: csrfToken,
        expires_at: new Date(Date.now() + 24 * 3600 * 1000).toISOString(),
      });
      void queryClient.invalidateQueries();
    },
    [queryClient, statusQuery.data?.app_version, statusQuery.data?.demo_mode],
  );

  const signOut = useCallback(async () => {
    await logoutUser();
    queryClient.removeQueries({ queryKey: ["auth-me"] });
    queryClient.clear();
    await statusQuery.refetch();
  }, [queryClient, statusQuery]);

  const refreshSession = useCallback(async () => {
    await statusQuery.refetch();
    await meQuery.refetch();
  }, [meQuery, statusQuery]);

  return (
    <AuthContext.Provider
      value={{
        hasAuthProvider: true,
        user,
        setupRequired,
        demoMode,
        isLoading,
        isOffline,
        sessionExpiredNotice,
        clearSessionNotice: () => setSessionExpiredNotice(null),
        applySession,
        signOut,
        refreshSession,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}
