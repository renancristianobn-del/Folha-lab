/**
 * Public frontend runtime configuration.
 * Only variables prefixed with NEXT_PUBLIC_ are exposed to the browser.
 */

const DEFAULT_API_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (!raw) {
    return DEFAULT_API_URL;
  }
  return raw.replace(/\/+$/, "");
}

export function getAppName(): string {
  return process.env.NEXT_PUBLIC_APP_NAME?.trim() || "FolhaLab";
}
