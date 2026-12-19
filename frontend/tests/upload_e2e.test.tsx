import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NewAnalysisPanel } from "@/features/analyses/NewAnalysisPanel";
import { ApiClientError } from "@/services/auth";
import { uploadPlantAnalysis } from "@/services/analyses";

const originalFetch = global.fetch;
const originalCreateObjectURL = URL.createObjectURL;
const originalRevokeObjectURL = URL.revokeObjectURL;

afterEach(() => {
  cleanup();
  global.fetch = originalFetch;
  URL.createObjectURL = originalCreateObjectURL;
  URL.revokeObjectURL = originalRevokeObjectURL;
  vi.restoreAllMocks();
});

function makeJpegFile(name = "folha.jpg", sizeBytes = 1024): File {
  const bytes = new Uint8Array(sizeBytes).fill(0xff);
  return new File([bytes], name, { type: "image/jpeg" });
}

function makeDualPayload() {
  return {
    detailImage: makeJpegFile("detalhe.jpg"),
    overviewImage: makeJpegFile("geral.jpg"),
    userDeclaredCommonName: "Alface americana",
    idempotencyKey: "fl-test-idem-0001",
  };
}

describe("Upload & Analysis E2E Error Classification (Dual-Photo Phase 7)", () => {
  it("builds dual-photo FormData without manual Content-Type, includes credentials, CSRF & Idempotency-Key headers, and succeeds", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          id: "ana-e2e-1",
          user_id: "usr-1",
          status: "completed",
          botanical_species_id: "sp-1",
          scientific_name: "Lactuca sativa",
          common_name: "Alface americana",
          family: "Asteraceae",
          genus: "Lactuca",
          confidence_score: "0.91",
          thumbnail_url: "/api/v1/analyses/ana-e2e-1/images/img-1",
          image_count: 2,
          created_at: "2026-12-19T12:00:00Z",
          updated_at: "2026-12-19T12:00:00Z",
          gbif_taxon_key: 3140497,
          taxonomic_rank: "species",
          identification_provider: "consolidated",
          identification_notice: "Identificação provável consolidada.",
          diagnosis_provider: "gemini",
          diagnosis_model: "gemini-3.8-flash",
          diagnosis_used_fallback: false,
          diagnosis_notice: null,
          images: [
            {
              id: "img-1",
              image_type: "leaf",
              capture_role: "detail",
              mime_type: "image/jpeg",
              file_size: 1024,
              image_url: "/api/v1/analyses/ana-e2e-1/images/img-1",
              created_at: "2026-12-19T12:00:00Z",
            },
            {
              id: "img-2",
              image_type: "whole_plant",
              capture_role: "overview",
              mime_type: "image/jpeg",
              file_size: 1024,
              image_url: "/api/v1/analyses/ana-e2e-1/images/img-2",
              created_at: "2026-12-19T12:00:00Z",
            },
          ],
          alternatives: [],
          health_diagnostic: null,
          environmental_assessment: null,
        }),
        { status: 201, headers: { "Content-Type": "application/json" } }
      )
    );
    global.fetch = fetchMock as unknown as typeof fetch;

    const onCreated = vi.fn();
    const createObjUrl = vi
      .fn()
      .mockReturnValueOnce("blob:preview-detail")
      .mockReturnValueOnce("blob:preview-overview");
    URL.createObjectURL = createObjUrl;
    URL.revokeObjectURL = vi.fn();

    const { container } = render(<NewAnalysisPanel onAnalysisCreated={onCreated} />);
    const detailInput = container.querySelector<HTMLInputElement>("#plant-detail-input");
    const overviewInput = container.querySelector<HTMLInputElement>("#plant-overview-input");
    expect(detailInput).not.toBeNull();
    expect(overviewInput).not.toBeNull();

    fireEvent.change(detailInput!, { target: { files: [makeJpegFile("detalhe.jpg")] } });
    fireEvent.change(overviewInput!, { target: { files: [makeJpegFile("geral.jpg")] } });
    expect(createObjUrl).toHaveBeenCalledTimes(2);
    expect(screen.getByText("detalhe.jpg")).toBeInTheDocument();
    expect(screen.getByText("geral.jpg")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /analisar fotografias/i }));

    await waitFor(() => {
      expect(onCreated).toHaveBeenCalledTimes(1);
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/analyses\/upload$/);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(init.body).toBeInstanceOf(FormData);
    const headers = init.headers as Record<string, string>;
    expect(headers["Accept"]).toBe("application/json");
    expect(headers["X-Requested-With"]).toBe("XMLHttpRequest");
    expect(headers["Idempotency-Key"]).toMatch(/^fl-/);
    expect(headers["Content-Type"]).toBeUndefined();
    const fd = init.body as FormData;
    expect(fd.get("detail_image")).toBeInstanceOf(File);
    expect(fd.get("overview_image")).toBeInstanceOf(File);
  });

  it.each([
    [400, "validation", /requisição inválida/i],
    [403, "csrf", /segurança|403/i],
    [413, "validation", /10 mb/i],
    [422, "validation", /validação de formato/i],
    [429, "rate_limit", /muitas requisições/i],
    [500, "server", /erro interno/i],
    [502, "storage", /armazenamento|502/i],
    [503, "server", /indisponível|503/i],
  ])(
    "classifies HTTP %i non-JSON response accurately without falling back to connection error",
    async (statusCode, expectedKind, expectedPattern) => {
      global.fetch = vi
        .fn()
        .mockResolvedValue(new Response("<html>proxy error</html>", { status: statusCode })) as unknown as typeof fetch;

      await expect(uploadPlantAnalysis(makeDualPayload())).rejects.toSatisfy((err: unknown) => {
        expect(err).toBeInstanceOf(ApiClientError);
        const apiErr = err as ApiClientError;
        expect(apiErr.status).toBe(statusCode);
        expect(apiErr.kind).toBe(expectedKind);
        expect(apiErr.message).toMatch(expectedPattern);
        expect(apiErr.message).not.toMatch(/não foi possível conectar ao servidor/i);
        return true;
      });
    }
  );

  it("retries once on HTTP 401 after refreshing session, keeping selected photos on auth error", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Token expirado." }), { status: 401 })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Refresh invalido." }), { status: 401 })
      );
    global.fetch = fetchMock as unknown as typeof fetch;

    const onCreated = vi.fn();
    URL.createObjectURL = vi.fn().mockReturnValue("blob:preview-auth");
    URL.revokeObjectURL = vi.fn();

    const { container } = render(<NewAnalysisPanel onAnalysisCreated={onCreated} />);
    const detailInput = container.querySelector<HTMLInputElement>("#plant-detail-input")!;
    const overviewInput = container.querySelector<HTMLInputElement>("#plant-overview-input")!;
    fireEvent.change(detailInput, { target: { files: [makeJpegFile("detalhe.jpg")] } });
    fireEvent.change(overviewInput, { target: { files: [makeJpegFile("geral.jpg")] } });
    fireEvent.click(screen.getByRole("button", { name: /analisar fotografias/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/sessão expirou/i);
    });
    // Both selected photos stay available after error
    expect(screen.getByText("detalhe.jpg")).toBeInTheDocument();
    expect(screen.getByText("geral.jpg")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(String(fetchMock.mock.calls[1][0])).toMatch(/\/api\/v1\/auth\/refresh$/);
  });

  it("differentiates real network failures from request timeouts (AbortError)", async () => {
    global.fetch = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockRejectedValueOnce(new DOMException("Aborted", "AbortError")) as unknown as typeof fetch;

    await expect(uploadPlantAnalysis(makeDualPayload())).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.kind).toBe("network");
      expect(apiErr.message).toMatch(/não foi possível conectar/i);
      return true;
    });

    await expect(uploadPlantAnalysis(makeDualPayload())).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.kind).toBe("timeout");
      expect(apiErr.message).toMatch(/tempo limite/i);
      return true;
    });
  });

  it("preserves non-401 retry error after successful refresh and never loops refresh", async () => {
    const fetchMock = vi
      .fn()
      // 1st upload -> 401
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Token expirado." }), { status: 401 })
      )
      // refresh -> 200 OK
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ user: { id: "u1" } }), { status: 200 })
      )
      // 2nd upload -> 502 storage error (MUST NOT be masked as 401)
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Falha no armazenamento ImageKit." }), { status: 502 })
      );
    global.fetch = fetchMock as unknown as typeof fetch;

    await expect(uploadPlantAnalysis(makeDualPayload())).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.status).toBe(502);
      expect(apiErr.kind).toBe("storage");
      expect(apiErr.message).toMatch(/ImageKit/i);
      return true;
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);

    // Double-401 MUST refresh at most once (3 calls total: upload -> refresh -> upload)
    const double401Mock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Expired" }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ user: { id: "u1" } }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Revoked" }), { status: 401 }));
    global.fetch = double401Mock as unknown as typeof fetch;

    await expect(uploadPlantAnalysis(makeDualPayload())).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      expect((err as ApiClientError).status).toBe(401);
      return true;
    });
    expect(double401Mock).toHaveBeenCalledTimes(3);
  });

  it("prevents duplicate uploads on rapid double-submit", async () => {
    let resolveUpload!: (res: Response) => void;
    const fetchMock = vi.fn().mockImplementation(
      () =>
        new Promise<Response>((resolve) => {
          resolveUpload = resolve;
        })
    );
    global.fetch = fetchMock as unknown as typeof fetch;

    URL.createObjectURL = vi.fn().mockReturnValue("blob:preview-double");
    URL.revokeObjectURL = vi.fn();

    const { container } = render(<NewAnalysisPanel onAnalysisCreated={vi.fn()} />);
    const detailInput = container.querySelector<HTMLInputElement>("#plant-detail-input")!;
    const overviewInput = container.querySelector<HTMLInputElement>("#plant-overview-input")!;
    const form = container.querySelector<HTMLFormElement>("form")!;
    fireEvent.change(detailInput, { target: { files: [makeJpegFile("detalhe.jpg")] } });
    fireEvent.change(overviewInput, { target: { files: [makeJpegFile("geral.jpg")] } });

    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    resolveUpload(new Response(JSON.stringify({ detail: "Erro teste" }), { status: 500 }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/erro teste/i);
    });
  });

  it("translates legacy backend 422 missing-file mismatch into retryable rollout notice without losing photos", async () => {
    global.fetch = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          detail: [{ loc: ["body", "file"], msg: "Field required", type: "missing" }],
        }),
        { status: 422, headers: { "Content-Type": "application/json" } }
      )
    ) as unknown as typeof fetch;

    await expect(uploadPlantAnalysis(makeDualPayload())).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.status).toBe(503);
      expect(apiErr.kind).toBe("server");
      expect(apiErr.message).toMatch(/finalizando a atualização/i);
      return true;
    });
  });
});
