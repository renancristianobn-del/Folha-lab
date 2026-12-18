"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useAuth, type UseAuthState } from "@/hooks/useAuth";

interface ProtectedRouteProps {
  children: (auth: UseAuthState) => ReactNode;
}

/**
 * Protects authenticated routes by verifying the HttpOnly session with FastAPI.
 * Unauthenticated visitors are redirected to `/login`.
 */
export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const router = useRouter();
  const auth = useAuth();

  useEffect(() => {
    if (!auth.isLoading && !auth.user) {
      router.replace("/login");
    }
  }, [auth.isLoading, auth.user, router]);

  if (auth.isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-graphite-50 px-6">
        <div className="rounded-xl border border-graphite-200 bg-white px-6 py-4 text-sm text-graphite-700">
          Verificando sua sessão com o FolhaLab...
        </div>
      </div>
    );
  }

  if (!auth.user) {
    return null;
  }

  return <>{children(auth)}</>;
}
