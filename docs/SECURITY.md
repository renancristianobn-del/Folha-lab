# Política e Arquitetura de Segurança — FolhaLab

O FolhaLab é um **repositório público open source**. Todos os controles abaixo estão ativos no código-fonte desde as Fases 1 e 2.

---

## 1. Gestão de Segredos e Credenciais

- **Credenciais reais vivem exclusivamente no `.env` local** (ou secrets da plataforma de deploy), jamais no `.env.example`, jamais no histórico Git e jamais em logs/relatórios.
- `.gitignore` bloqueia `.env` e `.env.*`, permitindo apenas `.env.example` (contendo exclusivamente placeholders).
- `backend/alembic.ini` não contém senhas; `database/migrations/env.py` lê a URL em tempo de execução via `app.core.config.get_settings()`.
- `mask_database_url()` oculta senhas nos logs de inicialização.
- `GET /api/v1/health/db` nunca expõe URLs de conexão nem stack traces brutos em respostas de erro.
- Variáveis com prefixo `NEXT_PUBLIC_` no frontend são estritamente públicas — nenhuma chave privada usa esse prefixo.

---

## 2. Autenticação Própria (Implementada na Fase 2)

- **Hash de senhas com Argon2id (`argon2-cffi`):** `time_cost=3`, `memory_cost=65536 KiB`, `parallelism=4`, `hash_len=32`, `salt_len=16`. Nenhuma senha em texto puro é persistida ou registrada em logs.
- **Mitigação de enumeração de contas:** respostas de login inválido retornam mensagem genérica (`401 Unauthorized`) e executam verificação contra hash dummy Argon2id quando o e-mail não existe, reduzindo diferenças de tempo de resposta.
- **Cookies `HttpOnly`, `SameSite=Lax` e `Secure`:**
  - `folhalab_access_token` (JWT HS256 de curta duração, padrão 30 min) e `folhalab_refresh_token` (token opaco de alta entropia, escopo restrito a `/api/v1/auth`) são entregues exclusivamente via cookies `HttpOnly`.
  - O frontend **não** armazena tokens em `localStorage` ou `sessionStorage`.
  - `Secure=True` é ativado automaticamente em `staging` e `production`.
- **Sessões revogáveis e rotação de refresh token (`user_sessions`):**
  - O banco persiste apenas o digest **SHA-256** (`CHAR(64)`) do refresh token.
  - `POST /api/v1/auth/refresh` rotaciona o hash atomicamente (`WHERE id = :session_id AND refresh_token_hash = :old_hash`), invalidando imediatamente o token anterior.
  - `POST /api/v1/auth/logout` define `revoked_at = NOW()`, revogando imediatamente o acesso em todas as rotas protegidas.
- **Proteção CSRF em profundidade (`backend/app/core/csrf.py`):**
  - Requisições mutáveis (`POST`, `PUT`, `PATCH`, `DELETE`) autenticadas por cookie passam por validação estrita de `Origin`/`Referer` contra `CORS_ORIGINS`, verificação de `Sec-Fetch-Site` e exigência do cabeçalho não-simples `X-Requested-With: XMLHttpRequest` (enviado pelo cliente tipado do frontend).
  - Respostas HTTP recebem cabeçalhos de segurança (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`) e `Cache-Control: no-store` em `/api/v1/auth/*`.
- **Chaves de provedores de IA e ImageKit:** `GEMINI_API_KEY` (header `x-goog-api-key`), `XAI_API_KEY` (header `Authorization: Bearer`), `PLANTNET_API_KEY` e `IMAGEKIT_PRIVATE_KEY` existem apenas no backend, nunca são gravadas em `ai_provider_logs`, nunca aparecem em logs (inclusive `httpx`/`httpcore` configurados em nível `WARNING` para impedir vazamento de query strings ou URLs assinadas) e nunca são expostas no frontend.
- **Armazenamento privado (ImageKit / Local):** `ImageKitStorage` (`backend/app/services/imagekit_storage.py`) envia imagens normalizadas pelo Pillow com `is_private_file=True`, rejeita path traversal (`sanitize_storage_key`), não executa fallback silencioso para disco local e só entrega binários após validação de `user_id` em `GET /api/v1/analyses/{id}/images/{img_id}`, usando URL assinada de curta duração (`ik-t` + `ik-s`, padrão 300s) internamente no backend.
- **Guardas de configuração em produção (`backend/app/core/config.py`):**
  - Bloqueio em startup para `CORS_ORIGINS=*` com credenciais, `SameSite=none` sem `Secure=true`, `APP_DEBUG=true` em `production`, `AUTH_SECRET_KEY` padrão/fraca em `staging`/`production` e credenciais obrigatórias ausentes ou inválidas quando `STORAGE_BACKEND=imagekit`.
- **Proteção contra força bruta (`backend/app/core/rate_limit.py`):**
  - Janela deslizante limita tentativas falhas por `(ip, email)`, por `email` (contra ataques distribuídos) e por `ip`, retornando HTTP `429 Too Many Requests` com cabeçalho `Retry-After`.
  - `X-Forwarded-For` só é confiado quando `TRUST_PROXY_HEADERS=true` (atrás de reverse proxy confiável), impedindo bypass de rate limit por spoofing de cabeçalho.
  - **Pendência para escala horizontal:** o limitador atual usa memória de processo; ao escalar para múltiplas instâncias/workers de backend, migrar para backend compartilhado (Redis ou tabela dedicada no PostgreSQL).
  - **Pendência de revogação de família de refresh token:** tokens rotacionados antigos já são rejeitados (`401`); detecção de reuso com revogação automática de toda a família de sessões ficará prevista para evolução futura do schema.

---

## 3. Segurança de Banco de Dados e Isolamento de Dados

- **Prevenção de SQL Injection:** 100% das consultas SQL explícitas em `backend/app/repositories/` usam parâmetros vinculados (`sqlalchemy.text("... :param ...")`).
- **SSL obrigatório no Neon:** `normalize_postgresql_url(..., require_ssl=True)` garante `sslmode=require`.
- **Isolamento estrito por usuário (Anti-IDOR):** toda consulta em `plant_analyses` e `user_sessions` filtra por `user_id = :current_user_id`. Tentativas de acessar recursos de outro usuário retornam `404 Not Found` sem confirmar a existência do ID.
- **Telemetria segura (`ai_provider_logs`):** esquema não possui colunas para API keys, cabeçalhos `Authorization` ou dados pessoais.

---

## 4. Próximos Controles (Fases 3–5)

- **Fase 3:** Validação real de imagens via Pillow (magic bytes + decodificação), limite de tamanho, remoção de metadados EXIF (ex.: geolocalização) e armazenamento isolado fora da árvore de código.
- **Fase 4/5:** Rate limiting distribuído (ex.: Redis ou PostgreSQL) para múltiplas réplicas e recuperação de senha com tokens de uso único quando SMTP estiver configurado.
