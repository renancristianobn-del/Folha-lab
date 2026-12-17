# Especificação da API — FolhaLab

A API do FolhaLab é construída em **Python + FastAPI + Pydantic v2**, versionada via prefixo `/api/v1` e documentada automaticamente via OpenAPI em `/docs` (Swagger UI) e `/redoc`.

---

## 1. Convenções Gerais

- **Base URL local:** `http://localhost:8000`
- **Prefixo versionado:** `/api/v1`
- **Formato:** `application/json` (UTF-8)
- **Datas e horários:** ISO 8601 em UTC (`TIMESTAMPTZ` no PostgreSQL)
- **Identificadores:** UUID v4 para recursos de domínio
- **Segurança:** nunca retornar senhas, hashes, tokens secretos ou strings de conexão em respostas ou erros.

---

## 2. Endpoints Disponíveis na Fase 1 (Fundação)

### `GET /`
Retorna metadados básicos do serviço.

**Resposta `200 OK`:**
```json
{
  "name": "FolhaLab API",
  "slogan": "Entenda sua planta. Cuide melhor.",
  "version": "0.1.0",
  "environment": "development",
  "phase": "Phase 1 - Foundation",
  "docs_url": "/docs"
}
```

### `GET /api/v1/health`
Liveness check da aplicação (não depende de conexão com o banco).

**Resposta `200 OK`:**
```json
{
  "status": "ok",
  "service": "FolhaLab API",
  "version": "0.1.0",
  "environment": "development",
  "database_target": "local",
  "timestamp": "2026-12-17T14:30:00Z"
}
```

### `GET /api/v1/health/db`
Readiness check que executa a consulta SQL explícita `SELECT current_database(), version(), NOW()` contra o PostgreSQL ativo (`local` ou `neon`).

**Resposta `200 OK` (PostgreSQL acessível):**
```json
{
  "status": "ok",
  "database_target": "local",
  "database_name": "folhalab_dev",
  "postgres_version": "PostgreSQL 16.4 ...",
  "server_time": "2026-12-17T14:30:00.123456+00:00",
  "detail": null
}
```

**Resposta `503 Service Unavailable` (PostgreSQL indisponível):**
```json
{
  "status": "unavailable",
  "database_target": "local",
  "database_name": null,
  "postgres_version": null,
  "server_time": null,
  "detail": "Database connection failed (OperationalError)."
}
```

---

## 3. Endpoints Planejados para Fases Futuras

| Fase | Prefixo | Responsabilidade |
| --- | --- | --- |
| Fase 2 | `/api/v1/auth/*` | Cadastro, login, logout, refresh de sessão, perfil autenticado (Argon2). |
| Fase 3 | `/api/v1/analyses/*` | Criação de análise, upload validado de imagens, identificação botânica (Pl@ntNet + GBIF). |
| Fase 4 | `/api/v1/analyses/{id}/diagnosis` | Diagnóstico visual multimodal (Gemini + fallback Grok) e avaliação ambiental. |
| Fase 4 | `/api/v1/species/*` | Consulta ao catálogo taxonômico `botanical_species` (busca com `pg_trgm`). |
