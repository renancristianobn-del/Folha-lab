import type { Metadata } from "next";
import { AuthCardLayout } from "@/features/auth/AuthCardLayout";
import { RegisterForm } from "@/features/auth/RegisterForm";

export const metadata: Metadata = {
  title: "Criar conta — FolhaLab",
  description: "Crie sua conta gratuita no FolhaLab para registrar análises botânicas.",
};

export default function RegisterPage() {
  return (
    <AuthCardLayout
      title="Criar conta"
      subtitle="Cadastre-se com segurança. Sua senha é protegida com Argon2id."
      footerText="Já possui conta?"
      footerLinkLabel="Entrar"
      footerLinkHref="/login"
    >
      <RegisterForm />
    </AuthCardLayout>
  );
}
