import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AnalysisResultView } from "@/features/analyses/AnalysisResultView";
import { NewAnalysisPanel } from "@/features/analyses/NewAnalysisPanel";
import { WorkspaceShell } from "@/features/dashboard/WorkspaceShell";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: replaceMock,
    refresh: vi.fn(),
  }),
}));

const fetchDashboardStatsMock = vi.fn();
const fetchUserAnalysesMock = vi.fn();
const uploadPlantAnalysisMock = vi.fn();

vi.mock("@/services/analyses", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/analyses")>();
  return {
    ...actual,
    fetchDashboardStats: (...args: unknown[]) => fetchDashboardStatsMock(...args),
    fetchUserAnalyses: (...args: unknown[]) => fetchUserAnalysesMock(...args),
    uploadPlantAnalysis: (...args: unknown[]) => uploadPlantAnalysisMock(...args),
  };
});

vi.mock("@/services/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/auth")>();
  return {
    ...actual,
    fetchActiveSessions: vi.fn().mockResolvedValue([]),
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  URL.createObjectURL = vi.fn(() => "blob:mock-preview");
  URL.revokeObjectURL = vi.fn();
});

describe("WorkspaceShell", () => {
  it("displays personalized greeting, real zero counters, and empty history state", async () => {
    fetchDashboardStatsMock.mockResolvedValueOnce({
      total_analyses: 0,
      identified_species_count: 0,
      recent_analyses_7d: 0,
      conclusive_analyses_count: 0,
    });
    fetchUserAnalysesMock.mockResolvedValueOnce({
      items: [],
      count: 0,
      total: 0,
    });

    render(
      <WorkspaceShell
        user={{
          id: "u1",
          name: "Ana Botânica",
          email: "ana@folhalab.org",
          is_active: true,
          created_at: "2026-12-17T00:00:00Z",
          updated_at: "2026-12-17T00:00:00Z",
        }}
        onSignOut={vi.fn().mockResolvedValue(undefined)}
      />
    );

    expect(screen.getByRole("heading", { name: /olá, ana\./i })).toBeInTheDocument();
    expect(
      await screen.findByText(/você ainda não realizou nenhuma análise/i)
    ).toBeInTheDocument();

    // Navigate to "Minhas plantas" via sidebar
    fireEvent.click(screen.getAllByRole("button", { name: /minhas plantas/i })[0]);
    expect(screen.getByText(/nenhuma espécie identificada ainda/i)).toBeInTheDocument();
  });
});

describe("NewAnalysisPanel", () => {
  it("rejects unsupported file formats client-side before calling the API", () => {
    render(<NewAnalysisPanel onAnalysisCreated={vi.fn()} />);

    const input = document.getElementById("plant-photo-input") as HTMLInputElement;
    const badFile = new File(["texto"], "nota.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [badFile] } });

    expect(screen.getByRole("alert")).toHaveTextContent(/formato não suportado/i);
    expect(uploadPlantAnalysisMock).not.toHaveBeenCalled();
  });

  it("uploads a valid image to the API and invokes onAnalysisCreated", async () => {
    const onCreated = vi.fn();
    uploadPlantAnalysisMock.mockResolvedValueOnce({
      id: "a1",
      user_id: "u1",
      status: "completed",
      botanical_species_id: "sp1",
      scientific_name: "Monstera deliciosa",
      common_name: "Costela-de-adão",
      family: "Araceae",
      genus: "Monstera",
      confidence_score: 0.88,
      thumbnail_url: "/api/v1/analyses/a1/images/img1",
      gbif_taxon_key: 2868241,
      taxonomic_rank: "species",
      identification_provider: "consolidated",
      identification_notice: "Identificação provável.",
      images: [],
      alternatives: [],
      health_diagnostic: null,
      environmental_assessment: null,
      created_at: "2026-12-17T12:00:00Z",
      updated_at: "2026-12-17T12:00:00Z",
    });

    render(<NewAnalysisPanel onAnalysisCreated={onCreated} />);

    const input = document.getElementById("plant-photo-input") as HTMLInputElement;
    const validFile = new File([new Uint8Array([0xff, 0xd8, 0xff])], "folha.jpg", {
      type: "image/jpeg",
    });
    fireEvent.change(input, { target: { files: [validFile] } });
    fireEvent.click(screen.getByRole("button", { name: /analisar fotografia/i }));

    await waitFor(() => {
      expect(uploadPlantAnalysisMock).toHaveBeenCalledTimes(1);
      expect(onCreated).toHaveBeenCalledTimes(1);
    });
  });

  it("displays loading feedback while multimodal analysis is in flight", async () => {
    uploadPlantAnalysisMock.mockImplementationOnce(
      () => new Promise(() => {}) // stays pending to verify loading UI
    );

    render(<NewAnalysisPanel onAnalysisCreated={vi.fn()} />);

    const input = document.getElementById("plant-photo-input") as HTMLInputElement;
    const validFile = new File([new Uint8Array([0xff, 0xd8, 0xff])], "folha.jpg", {
      type: "image/jpeg",
    });
    fireEvent.change(input, { target: { files: [validFile] } });
    fireEvent.click(screen.getByRole("button", { name: /analisar fotografia/i }));

    expect(
      await screen.findByText(/analisando imagem e saúde visual/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/análise visual multimodal/i);
  });
});

describe("AnalysisResultView (Multimodal, Fallback, and Inconclusive States)", () => {
  it("renders Grok fallback notice, provider badge, environment, and unverifiable factors", () => {
    render(
      <AnalysisResultView
        analysis={{
          id: "a2",
          user_id: "u1",
          status: "completed",
          botanical_species_id: "sp1",
          scientific_name: "Monstera deliciosa",
          common_name: "Costela-de-adão",
          family: "Araceae",
          genus: "Monstera",
          confidence_score: 0.86,
          thumbnail_url: null,
          gbif_taxon_key: 2868241,
          taxonomic_rank: "species",
          identification_provider: "consolidated",
          identification_notice: "Identificação provável.",
          diagnosis_provider: "grok",
          diagnosis_model: "grok-4.7",
          diagnosis_used_fallback: true,
          diagnosis_notice:
            "Diagnóstico multimodal concluído via provedor alternativo (Grok/xAI).",
          images: [],
          alternatives: [
            {
              scientific_name: "Monstera adansonii",
              common_name: "Costela-de-eva",
              family: "Araceae",
              genus: "Monstera",
              confidence_score: 0.08,
            },
          ],
          health_diagnostic: {
            general_health: "mild_stress",
            visible_symptoms: ["Bordas levemente amareladas em folha inferior."],
            possible_diseases: [
              {
                category: "clorose",
                label: "Possível variação luminosa não confirmada",
                certainty: "hipotese_visual_nao_confirmada",
              },
            ],
            water_stress_indicators: {
              assessment: "mild_visual_variation_unconfirmed",
              visual_note: "Confirme a umidade fisicamente no substrato.",
            },
            recommendations: ["Observar verso das folhas."],
            confidence_level: "medium",
          },
          environmental_assessment: {
            apparent_soil_characteristics: {
              surface_texture: "substrato orgânico escuro aparente",
              growth_space_note: "Vaso proporcional à folhagem.",
              unverifiable_factors: ["pH do solo", "umidade real do substrato"],
            },
            lighting_assessment: "Luz indireta moderada",
            drainage_assessment: "Não verificável apenas pela foto",
            cultivation_recommendations: ["Garantir drenagem livre."],
            limitations: "Fotografias não medem pH nem nutrientes.",
          },
          created_at: "2026-12-18T12:00:00Z",
          updated_at: "2026-12-18T12:00:00Z",
        }}
      />
    );

    expect(screen.getByText(/ia multimodal · grok \(xai\)/i)).toBeInTheDocument();
    expect(screen.getByText(/provedor alternativo \(grok\/xai\)/i)).toBeInTheDocument();
    expect(screen.getByText(/ambiente de cultivo aparente/i)).toBeInTheDocument();
    expect(screen.getByText(/não verificável pela fotografia/i)).toBeInTheDocument();
    expect(screen.getByText(/pH do solo/i)).toBeInTheDocument();
  });

  it("renders inconclusive identification honestly without fabricating species", () => {
    render(
      <AnalysisResultView
        analysis={{
          id: "a3",
          user_id: "u1",
          status: "inconclusive",
          botanical_species_id: null,
          scientific_name: null,
          common_name: null,
          family: null,
          genus: null,
          confidence_score: null,
          thumbnail_url: null,
          gbif_taxon_key: null,
          taxonomic_rank: null,
          identification_provider: "plantnet",
          identification_notice: "Confiança insuficiente para confirmar a espécie.",
          diagnosis_provider: "gemini",
          diagnosis_model: "gemini-3.8-flash",
          diagnosis_used_fallback: false,
          diagnosis_notice: "A análise visual considerou a imagem inconclusiva.",
          images: [],
          alternatives: [],
          health_diagnostic: {
            general_health: "inconclusive",
            visible_symptoms: ["Imagem fora de foco."],
            possible_diseases: [],
            water_stress_indicators: {
              assessment: "inconclusive",
              visual_note: "Envie foto mais nítida.",
            },
            recommendations: ["Fotografar novamente em luz natural."],
            confidence_level: "low",
          },
          environmental_assessment: null,
          created_at: "2026-12-18T12:00:00Z",
          updated_at: "2026-12-18T12:00:00Z",
        }}
      />
    );

    expect(
      screen.getByRole("heading", { name: /identificação não conclusiva/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/sem confirmação de espécie/i)).toBeInTheDocument();
    expect(screen.getByText(/ia multimodal · gemini/i)).toBeInTheDocument();
  });
});
