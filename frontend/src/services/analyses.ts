import { getApiBaseUrl } from "@/lib/env";
import { ApiClientError, classifyHttpStatus, refreshAuthSession } from "@/services/auth";
import type {
  AnalysisImageType,
  DashboardStats,
  PlantAnalysisDetail,
  PlantAnalysisListResponse,
} from "@/types/analysis";

const DEFAULT_READ_TIMEOUT_MS = 20_000;
const UPLOAD_ANALYSIS_TIMEOUT_MS = 95_000;

let inFlightRefresh: Promise<void> | null = null;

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
      return "Requisição inválida ao enviar a fotografia. Verifique o arquivo selecionado.";
    case 401:
      return "Sua sessão expirou ou não está autenticada. Faça login novamente para continuar.";
    case 403:
      return "Validação de segurança ou permissão recusada pelo servidor (HTTP 403). Recarregue a página e tente novamente.";
    case 413:
      return "A imagem excede o limite máximo de 10 MB permitido pelo servidor.";
    case 422:
      return "A fotografia enviada não passou na validação de formato ou integridade.";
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

async function parseApiError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: string | Array<{ msg?: string }>;
    };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body.detail) && body.detail[0]?.msg) {
      return body.detail[0].msg.replace(/^Value error,\s*/i, "");
    }
  } catch {
    // Non-JSON error payload (e.g. reverse proxy 502/503 HTML page)
  }
  return fallbackMessageForStatus(response.status);
}

interface AnalysesFetchOptions {
  timeoutMs?: number;
  allowRefreshRetry?: boolean;
}

async function analysesFetch<T>(
  path: string,
  init?: RequestInit,
  options: AnalysesFetchOptions = {}
): Promise<T> {
  const { timeoutMs = DEFAULT_READ_TIMEOUT_MS, allowRefreshRetry = true } = options;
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
        ...init?.headers,
      },
      cache: "no-store",
      signal: init?.signal ?? controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiClientError(
        "O processamento da imagem excedeu o tempo limite. O servidor pode estar inicializando ou sobrecarregado; tente novamente em instantes.",
        0,
        "timeout"
      );
    }
    throw new ApiClientError(
      "Não foi possível conectar ao servidor do FolhaLab. Verifique sua conexão ou tente novamente em alguns segundos.",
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
        "Sua sessão expirou ou não está autenticada. Faça login novamente para enviar a fotografia.",
        401,
        "auth"
      );
    }

    return await analysesFetch<T>(path, init, {
      timeoutMs,
      allowRefreshRetry: false,
    });
  }

  if (!response.ok) {
    const message = await parseApiError(response);
    throw new ApiClientError(message, response.status, classifyHttpStatus(response.status));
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
  file: File,
  imageType: AnalysisImageType
): Promise<PlantAnalysisDetail> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("image_type", imageType);

  return analysesFetch<PlantAnalysisDetail>(
    "/analyses/upload",
    {
      method: "POST",
      body: formData,
    },
    { timeoutMs: UPLOAD_ANALYSIS_TIMEOUT_MS }
  );
}

export function resolveApiMediaUrl(relativePath: string | null): string | null {
  if (!relativePath) return null;
  if (relativePath.startsWith("http://") || relativePath.startsWith("https://")) {
    return relativePath;
  }
  return `${getApiBaseUrl()}${relativePath}`;
}
