# Seeds do Banco de Dados

Esta pasta armazenará scripts SQL e utilitários Python idempotentes (`INSERT ... ON CONFLICT DO NOTHING`) para popular dados de desenvolvimento e espécies botânicas de referência a partir da **Fase 2**, após a criação das tabelas de domínio via migrations Alembic.

Regras:
- Nunca incluir senhas reais ou dados sensíveis de produção em seeds.
- Todos os seeds devem ser idempotentes e executáveis tanto no PostgreSQL local quanto no Neon PostgreSQL.
