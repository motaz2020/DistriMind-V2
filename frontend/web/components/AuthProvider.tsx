"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { ApiError, apiRequest, streamRequest } from "@/lib/api";
import type { StreamEvent, Tokens, User } from "@/lib/types";

const STORAGE_KEY = "distrimind.tokens.v1";

interface AuthContextValue {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (payload: Record<string, unknown>) => Promise<void>;
  logout: () => Promise<void>;
  api: <T>(path: string, init?: RequestInit) => Promise<T>;
  stream: (
    path: string,
    body: unknown,
    onEvent: (event: StreamEvent) => void,
  ) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredTokens(): Tokens | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Tokens) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const tokensRef = useRef<Tokens | null>(null);

  const persist = useCallback((tokens: Tokens | null) => {
    tokensRef.current = tokens;
    setUser(tokens?.user ?? null);
    if (typeof window !== "undefined") {
      if (tokens) {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens));
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    }
  }, []);

  const refresh = useCallback(async (): Promise<string> => {
    const current = tokensRef.current;
    if (!current?.refresh_token) {
      throw new ApiError(401, "session_expired", "Your session has expired. Please sign in again.");
    }
    const tokens = await apiRequest<Tokens>("/auth/refresh", {
      method: "POST",
      body: JSON.stringify({ refresh_token: current.refresh_token }),
    });
    persist(tokens);
    return tokens.access_token;
  }, [persist]);

  useEffect(() => {
    let cancelled = false;
    const bootstrap = async () => {
      const stored = readStoredTokens();
      if (!stored?.access_token) {
        setReady(true);
        return;
      }
      tokensRef.current = stored;
      try {
        const me = await apiRequest<User>("/auth/me", {}, stored.access_token);
        if (!cancelled) {
          setUser(me);
        }
      } catch (error) {
        if (error instanceof ApiError && error.status === 401 && stored.refresh_token) {
          try {
            const tokens = await apiRequest<Tokens>("/auth/refresh", {
              method: "POST",
              body: JSON.stringify({ refresh_token: stored.refresh_token }),
            });
            if (!cancelled) {
              persist(tokens);
            }
          } catch {
            if (!cancelled) {
              persist(null);
            }
          }
        } else if (!cancelled) {
          persist(null);
        }
      } finally {
        if (!cancelled) {
          setReady(true);
        }
      }
    };
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [persist]);

  const api = useCallback(
    async <T,>(path: string, init: RequestInit = {}): Promise<T> => {
      const accessToken = tokensRef.current?.access_token;
      try {
        return await apiRequest<T>(path, init, accessToken);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401 && tokensRef.current?.refresh_token) {
          const fresh = await refresh();
          return apiRequest<T>(path, init, fresh);
        }
        throw error;
      }
    },
    [refresh],
  );

  const stream = useCallback(
    async (
      path: string,
      body: unknown,
      onEvent: (event: StreamEvent) => void,
    ): Promise<void> => {
      const accessToken = tokensRef.current?.access_token;
      try {
        await streamRequest(path, body, accessToken, onEvent);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401 && tokensRef.current?.refresh_token) {
          const fresh = await refresh();
          await streamRequest(path, body, fresh, onEvent);
          return;
        }
        throw error;
      }
    },
    [refresh],
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await apiRequest<Tokens>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      persist(tokens);
    },
    [persist],
  );

  const signup = useCallback(
    async (payload: Record<string, unknown>) => {
      const tokens = await apiRequest<Tokens>("/auth/signup", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      persist(tokens);
    },
    [persist],
  );

  const logout = useCallback(async () => {
    const current = tokensRef.current;
    if (current?.refresh_token) {
      try {
        await apiRequest(
          "/auth/logout",
          {
            method: "POST",
            body: JSON.stringify({ refresh_token: current.refresh_token }),
          },
          current.access_token,
        );
      } catch {
        // Logging out locally must succeed even if the token was already revoked.
      }
    }
    persist(null);
  }, [persist]);

  return (
    <AuthContext.Provider value={{ user, ready, login, signup, logout, api, stream }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
