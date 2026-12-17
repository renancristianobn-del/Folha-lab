import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomePage from "@/app/page";

describe("HomePage (Phase 1 Foundation)", () => {
  it("renders FolhaLab slogan and scientific principle disclaimer", () => {
    render(<HomePage />);

    expect(
      screen.getByRole("heading", { name: /entenda sua planta\. cuide melhor\./i })
    ).toBeInTheDocument();
    expect(screen.getByText(/fase 1 · fundação/i)).toBeInTheDocument();
    expect(
      screen.getByText(/nunca substituem medições físicas ou laboratoriais confirmadas/i)
    ).toBeInTheDocument();
  });

  it("lists the four core architectural pillars", () => {
    render(<HomePage />);

    expect(screen.getByText(/identificação botânica científica/i)).toBeInTheDocument();
    expect(screen.getByText(/diagnóstico visual transparente/i)).toBeInTheDocument();
    expect(screen.getByText(/avaliação de solo e ambiente/i)).toBeInTheDocument();
    expect(screen.getByText(/postgresql & sql transparente/i)).toBeInTheDocument();
  });
});
