"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { WorkspaceShell, type WorkspaceTab } from "@/features/dashboard/WorkspaceShell";

const VALID_TABS: WorkspaceTab[] = [
  "visao-geral",
  "nova-analise",
  "minhas-plantas",
  "historico",
  "perfil",
];

function DashboardInner() {
  const searchParams = useSearchParams();
  const rawTab = searchParams.get("tab") as WorkspaceTab | null;
  const initialTab: WorkspaceTab =
    rawTab && VALID_TABS.includes(rawTab) ? rawTab : "visao-geral";

  return (
    <ProtectedRoute>
      {({ user, signOut }) => (
        <WorkspaceShell user={user!} initialTab={initialTab} onSignOut={signOut} />
      )}
    </ProtectedRoute>
  );
}

export default function DashboardPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#f4f7f5] text-sm text-graphite-600">
          Carregando workspace do FolhaLab...
        </div>
      }
    >
      <DashboardInner />
    </Suspense>
  );
}
