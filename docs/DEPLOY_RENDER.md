# Guia de Deploy em Produção — Render & Vercel (FolhaLab)

Este documento descreve a arquitetura recomendada de publicação do **FolhaLab** usando **Render** (Backend FastAPI), **Vercel** (Frontend Next.js) e **Neon PostgreSQL** (Banco de Dados), além das verificações obrigatórias de segurança e compatibilidade.

---

## 1. Diagnóstico do Estado Atual na Render

- O link `https://dashboard.render.com/web/srv-.../deploys/dep-...` corresponde ao **painel administrativo autenticado** da Render, não à URL pública da aplicação.
- O repositório ainda **não** continha `render.yaml` nem `Dockerfile`, e o branch `origin/main` ainda continha apenas o commit da Fase 1 (`8203670`), portanto o serviço na Render só receberá a Fase 2/3/4/5 após o push autorizado pelo responsável.
- Foi corrigido em `frontend/package.json` o script `"start": "next start"` (removendo `--port 3000` fixo) para respeitar automaticamente a variável dinâmica `$PORT` caso o frontend também seja executado em ambiente com porta dinâmica.

---

## 2. Configuração do Web Service Backend na Render

| Parâmetro Render | Valor Recomendado |
| --- | --- |
| **Runtime** | Python 3.11 |
| **Root Directory** | `backend` |
| **Build Command** | `pip install --upgrade pip && pip install .` |
| **Start Command** | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| **Health Check Path** | `/api/v1/health` |

### Variáveis de Ambiente Obrigatórias (Backend na Render)

Configure diretamente no painel **Environment** da Render (nunca no repositório):

```dotenv
APP_ENV=production
APP_DEBUG=false
LOG_LEVEL=INFO
DATABASE_TARGET=neon
DATABASE_URL_NEON=postgresql+psycopg://USER:PASSWORD@ENDPOINT.neon.tech/neondb?sslmode=require
AUTH_SECRET_KEY=<chave_aleatoria_forte_com_pelo_menos_48_caracteres>
CORS_ORIGINS=https://SEU-FRONTEND.vercel.app
AUTH_COOKIE_SAMESITE=none
AUTH_COOKIE_SECURE=true
TRUST_PROXY_HEADERS=true
PLANTNET_API_KEY=<sua_chave_plantnet>
STORAGE_BACKEND=local
STORAGE_LOCAL_PATH=./storage/uploads
MAX_UPLOAD_SIZE_MB=10
```

> **Atenção crítica de produção:**
> 1. **Cookies cross-origin (Vercel ↔ Render):** como frontend e backend ficam em domínios diferentes, `AUTH_COOKIE_SAMESITE=none`, `AUTH_COOKIE_SECURE=true` e `CORS_ORIGINS` com a URL HTTPS exata do frontend (sem `*`) são obrigatórios.
> 2. **Proxy reverso:** habilite `TRUST_PROXY_HEADERS=true` na Render para que `X-Forwarded-For` funcione corretamente no rate limiter.
> 3. **Storage efêmero na Render:** o disco local do container na Render é efêmero entre deploys/reinícios. Para produção definitiva com persistência permanente de fotografias, conecte um provedor compatível com S3/Cloudflare R2 implementando o protocolo `StorageBackend` em `backend/app/services/image_processing/storage.py`.
> 4. **Migrations:** execute `alembic upgrade head` (ou configure como Pre-Deploy Command na Render com `cd backend && alembic upgrade head`) antes de servir novas revisões de schema.

---

## 3. Configuração do Frontend (Next.js)

| Parâmetro | Valor Recomendado |
| --- | --- |
| **Root Directory** | `frontend` |
| **Build Command** | `npm run build` |
| **Start Command** | `npm run start` (ou deploy gerenciado na Vercel) |
| **Variável obrigatória** | `NEXT_PUBLIC_API_URL=https://SEU-BACKEND.onrender.com` |
