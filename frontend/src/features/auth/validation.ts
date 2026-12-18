export interface RegisterFormValues {
  name: string;
  email: string;
  password: string;
  confirmPassword: string;
}

export interface LoginFormValues {
  email: string;
  password: string;
}

export type FieldErrors<T> = Partial<Record<keyof T, string>>;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateRegisterForm(values: RegisterFormValues): FieldErrors<RegisterFormValues> {
  const errors: FieldErrors<RegisterFormValues> = {};
  const trimmedName = values.name.trim();
  const trimmedEmail = values.email.trim();

  if (trimmedName.length < 2) {
    errors.name = "Informe seu nome completo (mínimo de 2 caracteres).";
  }

  if (!EMAIL_PATTERN.test(trimmedEmail)) {
    errors.email = "Informe um endereço de e-mail válido.";
  }

  if (values.password.length < 8) {
    errors.password = "A senha deve ter pelo menos 8 caracteres.";
  } else if (!/[A-Z]/.test(values.password)) {
    errors.password = "A senha deve conter ao menos uma letra maiúscula.";
  } else if (!/[a-z]/.test(values.password)) {
    errors.password = "A senha deve conter ao menos uma letra minúscula.";
  } else if (!/\d/.test(values.password)) {
    errors.password = "A senha deve conter ao menos um número.";
  }

  if (values.confirmPassword !== values.password) {
    errors.confirmPassword = "As senhas não conferem.";
  }

  return errors;
}

export function validateLoginForm(values: LoginFormValues): FieldErrors<LoginFormValues> {
  const errors: FieldErrors<LoginFormValues> = {};

  if (!EMAIL_PATTERN.test(values.email.trim())) {
    errors.email = "Informe um endereço de e-mail válido.";
  }

  if (!values.password) {
    errors.password = "Informe sua senha.";
  }

  return errors;
}
