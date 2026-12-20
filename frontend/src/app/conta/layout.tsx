import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Perfil e Sessões",
  description: "Gerenciamento de perfil e sessões autenticadas no FolhaLab.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function ContaLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
