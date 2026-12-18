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

describe("HomePage (Landing Page Pública)", () => {
  it("renders editorial hero headline, CTAs, navbar, and scientific transparency section", () => {
    render(<HomePage />);

    expect(
      screen.getByRole("heading", {
        name: /conheça melhor suas plantas\. cuide delas com inteligência\./i,
      })
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /analisar minha planta/i })).toHaveAttribute(
      "href",
      "/cadastro"
    );
    expect(screen.getByRole("link", { name: /começar gratuitamente/i })).toHaveAttribute(
      "href",
      "/cadastro"
    );
    expect(
      screen.getByText(/ciência botânica ao alcance de todos\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/exemplo demonstrativo · dados ilustrativos/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/tecnologia honesta sobre seus próprios limites\./i)
    ).toBeInTheDocument();
  });

  it("renders the three workflow steps and official GitHub link in footer", () => {
    render(<HomePage />);

    expect(screen.getByText(/fotografe sua planta/i)).toBeInTheDocument();
    expect(screen.getByText(/envie a imagem para análise/i)).toBeInTheDocument();
    expect(
      screen.getByText(/consulte a identificação e os resultados/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /repositório oficial no github/i })
    ).toHaveAttribute("href", "https://github.com/renancristianobn-del/Folha-lab");
  });
});
