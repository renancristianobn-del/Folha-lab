import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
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
});
