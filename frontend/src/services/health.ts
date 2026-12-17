import { getApiBaseUrl } from "@/lib/env";
import type { ApiHealthStatus } from "@/types/health";

/**
 * Queries the FastAPI liveness endpoint (`/api/v1/health`).
 */
export async function fetchApiHealth(signal?: AbortSignal): Promise<ApiHealthStatus> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`FolhaLab API health check failed with status ${response.status}.`);
  }

  return (await response.json()) as ApiHealthStatus;
}
