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

describe("Upload & Analysis E2E Error Classification", () => {
  it("builds FormData without manual Content-Type, includes credentials and CSRF header, and succeeds", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          id: "ana-e2e-1",
          user_id: "usr-1",
          status: "completed",
          botanical_species_id: "sp-1",
          scientific_name: "Monstera deliciosa",
          common_name: "Costela-de-adão",
          family: "Araceae",
          genus: "Monstera",
          confidence_score: "0.91",
          thumbnail_url: "/api/v1/analyses/ana-e2e-1/images/img-1",
          created_at: "2026-12-19T12:00:00Z",
          updated_at: "2026-12-19T12:00:00Z",
          gbif_taxon_key: 2868241,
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
              mime_type: "image/jpeg",
              file_size: 1024,
              image_url: "/api/v1/analyses/ana-e2e-1/images/img-1",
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
    const createObjUrl = vi.fn().mockReturnValue("blob:preview-1");
    URL.createObjectURL = createObjUrl;
    URL.revokeObjectURL = vi.fn();

    const { container } = render(<NewAnalysisPanel onAnalysisCreated={onCreated} />);
    const input = container.querySelector<HTMLInputElement>("#plant-photo-input");
    expect(input).not.toBeNull();

    const file = makeJpegFile();
    fireEvent.change(input!, { target: { files: [file] } });
    expect(createObjUrl).toHaveBeenCalledTimes(1);
    expect(screen.getByText("folha.jpg")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /analisar fotografia/i }));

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
    expect(headers["Content-Type"]).toBeUndefined();
    expect((init.body as FormData).get("image_type")).toBe("leaf");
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

      await expect(uploadPlantAnalysis(makeJpegFile(), "leaf")).rejects.toSatisfy((err: unknown) => {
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

  it("retries once on HTTP 401 after refreshing session, and surfaces auth error if refresh fails", async () => {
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
    const input = container.querySelector<HTMLInputElement>("#plant-photo-input")!;
    fireEvent.change(input, { target: { files: [makeJpegFile()] } });
    fireEvent.click(screen.getByRole("button", { name: /analisar fotografia/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/sessão expirou/i);
    });
    // Selected image stays available after error
    expect(screen.getByText("folha.jpg")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(String(fetchMock.mock.calls[1][0])).toMatch(/\/api\/v1\/auth\/refresh$/);
  });

  it("differentiates real network failures from request timeouts (AbortError)", async () => {
    global.fetch = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockRejectedValueOnce(new DOMException("Aborted", "AbortError")) as unknown as typeof fetch;

    await expect(uploadPlantAnalysis(makeJpegFile(), "leaf")).rejects.toSatisfy((err: unknown) => {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.kind).toBe("network");
      expect(apiErr.message).toMatch(/não foi possível conectar/i);
      return true;
    });

    await expect(uploadPlantAnalysis(makeJpegFile(), "leaf")).rejects.toSatisfy((err: unknown) => {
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

    await expect(uploadPlantAnalysis(makeJpegFile(), "leaf")).rejects.toSatisfy((err: unknown) => {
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

    await expect(uploadPlantAnalysis(makeJpegFile(), "leaf")).rejects.toSatisfy((err: unknown) => {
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
    const input = container.querySelector<HTMLInputElement>("#plant-photo-input")!;
    const form = container.querySelector<HTMLFormElement>("form")!;
    fireEvent.change(input, { target: { files: [makeJpegFile()] } });

    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    resolveUpload(new Response(JSON.stringify({ detail: "Erro teste" }), { status: 500 }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/erro teste/i);
    });
  });
});
