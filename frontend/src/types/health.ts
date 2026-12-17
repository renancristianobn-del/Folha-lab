export interface ApiHealthStatus {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  database_target: "local" | "neon";
  timestamp: string;
}

export interface DatabaseHealthStatus {
  status: "ok" | "unavailable";
  database_target: "local" | "neon";
  database_name?: string | null;
  postgres_version?: string | null;
  server_time?: string | null;
  detail?: string | null;
}
