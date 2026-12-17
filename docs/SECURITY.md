# Política e Arquitetura de Segurança — FolhaLab

O FolhaLab é um **repositório público open source**. Segurança é requisito estrutural desde a Fase 1.

---

## 1. Gestão de Segredos e Credenciais

- **Nunca** versionar `.env`, senhas PostgreSQL, chaves de API (`GEMINI_API_KEY`, `GROK_API_KEY`, `PLANTNET_API_KEY`) ou segredos de assinatura (`AUTH_SECRET_KEY`).
- `.gitignore` ignora `.env` e `.env.*`, preservando apenas `.env.example` (que contém exclusivamente valores fictícios de referência).
- `backend/alembic.ini` **não** contém credenciais reais; `database/migrations/env.py` lê a URL dinamicamente via `app.core.config.get_settings()`.
- `backend/app/core/config.py` fornece `mask_database_url()` para mascarar senhas em logs de inicialização e diagnósticos.
- `GET /api/v1/health/db` nunca retorna strings de conexão ou stack traces brutos em caso de falha do banco.
- Variáveis com prefixo `NEXT_PUBLIC_` no frontend são estritamente públicas — **nunca** colocar chaves privadas ou credenciais com esse prefixo.

---

## 2. Segurança de Banco de Dados (PostgreSQL)

- **Prevenção de SQL Injection:** 100% das consultas SQL explícitas utilizam parâmetros vinculados (`sqlalchemy.text("... :param ...")`). Interpolação de strings em SQL é estritamente proibida.
- **Conexão criptografada (Neon / Produção):** quando `DATABASE_TARGET=neon` (ou host `*.neon.tech`), `normalize_postgresql_url()` garante `sslmode=require`.
- **Separação de ambientes:** credenciais de desenvolvimento local (`folhalab_dev`) devem ser completamente distintas das credenciais remotas (Neon) e de produção.
- **Princípio do menor privilégio:** em produção, separar o usuário de migrations (DDL) do usuário da aplicação (DML), quando suportado pelo provedor.

---

## 3. Controles Planejados para as Próximas Fases

| Controle | Fase | Diretriz Técnica |
| --- | --- | --- |
| Autenticação própria | Fase 2 | Hash de senhas com **Argon2id**, tokens assinados, sessões revogáveis, proteção contra brute-force e bloqueio de enumeração de contas. |
| Autorização (IDOR) | Fase 2+ | Toda consulta de leitura/escrita em recursos de usuário exige verificação explícita de posse (`WHERE id = :id AND user_id = :current_user_id`). |
| Validação de uploads | Fase 3 | Verificação de magic bytes e decodificação real via Pillow (não confiar apenas na extensão/MIME), limite máximo de tamanho (`MAX_UPLOAD_SIZE_MB`), remoção de metadados EXIF (ex.: GPS) e gravação fora da raiz servida como código. |
| Rate limiting | Fase 2/4 | Limitação de requisições por IP e por usuário em login, upload e endpoints que consomem APIs externas (Pl@ntNet, Gemini, Grok). |
| Logs seguros | Todas | Nunca registrar cabeçalhos `Authorization`, cookies de sessão, senhas ou chaves de API em logs ou em `ai_provider_logs`. |

---

## 4. Reportando Vulnerabilidades

Se você identificar uma vulnerabilidade de segurança neste repositório, **não** abra uma issue pública expondo detalhes de exploração. Reporte de forma responsável ao mantenedor do repositório para correção coordenada.
