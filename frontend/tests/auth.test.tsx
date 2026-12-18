import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoginForm } from "@/features/auth/LoginForm";
import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { RegisterForm } from "@/features/auth/RegisterForm";
import { validateLoginForm, validateRegisterForm } from "@/features/auth/validation";
import { ApiClientError } from "@/services/auth";

const pushMock = vi.fn();
const replaceMock = vi.fn();
const refreshMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: pushMock,
    replace: replaceMock,
    refresh: refreshMock,
  }),
}));

const registerUserMock = vi.fn();
const loginUserMock = vi.fn();
const fetchCurrentUserMock = vi.fn();
const refreshAuthSessionMock = vi.fn();
const logoutUserMock = vi.fn();

vi.mock("@/services/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/auth")>();
  return {
    ...actual,
    registerUser: (...args: unknown[]) => registerUserMock(...args),
    loginUser: (...args: unknown[]) => loginUserMock(...args),
    fetchCurrentUser: (...args: unknown[]) => fetchCurrentUserMock(...args),
    refreshAuthSession: (...args: unknown[]) => refreshAuthSessionMock(...args),
    logoutUser: (...args: unknown[]) => logoutUserMock(...args),
  };
});

beforeEach(() => {
  vi.clearAllMocks();
});

describe("auth form validation helpers", () => {
  it("rejects weak passwords and mismatched confirmation on register", () => {
    const errors = validateRegisterForm({
      name: "A",
      email: "invalido",
      password: "fraca",
      confirmPassword: "outra",
    });

    expect(errors.name).toBeDefined();
    expect(errors.email).toBeDefined();
    expect(errors.password).toBeDefined();
    expect(errors.confirmPassword).toBeDefined();
  });

  it("accepts valid login credentials format", () => {
    const errors = validateLoginForm({
      email: "ana@folhalab.org",
      password: "SenhaForte123",
    });
    expect(Object.keys(errors)).toHaveLength(0);
  });
});

describe("RegisterForm", () => {
  it("surfaces duplicate email error returned by the API", async () => {
    registerUserMock.mockRejectedValueOnce(
      new ApiClientError("Ja existe uma conta cadastrada com este e-mail.", 409)
    );

    render(<RegisterForm />);
    fireEvent.change(screen.getByLabelText(/nome completo/i), {
      target: { value: "Ana Botânica" },
    });
    fireEvent.change(screen.getByLabelText(/e-mail/i), {
      target: { value: "ana@folhalab.org" },
    });
    fireEvent.change(screen.getByLabelText(/^senha$/i), {
      target: { value: "SenhaForte123" },
    });
    fireEvent.change(screen.getByLabelText(/confirmar senha/i), {
      target: { value: "SenhaForte123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /criar conta/i }));

    expect(
      await screen.findByText(/ja existe uma conta cadastrada com este e-mail/i)
    ).toBeInTheDocument();
  });
});

describe("LoginForm", () => {
  it("submits valid credentials and redirects to /dashboard", async () => {
    loginUserMock.mockResolvedValueOnce({
      user: {
        id: "u1",
        name: "Ana",
        email: "ana@folhalab.org",
        is_active: true,
        created_at: "2026-12-17T00:00:00Z",
        updated_at: "2026-12-17T00:00:00Z",
      },
      session_id: "s1",
      token_type: "bearer",
      expires_at: "2026-12-17T00:30:00Z",
    });

    render(<LoginForm />);
    fireEvent.change(screen.getByLabelText(/e-mail/i), {
      target: { value: "ana@folhalab.org" },
    });
    fireEvent.change(screen.getByLabelText(/senha/i), {
      target: { value: "SenhaForte123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /entrar/i }));

    await waitFor(() => {
      expect(pushMock).toHaveBeenCalledWith("/dashboard");
    });
  });
});

describe("ProtectedRoute", () => {
  it("redirects unauthenticated users to /login", async () => {
    fetchCurrentUserMock.mockRejectedValueOnce(new ApiClientError("Não autorizado", 401));
    refreshAuthSessionMock.mockRejectedValueOnce(new ApiClientError("Sessão expirada", 401));

    render(
      <ProtectedRoute>
        {() => <div>Conteúdo Protegido</div>}
      </ProtectedRoute>
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
    expect(screen.queryByText(/conteúdo protegido/i)).not.toBeInTheDocument();
  });

  it("renders protected content when backend verifies the session", async () => {
    fetchCurrentUserMock.mockResolvedValueOnce({
      id: "u1",
      name: "Ana Botânica",
      email: "ana@folhalab.org",
      is_active: true,
      created_at: "2026-12-17T00:00:00Z",
      updated_at: "2026-12-17T00:00:00Z",
    });

    render(
      <ProtectedRoute>
        {({ user }) => <div>Bem-vinda, {user?.name}</div>}
      </ProtectedRoute>
    );

    expect(await screen.findByText(/bem-vinda, ana botânica/i)).toBeInTheDocument();
  });
});
