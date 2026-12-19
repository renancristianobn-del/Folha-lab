import { getApiBaseUrl } from "@/lib/env";
import type {
  AuthSessionResponse,
  LoginPayload,
  MessageResponse,
  RegisterPayload,
  SessionSummary,
  UserProfile,
} from "@/types/auth";

export type ApiErrorKind =
  | "network"
  | "timeout"
  | "auth"
  | "csrf"
  | "validation"
  | "storage"
  | "rate_limit"
  | "server";

export class ApiClientError extends Error {
  readonly status: number;
  readonly kind: ApiErrorKind;

  constructor(message: string, status: number, kind?: ApiErrorKind) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.kind = kind ?? classifyHttpStatus(status);
  }
}

export function classifyHttpStatus(status: number): ApiErrorKind {
  if (status === 401) return "auth";
  if (status === 403) return "csrf";
  if (status === 400 || status === 413 || status === 415 || status === 422) return "validation";
  if (status === 429) return "rate_limit";
  if (status === 502) return "storage";
  if (status >= 500) return "server";
  return "server";
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: string | Array<{ msg?: string }>;
    };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const firstMsg = body.detail[0]?.msg;
      if (firstMsg) {
        return firstMsg.replace(/^Value error,\s*/i, "");
      }
    }
  } catch {
    // Ignore non-JSON bodies
  }

  if (response.status === 401) {
    return "Sessão expirada ou credenciais inválidas.";
  }
  if (response.status === 429) {
    return "Muitas tentativas de login. Aguarde alguns instantes e tente novamente.";
  }
  return `Erro inesperado na comunicação com a API (HTTP ${response.status}).`;
}

async function authFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: {
      Accept: "application/json",
      "X-Requested-With": "XMLHttpRequest",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
    cache: "no-store",
  });

  if (!response.ok) {
    const message = await parseErrorMessage(response);
    throw new ApiClientError(message, response.status);
  }

  return (await response.json()) as T;
}

export function registerUser(payload: RegisterPayload): Promise<AuthSessionResponse> {
  return authFetch<AuthSessionResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginPayload): Promise<AuthSessionResponse> {
  return authFetch<AuthSessionResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function refreshAuthSession(): Promise<AuthSessionResponse> {
  return authFetch<AuthSessionResponse>("/auth/refresh", {
    method: "POST",
  });
}

export function logoutUser(): Promise<MessageResponse> {
  return authFetch<MessageResponse>("/auth/logout", {
    method: "POST",
  });
}

export function fetchCurrentUser(): Promise<UserProfile> {
  return authFetch<UserProfile>("/auth/me", {
    method: "GET",
  });
}

export function fetchActiveSessions(): Promise<SessionSummary[]> {
  return authFetch<SessionSummary[]>("/auth/sessions", {
    method: "GET",
  });
}
