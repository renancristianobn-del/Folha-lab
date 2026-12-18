"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiClientError,
  fetchCurrentUser,
  logoutUser,
  refreshAuthSession,
} from "@/services/auth";
import type { UserProfile } from "@/types/auth";

export interface UseAuthState {
  user: UserProfile | null;
  isLoading: boolean;
  error: string | null;
  reloadUser: () => Promise<UserProfile | null>;
  signOut: () => Promise<void>;
}

/**
 * Validates the current user session strictly against the backend (`/api/v1/auth/me`)
 * using HttpOnly cookies (no tokens stored in localStorage).
 */
export function useAuth(): UseAuthState {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const reloadUser = useCallback(async (): Promise<UserProfile | null> => {
    setIsLoading(true);
    setError(null);
    try {
      const profile = await fetchCurrentUser();
      setUser(profile);
      return profile;
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        try {
          const refreshed = await refreshAuthSession();
          setUser(refreshed.user);
          return refreshed.user;
        } catch {
          setUser(null);
          return null;
        }
      }
      setUser(null);
      setError(err instanceof Error ? err.message : "Não foi possível verificar sua sessão.");
      return null;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const signOut = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      setUser(null);
    }
  }, []);

  useEffect(() => {
    void reloadUser();
  }, [reloadUser]);

  return { user, isLoading, error, reloadUser, signOut };
}
