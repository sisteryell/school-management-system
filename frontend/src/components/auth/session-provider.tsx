"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type PropsWithChildren,
} from "react";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type AuthUser = {
  id: string;
  name: string;
  email: string;
  role: "SUPER_ADMIN" | "ADMIN" | "ACCOUNTANT" | "TEACHER" | "PARENT" | "STUDENT";
};

type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: AuthUser;
  csrf_token: string;
};

type SessionStatus = "loading" | "authenticated" | "unauthenticated" | "error";

type SessionContextValue = {
  user: AuthUser | null;
  status: SessionStatus;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<boolean>;
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>;
};

const SessionContext = createContext<SessionContextValue | null>(null);
let refreshInFlight: Promise<TokenResponse | null> | null = null;
let csrfInFlight: Promise<string> | null = null;

function fetchCsrfToken(): Promise<string> {
  if (!csrfInFlight) {
    csrfInFlight = fetch(`${apiBaseUrl}/auth/csrf`, {
      credentials: "include",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Unable to initialize session security");
        const body = (await response.json()) as { csrf_token: string };
        return body.csrf_token;
      })
      .finally(() => {
        csrfInFlight = null;
      });
  }
  return csrfInFlight;
}

function sharedRefresh(csrf: string): Promise<TokenResponse | null> {
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${apiBaseUrl}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
    })
      .then(async (response) => {
        if (response.status === 401) return null;
        if (!response.ok) throw new Error("Unable to refresh your session");
        return (await response.json()) as TokenResponse;
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

export function SessionProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [csrf, setCsrf] = useState("");
  const [status, setStatus] = useState<SessionStatus>("loading");

  const applySession = useCallback((session: TokenResponse | null) => {
    setAccessToken(session?.access_token ?? null);
    setUser(session?.user ?? null);
    setCsrf(session?.csrf_token ?? "");
    setStatus(session ? "authenticated" : "unauthenticated");
  }, []);

  const refresh = useCallback(async () => {
    try {
      const csrfToken = await fetchCsrfToken();
      setCsrf(csrfToken);
      const session = await sharedRefresh(csrfToken);
      applySession(session);
      return session !== null;
    } catch {
      setStatus("error");
      return false;
    }
  }, [applySession]);

  useEffect(() => {
    let active = true;
    async function initializeSession() {
      try {
        const csrfToken = await fetchCsrfToken();
        if (!active) return;
        setCsrf(csrfToken);
        const session = await sharedRefresh(csrfToken);
        if (active) applySession(session);
      } catch {
        if (active) setStatus("error");
      }
    }

    void initializeSession();
    return () => {
      active = false;
    };
  }, [applySession]);

  const login = useCallback(
    async (email: string, password: string) => {
      const response = await fetch(`${apiBaseUrl}/auth/login`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as
          | { detail?: string }
          | null;
        throw new Error(body?.detail ?? "Unable to sign in");
      }
      applySession((await response.json()) as TokenResponse);
    },
    [applySession],
  );

  const logout = useCallback(async () => {
    const response = await fetch(`${apiBaseUrl}/auth/logout`, {
      method: "POST",
      credentials: "include",
      headers: {
        "X-CSRF-Token": csrf,
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
    });
    if (!response.ok && response.status !== 401) {
      throw new Error("Unable to complete sign out");
    }
    applySession(null);
  }, [accessToken, applySession, csrf]);

  const apiFetch = useCallback(
    async (path: string, init: RequestInit = {}) => {
      const send = (token: string | null) => {
        const headers = new Headers(init.headers);
        if (token) headers.set("Authorization", `Bearer ${token}`);
        return fetch(`${apiBaseUrl}${path}`, {
          ...init,
          headers,
          credentials: "include",
        });
      };

      let response = await send(accessToken);
      if (response.status === 401) {
        const session = await sharedRefresh(csrf);
        applySession(session);
        if (session) response = await send(session.access_token);
      }
      return response;
    },
    [accessToken, applySession, csrf],
  );

  const value = useMemo(
    () => ({ user, status, login, logout, refresh, apiFetch }),
    [user, status, login, logout, refresh, apiFetch],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) {
    throw new Error("useSession must be used inside SessionProvider");
  }
  return value;
}
