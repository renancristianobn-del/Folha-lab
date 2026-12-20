import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Criar conta",
  description: "Crie sua conta gratuita no FolhaLab para realizar análises botânicas por fotografia.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function CadastroLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
