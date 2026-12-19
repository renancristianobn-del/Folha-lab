import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnalysisResultView } from "@/features/analyses/AnalysisResultView";
import {
  ClientImagePreparationError,
  detectMagicMime,
  prepareUploadImage,
} from "@/lib/imagePrepare";
import { uploadPlantAnalysis } from "@/services/analyses";
import { ApiClientError } from "@/services/auth";

const originalFetch = global.fetch;

afterEach(() => {
  cleanup();
  global.fetch = originalFetch;
  vi.restoreAllMocks();
});

function makeMagicFile(header: number[], name: string, type = "", totalSize = 64): File {
  const bytes = new Uint8Array(Math.max(totalSize, header.length));
  bytes.set(header, 0);
  return new File([bytes], name, { type });
}

describe("Frente C — Mobile Image Preparation & Magic-Byte Detection", () => {
  it("detects JPEG, PNG, WebP, and HEIC magic bytes even with empty type and extensionless Android URI names", async () => {
    const jpegNoExt = makeMagicFile([0xff, 0xd8, 0xff, 0xe1, 0, 0, 0, 0, 0, 0, 0, 0], "100004512", "");
    const pngNoExt = makeMagicFile([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0], "image", "");
    const webpNoExt = makeMagicFile(
      [0x52, 0x49, 0x46, 0x46, 0, 0, 0, 0, 0x57, 0x45, 0x42, 0x50],
      "photo",
      ""
    );
    const heicFile = makeMagicFile(
      [0, 0, 0, 0x18, 0x66, 0x74, 0x79, 0x70, 0x68, 0x65, 0x69, 0x63],
      "IMG_1234.HEIC",
      "image/heic"
    );

    expect(await detectMagicMime(jpegNoExt)).toBe("image/jpeg");
    expect(await detectMagicMime(pngNoExt)).toBe("image/png");
    expect(await detectMagicMime(webpNoExt)).toBe("image/webp");
    expect(await detectMagicMime(heicFile)).toBe("image/heic");

    const preparedAndroid = await prepareUploadImage(jpegNoExt);
    expect(preparedAndroid.file.type).toBe("image/jpeg");
    expect(preparedAndroid.preparedSizeBytes).toBe(64);
  });

  it("rejects undecodable HEIC honestly without promising unsupported conversion", async () => {
    const heicFile = makeMagicFile(
      [0, 0, 0, 0x18, 0x66, 0x74, 0x79, 0x70, 0x68, 0x65, 0x69, 0x63],
      "IMG_9999.HEIC",
      "image/heic"
    );

    await expect(prepareUploadImage(heicFile)).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ClientImagePreparationError);
      const prepErr = err as ClientImagePreparationError;
      expect(prepErr.code).toBe("heic_unsupported");
      expect(prepErr.message).toMatch(/HEIC\/HEIF/i);
      return true;
    });
  });

  it("sends X-Request-ID correlation header, omits manual Content-Type, and handles HTTP 415 cleanly", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Tipo de mídia não suportado." }), { status: 415 })
      );
    global.fetch = fetchMock as unknown as typeof fetch;

    const detail = makeMagicFile([0xff, 0xd8, 0xff, 0xe0], "detalhe.jpg", "image/jpeg", 512);
    const overview = makeMagicFile([0xff, 0xd8, 0xff, 0xe0], "geral.jpg", "image/jpeg", 512);

    await expect(
      uploadPlantAnalysis({
        detailImage: detail,
        overviewImage: overview,
        idempotencyKey: "fl-mob-test-0001",
      })
    ).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.status).toBe(415);
      expect(apiErr.kind).toBe("validation");
      return true;
    });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers["X-Request-ID"]).toMatch(/^flreq-/);
    expect(headers["Idempotency-Key"]).toBe("fl-mob-test-0001");
    expect(headers["X-Requested-With"]).toBe("XMLHttpRequest");
    expect(headers["Content-Type"]).toBeUndefined();
  });
});

describe("Frente B — AnalysisResultView 3 Separated Confidence Indicators & Preliminary Distinction", () => {
  it("separates raw Pl@ntNet score, evidence support, uncalibrated probability, and preliminary screening state", () => {
    render(
      <AnalysisResultView
        analysis={{
          id: "ph-1",
          user_id: "u1",
          status: "completed",
          botanical_species_id: "sp-ph",
          scientific_name: "Philodendron burle-marxii",
          common_name: "Filodendro",
          family: "Araceae",
          genus: "Philodendron",
          confidence_score: 0.9,
          thumbnail_url: null,
          image_count: 2,
          gbif_taxon_key: 2871001,
          taxonomic_rank: "species",
          identification_provider: "consolidated",
          identification_notice: "Identificação provável com sustentação moderada.",
          diagnosis_provider: "preliminary_visual",
          diagnosis_model: null,
          diagnosis_used_fallback: false,
          diagnosis_error_category: "timeout",
          diagnosis_notice:
            "Triagem visual preliminar limitada: os provedores de IA multimodal excederam o tempo limite.",
          providers_participated: [
            {
              provider: "plantnet",
              model: "plantnet-v2:all",
              operation: "botanical_identification",
              status: "success",
              latency_ms: 2072,
              error_category: null,
            },
            {
              provider: "gbif",
              model: "gbif-species-match-v1",
              operation: "taxonomic_enrichment",
              status: "success",
              latency_ms: 1085,
              error_category: null,
            },
            {
              provider: "gemini",
              model: "gemini-3.8-flash",
              operation: "multimodal_diagnosis",
              status: "timeout",
              latency_ms: 15156,
              error_category: "timeout",
            },
            {
              provider: "grok",
              model: "grok-4.7",
              operation: "multimodal_diagnosis",
              status: "error",
              latency_ms: 329,
              error_category: "invalid_input",
            },
          ],
          reconciliation: {
            status: "completed",
            confidence_tier: "moderate",
            raw_provider_score: 0.9,
            top_margin: 0.82,
            evidence_support_index: 0.8,
            calibrated_probability: null,
            calibration_status: "not_empirically_validated",
            missing_evidences: ["Verificação morfológica multimodal (Gemini/Grok indisponíveis)"],
            divergence_detected: false,
            user_alignment: "not_provided",
            user_declared_resolved_scientific_name: null,
            user_declared_resolved_family: null,
            favorable_evidence: ["Correspondência visual elevada no Pl@ntNet (90%)."],
            contrary_evidence: [],
            limitations: [],
            requires_new_photos: false,
            summary_notice: "Sustentação moderada.",
          },
          images: [],
          alternatives: [],
          health_diagnostic: {
            general_health: "healthy",
            visible_symptoms: ["Coloração verde predominante."],
            possible_diseases: [],
            water_stress_indicators: { assessment: "no_obvious_visual_sign", visual_note: "Confirme no substrato." },
            recommendations: ["Observar folhagem."],
            confidence_level: "low",
          },
          environmental_assessment: null,
          created_at: "2026-12-19T19:36:08Z",
          updated_at: "2026-12-19T19:36:08Z",
        }}
      />
    );

    expect(screen.getAllByText(/triagem visual preliminar \(limitada\)/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/score pl@ntnet \(bruto\)/i)).toBeInTheDocument();
    expect(screen.getByText(/sustentação taxonômica/i)).toBeInTheDocument();
    expect(screen.getByText(/probabilidade calibrada/i)).toBeInTheDocument();
    expect(screen.getByText(/indisponível até validação empírica/i)).toBeInTheDocument();
    expect(screen.getByText(/evidências ausentes/i)).toBeInTheDocument();
    expect(screen.getByText(/provedores participantes nesta execução/i)).toBeInTheDocument();
    expect(screen.getByText(/falha \(timeout\)/i)).toBeInTheDocument();
    expect(screen.getByText(/falha \(invalid_input\)/i)).toBeInTheDocument();
  });
});

describe("Phase 7.10 — Honest 4-Stage Multimodal Progress & No Duplicate Submission", () => {
  it("shows all 4 multimodal stages as in-progress without prematurely marking completion and prevents double-submit", async () => {
    const { NewAnalysisPanel } = await import("@/features/analyses/NewAnalysisPanel");
    const { fireEvent, waitFor } = await import("@testing-library/react");

    if (typeof URL.createObjectURL !== "function") {
      Object.defineProperty(URL, "createObjectURL", {
        writable: true,
        value: vi.fn(() => "blob:mock-preview"),
      });
    }
    if (typeof URL.revokeObjectURL !== "function") {
      Object.defineProperty(URL, "revokeObjectURL", {
        writable: true,
        value: vi.fn(),
      });
    }

    const pending: { resolve: ((value: Response) => void) | null } = { resolve: null };
    const fetchMock = vi.fn().mockImplementation(
      () =>
        new Promise<Response>((resolve) => {
          pending.resolve = resolve;
        })
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<NewAnalysisPanel onAnalysisCreated={vi.fn()} />);

    const detailInput = document.getElementById("plant-detail-input") as HTMLInputElement;
    const overviewInput = document.getElementById("plant-overview-input") as HTMLInputElement;
    const jpegBytes = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46, 0x49, 0x46, 0x00, 0x01, 0x01, 0x00, 0x00, 0x01]);
    const fileA = new File([jpegBytes], "detail.jpg", { type: "image/jpeg" });
    const fileB = new File([jpegBytes], "overview.jpg", { type: "image/jpeg" });

    fireEvent.change(detailInput, { target: { files: [fileA] } });
    fireEvent.change(overviewInput, { target: { files: [fileB] } });

    const submitBtn = await waitFor(() => {
      const btn = screen.getByRole("button", { name: /analisar fotografias/i });
      expect(btn).not.toBeDisabled();
      return btn;
    });

    fireEvent.click(submitBtn);
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByText(/processando análise multimodal no servidor/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/em processamento/i)).toHaveLength(4);
    expect(screen.queryByText(/etapa 1 concluída/i)).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    // Cleanly settle the pending promise
    pending.resolve?.(
      new Response(JSON.stringify({ detail: "Erro simulado" }), {
        status: 500,
        headers: { "Content-Type": "application/json" },
      })
    );
    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
  });
});
