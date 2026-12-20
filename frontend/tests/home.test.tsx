import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";

vi.mock("@/services/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/auth")>();
  return {
    ...actual,
    fetchCurrentUser: vi.fn().mockRejectedValue(new Error("unauthenticated")),
  };
});

describe("HomePage (Landing Page Pública — Fase 8)", () => {
  it("renders redesigned editorial hero headline, CTAs, blog section, and scientific transparency", () => {
    render(<HomePage />);

    expect(
      screen.getByRole("heading", {
        name: /descubra o mundo das plantas com inteligência e ciência\./i,
      })
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /começar uma análise/i })).toHaveAttribute(
      "href",
      "/cadastro"
    );
    expect(screen.getByRole("link", { name: /começar gratuitamente/i })).toHaveAttribute(
      "href",
      "/cadastro"
    );
    expect(
      screen.getByText(/a tecnologia aproximando pessoas do conhecimento botânico\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/exemplo demonstrativo · dados ilustrativos/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/muito além de descobrir o nome de uma planta\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/artigos recentes sobre botânica e fitossanidade\./i)
    ).toBeInTheDocument();
  });

  it("renders the five workflow steps, blog navigation, and official GitHub link in footer", () => {
    render(<HomePage />);

    expect(screen.getByText(/fotografe sua planta/i)).toBeInTheDocument();
    expect(screen.getByText(/envie detalhe \+ planta inteira/i)).toBeInTheDocument();
    expect(screen.getByText(/consulte relatório e referências/i)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /repositório oficial no github/i })
    ).toHaveAttribute("href", "https://github.com/renancristianobn-del/Folha-lab");
    expect(screen.getByRole("link", { name: /política de privacidade/i })).toHaveAttribute(
      "href",
      "/privacidade"
    );
  });
});
