"use client";

import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { WorkspaceShell } from "@/features/dashboard/WorkspaceShell";

/**
 * Preserves `/conta` route without duplicating workspace code: opens the shared
 * authenticated workspace directly on the Profile & Active Sessions view.
 */
export default function AccountPage() {
  return (
    <ProtectedRoute>
      {({ user, signOut }) => (
        <WorkspaceShell user={user!} initialTab="perfil" onSignOut={signOut} />
      )}
    </ProtectedRoute>
  );
}
