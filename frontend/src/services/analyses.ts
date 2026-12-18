import { getApiBaseUrl } from "@/lib/env";
import { ApiClientError } from "@/services/auth";
import type {
  AnalysisImageType,
  DashboardStats,
  PlantAnalysisDetail,
  PlantAnalysisListResponse,
} from "@/types/analysis";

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
    // Ignore non-JSON error payloads
  }
  return `Erro ao comunicar com o servidor (HTTP ${response.status}).`;
}

async function analysesFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: {
      Accept: "application/json",
      "X-Requested-With": "XMLHttpRequest",
      ...init?.headers,
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new ApiClientError(await parseApiError(response), response.status);
  }

  return (await response.json()) as T;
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

  return analysesFetch<PlantAnalysisDetail>("/analyses/upload", {
    method: "POST",
    body: formData,
  });
}

export function resolveApiMediaUrl(relativePath: string | null): string | null {
  if (!relativePath) return null;
  if (relativePath.startsWith("http://") || relativePath.startsWith("https://")) {
    return relativePath;
  }
  return `${getApiBaseUrl()}${relativePath}`;
}
