import type { Metadata } from "next";
import { AuthCardLayout } from "@/features/auth/AuthCardLayout";
import { LoginForm } from "@/features/auth/LoginForm";

export const metadata: Metadata = {
  title: "Entrar — FolhaLab",
  description: "Acesse sua conta FolhaLab com autenticação segura por cookies HttpOnly.",
};

export default function LoginPage() {
  return (
    <AuthCardLayout
      title="Entrar no FolhaLab"
      subtitle="Use seu e-mail e senha para acessar sua área autenticada."
      footerText="Ainda não tem conta?"
      footerLinkLabel="Criar conta"
      footerLinkHref="/cadastro"
    >
      <LoginForm />
    </AuthCardLayout>
  );
}
