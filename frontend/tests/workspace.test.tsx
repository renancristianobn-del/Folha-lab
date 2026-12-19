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

function makeValidFile(name: string): File {
  return new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0])], name, {
    type: "image/jpeg",
  });
}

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

describe("NewAnalysisPanel (Dual-Photo Phase 7 Flow)", () => {
  it("rejects unsupported file formats client-side before calling the API", () => {
    render(<NewAnalysisPanel onAnalysisCreated={vi.fn()} />);

    const detailInput = document.getElementById("plant-detail-input") as HTMLInputElement;
    const badFile = new File(["texto"], "nota.txt", { type: "text/plain" });
    fireEvent.change(detailInput, { target: { files: [badFile] } });

    expect(screen.getByRole("alert")).toHaveTextContent(/formato não suportado/i);
    expect(uploadPlantAnalysisMock).not.toHaveBeenCalled();
  });

  it("requires both Fotografia A and Fotografia B, supports optional species hypothesis, and calls onAnalysisCreated", async () => {
    const onCreated = vi.fn();
    uploadPlantAnalysisMock.mockResolvedValueOnce({
      id: "a1",
      user_id: "u1",
      status: "completed",
      botanical_species_id: "sp1",
      scientific_name: "Lactuca sativa",
      common_name: "Alface americana",
      family: "Asteraceae",
      genus: "Lactuca",
      confidence_score: 0.88,
      thumbnail_url: "/api/v1/analyses/a1/images/img1",
      image_count: 2,
      gbif_taxon_key: 3140497,
      taxonomic_rank: "species",
      identification_provider: "consolidated",
      identification_notice: "Identificação provável.",
      images: [],
      alternatives: [],
      health_diagnostic: null,
      environmental_assessment: null,
      created_at: "2026-12-19T12:00:00Z",
      updated_at: "2026-12-19T12:00:00Z",
    });

    render(<NewAnalysisPanel onAnalysisCreated={onCreated} />);

    const detailInput = document.getElementById("plant-detail-input") as HTMLInputElement;
    const overviewInput = document.getElementById("plant-overview-input") as HTMLInputElement;
    const submitBtn = screen.getByRole("button", { name: /analisar fotografias/i });

    // Submit disabled until both photos are attached
    expect(submitBtn).toBeDisabled();
    fireEvent.change(detailInput, { target: { files: [makeValidFile("detalhe.jpg")] } });
    expect(submitBtn).toBeDisabled();

    fireEvent.change(overviewInput, { target: { files: [makeValidFile("geral.jpg")] } });
    expect(submitBtn).not.toBeDisabled();

    // Expand optional "Você sabe qual é a planta?" hypothesis panel
    fireEvent.click(screen.getByRole("button", { name: /você sabe qual é a planta/i }));
    fireEvent.change(screen.getByLabelText(/nome popular/i), {
      target: { value: "Alface americana" },
    });
    fireEvent.change(screen.getByLabelText(/nome científico/i), {
      target: { value: "Lactuca sativa" },
    });

    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(uploadPlantAnalysisMock).toHaveBeenCalledTimes(1);
      expect(onCreated).toHaveBeenCalledTimes(1);
    });

    const callArg = uploadPlantAnalysisMock.mock.calls[0][0];
    expect(callArg.detailImage.name).toBe("detalhe.jpg");
    expect(callArg.overviewImage.name).toBe("geral.jpg");
    expect(callArg.userDeclaredCommonName).toBe("Alface americana");
    expect(callArg.userDeclaredScientificName).toBe("Lactuca sativa");
    expect(callArg.idempotencyKey).toMatch(/^fl-/);
  });

  it("displays 4-step loading progress while dual-photo multimodal analysis is in flight", async () => {
    uploadPlantAnalysisMock.mockImplementationOnce(() => new Promise(() => {}));

    render(<NewAnalysisPanel onAnalysisCreated={vi.fn()} />);

    const detailInput = document.getElementById("plant-detail-input") as HTMLInputElement;
    const overviewInput = document.getElementById("plant-overview-input") as HTMLInputElement;
    fireEvent.change(detailInput, { target: { files: [makeValidFile("detalhe.jpg")] } });
    fireEvent.change(overviewInput, { target: { files: [makeValidFile("geral.jpg")] } });
    fireEvent.click(screen.getByRole("button", { name: /analisar fotografias/i }));

    expect(
      await screen.findByText(/processando par fotográfico/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/4 etapas em andamento/i);
    expect(screen.getByRole("status")).toHaveTextContent(/etapa a/i);
    expect(screen.getByRole("status")).toHaveTextContent(/etapa d/i);
  });
});

describe("AnalysisResultView (11-Section Scientific Report, Divergence, Fallback & Inconclusive)", () => {
  it("renders divergence alert, reconciliation evidence, morphology, nutritional hypotheses, Grok fallback, and references", () => {
    render(
      <AnalysisResultView
        analysis={{
          id: "a2",
          user_id: "u1",
          status: "inconclusive",
          botanical_species_id: "sp1",
          scientific_name: "Lepidium sativum",
          common_name: "Mastruço",
          family: "Brassicaceae",
          genus: "Lepidium",
          confidence_score: 0.7358,
          thumbnail_url: null,
          image_count: 2,
          taxonomic_divergence_detected: true,
          user_declared_plant: {
            common_name: "Alface americana",
            scientific_name: "Lactuca sativa",
            cultivar: null,
          },
          gbif_taxon_key: 5376565,
          taxonomic_rank: "species",
          identification_provider: "consolidated",
          identification_notice: "Divergência detectada entre hipótese do usuário e correspondência visual.",
          diagnosis_provider: "grok",
          diagnosis_model: "grok-4.7",
          diagnosis_used_fallback: true,
          diagnosis_notice:
            "Diagnóstico multimodal concluído via provedor alternativo (Grok/xAI).",
          reconciliation: {
            status: "inconclusive",
            confidence_tier: "inconclusive",
            raw_provider_score: 0.7358,
            top_margin: 0.6981,
            divergence_detected: true,
            user_alignment: "divergent",
            user_declared_resolved_scientific_name: "Lactuca sativa",
            user_declared_resolved_family: "Asteraceae",
            favorable_evidence: ["Pl@ntNet retornou correspondência visual para Lepidium sativum."],
            contrary_evidence: [
              "Família informada pelo usuário (Asteraceae) diverge da família visual (Brassicaceae).",
            ],
            limitations: ["Plântulas jovens possuem baixa diferenciação foliar à distância."],
            requires_new_photos: true,
            summary_notice: "Divergência detectada.",
          },
          images: [],
          alternatives: [
            {
              scientific_name: "Eruca vesicaria",
              common_name: "Rúcula",
              family: "Brassicaceae",
              genus: "Eruca",
              confidence_score: 0.04,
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
                qualitative_confidence: "medium",
                supporting_symptoms: ["Clorose discreta em folhas basais."],
                non_matching_symptoms: ["Sem necrose extensa."],
                confirmation_method: "Monitorar exposição solar por 7 dias.",
                reference_ids: ["CURATED-LACTUCA-01"],
              },
            ],
            water_stress_indicators: {
              assessment: "mild_visual_variation_unconfirmed",
              visual_note: "Confirme a umidade fisicamente no substrato.",
            },
            recommendations: ["Observar verso das folhas e checar drenagem."],
            confidence_level: "medium",
            morphological_profile: {
              leaf_shape: "Folhas obovadas em roseta jovem",
              coloration: "Verde-claro uniforme",
              venation: "Nervura central evidente",
            },
            nutritional_hypotheses: [
              {
                nutrient: "Cálcio (Ca)",
                leaf_age_affected: "Folhas novas / ápices",
                symptom_pattern: "Queima marginal (tipburn) não observada neste estádio.",
                status: "requires_lab_confirmation",
                qualitative_confidence: "low",
                confirmation_method: "Análise química de solo e tecido foliar.",
                reference_ids: ["CURATED-LACTUCA-02"],
              },
            ],
            alternative_hypotheses: [
              {
                cause: "Estágio juvenil de plântula",
                rationale: "Folhas cotiledonares ou primárias dificultam separação visual.",
                qualitative_confidence: "high",
              },
            ],
          },
          environmental_assessment: {
            apparent_soil_characteristics: {
              surface_texture: "substrato orgânico escuro aparente",
              growth_space_note: "Jardineira com múltiplas mudas.",
              unverifiable_factors: ["pH do solo", "umidade real do substrato"],
            },
            lighting_assessment: "Luz indireta moderada",
            drainage_assessment: "Não verificável apenas pela foto",
            cultivation_recommendations: ["Garantir drenagem livre."],
            limitations: "Fotografias não medem pH nem nutrientes.",
          },
          scientific_references: [
            {
              ref_id: "CURATED-LACTUCA-01",
              source_name: "Embrapa Hortaliças",
              source_tier: "institutional_curated",
              topic: "Cultivo de alface",
              title: "Sistemas de Produção — Alface (Lactuca sativa)",
              url: "https://www.embrapa.br/hortalicas/alface",
              retrieved_at: "2026-12-19",
              summary: "Guia técnico institucional sobre fisiologia e manejo de alface.",
            },
          ],
          created_at: "2026-12-19T12:00:00Z",
          updated_at: "2026-12-19T12:00:00Z",
        }}
      />
    );

    expect(screen.getByRole("alert")).toHaveTextContent(/divergência taxonômica detectada/i);
    expect(screen.getByText(/ia multimodal · grok \(xai\)/i)).toBeInTheDocument();
    expect(screen.getByText(/provedor alternativo \(grok\/xai\)/i)).toBeInTheDocument();
    expect(screen.getByText(/3\. características morfológicas observadas/i)).toBeInTheDocument();
    expect(screen.getByText(/folhas obovadas em roseta jovem/i)).toBeInTheDocument();
    expect(screen.getByText(/6\. possíveis deficiências nutricionais/i)).toBeInTheDocument();
    expect(screen.getByText(/cálcio \(ca\)/i)).toBeInTheDocument();
    expect(screen.getByText(/10\. limitações da análise/i)).toBeInTheDocument();
    expect(screen.getByText(/pH do solo/i)).toBeInTheDocument();
    expect(screen.getByText(/11\. referências científicas consultadas/i)).toBeInTheDocument();
    expect(screen.getByText(/embrapa hortaliças/i)).toBeInTheDocument();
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
          created_at: "2026-12-19T12:00:00Z",
          updated_at: "2026-12-19T12:00:00Z",
        }}
      />
    );

    expect(
      screen.getByRole("heading", { name: /identificação não conclusiva/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/^não conclusiva$/i)).toBeInTheDocument();
    expect(screen.getByText(/ia multimodal · gemini/i)).toBeInTheDocument();
  });
});
