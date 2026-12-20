import { getApiBaseUrl } from "@/lib/env";
import { ApiClientError, classifyHttpStatus, refreshAuthSession } from "@/services/auth";
import type {
  DashboardStats,
  DualPhotoUploadPayload,
  PlantAnalysisDetail,
  PlantAnalysisListResponse,
} from "@/types/analysis";

const DEFAULT_READ_TIMEOUT_MS = 20_000;
const UPLOAD_ANALYSIS_TIMEOUT_MS = 135_000;

let inFlightRefresh: Promise<void> | null = null;

function generateClientRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `flreq-${crypto.randomUUID().replace(/-/g, "").slice(0, 24)}`;
  }
  return `flreq-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function logUploadStage(stage: string, meta: Record<string, string | number | boolean | null>): void {
  if (typeof console !== "undefined" && typeof console.info === "function") {
    console.info("[FolhaLab:upload]", stage, meta);
  }
}

function runSingleFlightRefresh(): Promise<void> {
  if (!inFlightRefresh) {
    inFlightRefresh = refreshAuthSession()
      .then(() => undefined)
      .finally(() => {
        inFlightRefresh = null;
      });
  }
  return inFlightRefresh;
}

function fallbackMessageForStatus(status: number): string {
  switch (status) {
    case 400:
      return "Requisição inválida ao enviar as fotografias. Verifique os arquivos selecionados.";
    case 401:
      return "Sua sessão expirou ou não está autenticada. Faça login novamente para continuar.";
    case 403:
      return "Validação de segurança ou permissão recusada pelo servidor (HTTP 403). Recarregue a página e tente novamente.";
    case 413:
      return "Uma das imagens excede o limite máximo de 10 MB permitido pelo servidor.";
    case 415:
      return "Tipo de mídia não suportado pelo servidor (HTTP 415). Envie fotografias em JPEG, PNG ou WebP.";
    case 422:
      return "As fotografias enviadas não passaram na validação de formato, integridade ou qualidade mínima.";
    case 429:
      return "Muitas requisições em sequência. Aguarde alguns instantes e tente novamente.";
    case 502:
      return "Falha temporária ao comunicar com o serviço de armazenamento ou análise externa (HTTP 502). Tente novamente em instantes.";
    case 503:
      return "O servidor do FolhaLab está temporariamente indisponível ou inicializando (HTTP 503). Aguarde alguns segundos e tente novamente.";
    case 500:
      return "Erro interno ao processar a análise no servidor (HTTP 500). Tente novamente em instantes.";
    default:
      return `Erro ao comunicar com o servidor (HTTP ${status}).`;
  }
}

interface FastApiValidationItem {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
}

async function parseApiError(response: Response): Promise<{
  message: string;
  overrideStatus?: number;
}> {
  try {
    const body = (await response.json()) as {
      detail?: string | FastApiValidationItem[];
    };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return { message: body.detail };
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      // Detect temporary version skew if frontend deployed before backend finished rollout
      const isLegacySinglePhotoMismatch =
        response.status === 422 &&
        body.detail.some(
          (item) =>
            item.type === "missing" &&
            Array.isArray(item.loc) &&
            item.loc.includes("file")
        );
      if (isLegacySinglePhotoMismatch) {
        return {
          message:
            "A API do FolhaLab está finalizando a atualização para o novo fluxo de duas fotografias. Aguarde cerca de 1 minuto e tente novamente — suas imagens permanecem selecionadas.",
          overrideStatus: 503,
        };
      }
      if (body.detail[0]?.msg) {
        return { message: body.detail[0].msg.replace(/^Value error,\s*/i, "") };
      }
    }
  } catch {
    // Non-JSON error payload (e.g. reverse proxy 502/503 HTML page)
  }
  return { message: fallbackMessageForStatus(response.status) };
}

interface AnalysesFetchOptions {
  timeoutMs?: number;
  allowRefreshRetry?: boolean;
  requestId?: string;
}

async function analysesFetch<T>(
  path: string,
  init?: RequestInit,
  options: AnalysesFetchOptions = {}
): Promise<T> {
  const { timeoutMs = DEFAULT_READ_TIMEOUT_MS, allowRefreshRetry = true, requestId } = options;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/v1${path}`, {
      ...init,
      credentials: "include",
      headers: {
        Accept: "application/json",
        "X-Requested-With": "XMLHttpRequest",
        ...(requestId ? { "X-Request-ID": requestId } : {}),
        ...init?.headers,
      },
      cache: "no-store",
      signal: init?.signal ?? controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      if (requestId) {
        logUploadStage("upload_timeout", { requestId, timeoutMs });
      }
      throw new ApiClientError(
        "O processamento das fotografias excedeu o tempo limite. O servidor pode estar inicializando ou sobrecarregado; tente novamente em instantes.",
        0,
        "timeout"
      );
    }
    if (requestId) {
      logUploadStage("upload_network_error", {
        requestId,
        errorType: err instanceof Error ? err.name : "unknown",
      });
    }
    throw new ApiClientError(
      "Não foi possível conectar ao servidor do FolhaLab. Verifique sua conexão ou, no Safari iOS, confira se cookies entre sites não estão bloqueando a sessão.",
      0,
      "network"
    );
  } finally {
    clearTimeout(timeoutId);
  }

  if (response.status === 401 && allowRefreshRetry) {
    try {
      await runSingleFlightRefresh();
    } catch {
      throw new ApiClientError(
        "Sua sessão expirou ou não está autenticada. Faça login novamente para enviar as fotografias.",
        401,
        "auth"
      );
    }

    return await analysesFetch<T>(path, init, {
      timeoutMs,
      allowRefreshRetry: false,
      requestId,
    });
  }

  if (!response.ok) {
    const parsed = await parseApiError(response);
    const effectiveStatus = parsed.overrideStatus ?? response.status;
    if (requestId) {
      logUploadStage("upload_http_error", { requestId, status: effectiveStatus });
    }
    throw new ApiClientError(parsed.message, effectiveStatus, classifyHttpStatus(effectiveStatus));
  }

  if (requestId) {
    logUploadStage("upload_success", { requestId, status: response.status });
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiClientError(
      "O servidor retornou uma resposta inválida ao processar a análise. Tente novamente.",
      response.status,
      "server"
    );
  }
}

export function fetchDashboardStats(): Promise<DashboardStats> {
  return analysesFetch<DashboardStats>("/analyses/stats", { method: "GET" });
}

export function fetchUserAnalyses(limit = 12, offset = 0): Promise<PlantAnalysisListResponse> {
  return analysesFetch<PlantAnalysisListResponse>(
    `/analyses?limit=${limit}&offset=${offset}`,
    { method: "GET" }
  );
}

export function fetchAnalysisDetail(analysisId: string): Promise<PlantAnalysisDetail> {
  return analysesFetch<PlantAnalysisDetail>(`/analyses/${analysisId}`, { method: "GET" });
}

export function uploadPlantAnalysis(
  payload: DualPhotoUploadPayload
): Promise<PlantAnalysisDetail> {
  const formData = new FormData();
  formData.append("detail_image", payload.detailImage);
  formData.append("overview_image", payload.overviewImage);

  if (payload.userDeclaredCommonName?.trim()) {
    formData.append("user_declared_common_name", payload.userDeclaredCommonName.trim());
  }
  if (payload.userDeclaredScientificName?.trim()) {
    formData.append("user_declared_scientific_name", payload.userDeclaredScientificName.trim());
  }
  if (payload.userDeclaredCultivar?.trim()) {
    formData.append("user_declared_cultivar", payload.userDeclaredCultivar.trim());
  }

  const requestId = generateClientRequestId();
  const headers: Record<string, string> = {};
  if (payload.idempotencyKey?.trim()) {
    headers["Idempotency-Key"] = payload.idempotencyKey.trim();
  }

  logUploadStage("upload_start", {
    requestId,
    detailBytes: payload.detailImage.size,
    detailType: payload.detailImage.type || "unknown",
    overviewBytes: payload.overviewImage.size,
    overviewType: payload.overviewImage.type || "unknown",
    hasIdempotencyKey: Boolean(headers["Idempotency-Key"]),
  });

  // Never set Content-Type manually so the browser generates the multipart boundary cleanly
  return analysesFetch<PlantAnalysisDetail>(
    "/analyses/upload",
    {
      method: "POST",
      body: formData,
      headers,
    },
    { timeoutMs: UPLOAD_ANALYSIS_TIMEOUT_MS, requestId }
  );
}

export function resolveApiMediaUrl(relativePath: string | null): string | null {
  if (!relativePath) return null;
  if (relativePath.startsWith("http://") || relativePath.startsWith("https://")) {
    return relativePath;
  }
  return `${getApiBaseUrl()}${relativePath}`;
}
