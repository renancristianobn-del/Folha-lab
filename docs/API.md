# Especificação da API — FolhaLab

A API do FolhaLab é construída em **Python 3.11 + FastAPI + Pydantic v2**, versionada em `/api/v1` e documentada automaticamente em `/docs` (Swagger UI) e `/redoc`.

---

## 1. Convenções e Segurança de Sessão

- **Base URL local:** `http://localhost:8000`
- **Prefixo versionado:** `/api/v1`
- **Autenticação:** cookies `HttpOnly` (`folhalab_access_token` e `folhalab_refresh_token`) com `SameSite=Lax` e `Secure` automático em staging/produção. O cabeçalho `Authorization: Bearer <access_token>` também é aceito para clientes de API.
- **Revogação imediata:** toda requisição autenticada valida tanto a assinatura/expiração do JWT quanto a vigência da sessão (`sid`) em `user_sessions` no PostgreSQL.
- **Isolamento de dados:** recursos vinculados a usuário (como `/api/v1/analyses/*`) filtram explicitamente por `user_id = :current_user_id` em SQL parametrizado.

---

## 2. Endpoints de Saúde (Fase 1)

| Método | Rota | Acesso | Descrição |
| --- | --- | --- | --- |
| `GET` | `/` | Público | Metadados básicos do serviço. |
| `GET` | `/api/v1/health` | Público | Liveness check da API, incluindo `upload_contract: "dual_photo_v2"` para descoberta progressiva de contrato. |
| `GET` | `/api/v1/health/db` | Público | Readiness check executando `SELECT current_database(), version(), NOW()` no PostgreSQL ativo (`neon` ou `local`). |

---

## 3. Endpoints de Autenticação Própria (Fase 2)

| Método | Rota | Acesso | Status Principais | Descrição |
| --- | --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Público | `201`, `409`, `422` | Cadastra usuário com hash **Argon2id**, valida força da senha, cria sessão em `user_sessions` e define cookies `HttpOnly`. |
| `POST` | `/api/v1/auth/login` | Público | `200`, `401`, `429` | Valida credenciais com Argon2id, aplica proteção contra força bruta (`429` + `Retry-After`), abre sessão e define cookies `HttpOnly`. |
| `POST` | `/api/v1/auth/refresh` | Cookie Refresh | `200`, `401` | Valida `folhalab_refresh_token` contra hash SHA-256 no PostgreSQL, rotaciona o refresh token atomicamente e emite novos cookies `HttpOnly`. |
| `POST` | `/api/v1/auth/logout` | Sessão/Público | `200` | Revoga a sessão atual (`revoked_at = NOW()`) no PostgreSQL e limpa os cookies `HttpOnly`. |
| `GET` | `/api/v1/auth/me` | Autenticado | `200`, `401` | Retorna o perfil público do usuário autenticado (sem `password_hash`). |
| `GET` | `/api/v1/auth/sessions` | Autenticado | `200`, `401` | Lista sessões ativas (não revogadas e não expiradas) do usuário autenticado. |

### Exemplo de Cadastro (`POST /api/v1/auth/register`)
```json
{
  "name": "Ana Botânica",
  "email": "ana@exemplo.com",
  "password": "SenhaForte123"
}
```

### Recuperação de senha
Não há infraestrutura SMTP/e-mail configurada na Fase 2; portanto, nenhum endpoint fictício de recuperação de senha foi criado. O fluxo com tokens temporários de uso único será adicionado quando o provedor transacional de e-mail for integrado.

---

## 4. Endpoints Protegidos de Análises, Upload Duplo e Inteligência Botânica (Fases 3–7)

| Método | Rota | Acesso | Status | Descrição |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/analyses/stats` | Autenticado | `200`, `401` | Retorna indicadores reais agregados em SQL para a conta autenticada (`total_analyses`, `identified_species_count`, `recent_analyses_7d`, `conclusive_analyses_count`). |
| `POST` | `/api/v1/analyses/upload` | Autenticado + CSRF | `201`, `401`, `403`, `413`, `422`, `502` | Recebe **duas fotografias obrigatórias** da mesma planta (`multipart/form-data`: `detail_image` — Fotografia A de detalhamento foliar + `overview_image` — Fotografia B de visão geral), campos opcionais de hipótese informada pelo usuário (`user_declared_common_name`, `user_declared_scientific_name`, `user_declared_cultivar`) e cabeçalho opcional `Idempotency-Key`. Executa validação de magic bytes/Pillow, avaliação de qualidade fotográfica (nitidez, luminosidade, cobertura foliar, resolução), remoção de EXIF, armazenamento privado no ImageKit (ou local em dev/testes) com rollback atômico, Pl@ntNet v2 multi-imagem + GBIF (nome aceito, sinônimos e nomes vernaculares) + reconciliação taxonômica independente (detectando divergências sem enviesar o modelo), RAG científico condicionado à espécie (catálogo institucional Embrapa/EPPO/Kew POWO + PubMed + EPPO opcional) e diagnóstico multimodal em 4 etapas (Gemini principal + Grok fallback com `max_completion_tokens`). Retorna relatório estruturado em 11 seções com referências verificáveis. |
| `POST` | `/api/v1/analyses` | Autenticado + CSRF | `201`, `401`, `403` | Cria registro inicial de `plant_analyses` (`status = 'pending'`) vinculado exclusivamente ao usuário autenticado. |
| `GET` | `/api/v1/analyses` | Autenticado | `200`, `401` | Lista análises paginadas (`limit`, `offset`) pertencentes apenas ao usuário autenticado com miniatura, espécie, família, contagem de fotos (`image_count`), indicador de divergência e total. |
| `GET` | `/api/v1/analyses/{analysis_id}` | Autenticado | `200`, `401`, `404` | Retorna relatório científico completo em 11 seções (identificação, grau de confiança/reconciliação, morfologia, condição visual geral, sintomas, hipóteses nutricionais condicionadas à espécie, doenças/pragas, hipóteses alternativas e ambiente, recomendações, limitações e referências científicas) apenas se pertencer ao usuário autenticado. |
| `GET` | `/api/v1/analyses/{analysis_id}/images/{image_id}` | Autenticado | `200`, `401`, `404`, `502` | Entrega binário da fotografia normalizada (`Cache-Control: private, max-age=300`) validando estritamente que a análise pertence ao usuário autenticado; quando `STORAGE_BACKEND=imagekit`, busca o arquivo privado internamente via URL assinada de curta duração sem expor chaves ou URLs permanentes. |

---

## 5. Próximos Endpoints (Evolução Futura)

- **Recuperação de senha:** fluxo seguro com tokens temporários de uso único após integração SMTP.
- **Rate limiting distribuído:** backend compartilhado (Redis/PostgreSQL) para múltiplas réplicas de API.
