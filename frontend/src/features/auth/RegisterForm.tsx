"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ApiClientError, registerUser } from "@/services/auth";
import {
  validateRegisterForm,
  type FieldErrors,
  type RegisterFormValues,
} from "@/features/auth/validation";

const INITIAL_VALUES: RegisterFormValues = {
  name: "",
  email: "",
  password: "",
  confirmPassword: "",
};

export function RegisterForm() {
  const router = useRouter();
  const [values, setValues] = useState<RegisterFormValues>(INITIAL_VALUES);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors<RegisterFormValues>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setServerError(null);

    const errors = validateRegisterForm(values);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }

    setIsSubmitting(true);
    try {
      await registerUser({
        name: values.name.trim(),
        email: values.email.trim().toLowerCase(),
        password: values.password,
      });
      router.push("/dashboard");
      router.refresh();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.message);
      } else {
        setServerError("Não foi possível concluir o cadastro. Verifique sua conexão.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      {serverError && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {serverError}
        </div>
      )}

      <div className="space-y-1">
        <label htmlFor="register-name" className="block text-sm font-medium text-graphite-900">
          Nome completo
        </label>
        <input
          id="register-name"
          name="name"
          type="text"
          autoComplete="name"
          value={values.name}
          onChange={(e) => setValues((prev) => ({ ...prev, name: e.target.value }))}
          disabled={isSubmitting}
          placeholder="Ex.: Ana Botânica"
          className="w-full rounded-xl border border-graphite-200 bg-white px-3.5 py-2.5 text-sm text-graphite-900 outline-none transition focus:border-forest-700 focus:ring-2 focus:ring-leaf-100 disabled:bg-graphite-50"
        />
        {fieldErrors.name && <p className="text-xs text-red-700">{fieldErrors.name}</p>}
      </div>

      <div className="space-y-1">
        <label htmlFor="register-email" className="block text-sm font-medium text-graphite-900">
          E-mail
        </label>
        <input
          id="register-email"
          name="email"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={(e) => setValues((prev) => ({ ...prev, email: e.target.value }))}
          disabled={isSubmitting}
          placeholder="voce@exemplo.com"
          className="w-full rounded-xl border border-graphite-200 bg-white px-3.5 py-2.5 text-sm text-graphite-900 outline-none transition focus:border-forest-700 focus:ring-2 focus:ring-leaf-100 disabled:bg-graphite-50"
        />
        {fieldErrors.email && <p className="text-xs text-red-700">{fieldErrors.email}</p>}
      </div>

      <div className="space-y-1">
        <label htmlFor="register-password" className="block text-sm font-medium text-graphite-900">
          Senha
        </label>
        <input
          id="register-password"
          name="password"
          type="password"
          autoComplete="new-password"
          value={values.password}
          onChange={(e) => setValues((prev) => ({ ...prev, password: e.target.value }))}
          disabled={isSubmitting}
          placeholder="Mín. 8 caracteres, maiúscula, minúscula e número"
          className="w-full rounded-xl border border-graphite-200 bg-white px-3.5 py-2.5 text-sm text-graphite-900 outline-none transition focus:border-forest-700 focus:ring-2 focus:ring-leaf-100 disabled:bg-graphite-50"
        />
        {fieldErrors.password && <p className="text-xs text-red-700">{fieldErrors.password}</p>}
      </div>

      <div className="space-y-1">
        <label
          htmlFor="register-confirm-password"
          className="block text-sm font-medium text-graphite-900"
        >
          Confirmar senha
        </label>
        <input
          id="register-confirm-password"
          name="confirmPassword"
          type="password"
          autoComplete="new-password"
          value={values.confirmPassword}
          onChange={(e) => setValues((prev) => ({ ...prev, confirmPassword: e.target.value }))}
          disabled={isSubmitting}
          placeholder="Repita sua senha"
          className="w-full rounded-xl border border-graphite-200 bg-white px-3.5 py-2.5 text-sm text-graphite-900 outline-none transition focus:border-forest-700 focus:ring-2 focus:ring-leaf-100 disabled:bg-graphite-50"
        />
        {fieldErrors.confirmPassword && (
          <p className="text-xs text-red-700">{fieldErrors.confirmPassword}</p>
        )}
      </div>

      <button
        type="submit"
        disabled={isSubmitting}
        className="w-full rounded-xl bg-forest-800 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-forest-900 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {isSubmitting ? "Criando conta..." : "Criar conta"}
      </button>
    </form>
  );
}
