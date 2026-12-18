"""Create core relational schema for FolhaLab (8 domain entities).

Revision ID: 0002_core_schema
Revises: 0001_infra
Create Date: 2026-12-17 15:35:00+00:00

SQL Design Notes:
- Written in explicit, standard PostgreSQL DDL (compatible with Neon & local PostgreSQL).
- Every entity uses UUID primary keys generated natively via `gen_random_uuid()`.
- Foreign keys use explicit ON DELETE semantics:
  - CASCADE for owned children (analyses -> images, identifications, diagnostics, assessments).
  - SET NULL for catalog/operational references (`botanical_species_id`, `ai_provider_logs`)
    so telemetry and historical records remain intact.
- JSONB columns are restricted to variable-length structured lists/objects and guarded with
  `jsonb_typeof(...)` CHECK constraints.
- Triggers reuse `public.set_updated_at()` created in `0001_infra`.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_core_schema"
down_revision: str | Sequence[str] | None = "0001_infra"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. users
    op.execute(
        """
        CREATE TABLE users (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            name VARCHAR(120) NOT NULL,
            email VARCHAR(255) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_users PRIMARY KEY (id),
            CONSTRAINT uq_users_email UNIQUE (email),
            CONSTRAINT ck_users_name_min_length CHECK (char_length(trim(name)) >= 2),
            CONSTRAINT ck_users_email_normalized CHECK (email = lower(trim(email)))
        )
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_users_set_updated_at
        BEFORE UPDATE ON users
        FOR EACH ROW
        EXECUTE FUNCTION public.set_updated_at()
        """
    )

    # 2. botanical_species
    op.execute(
        """
        CREATE TABLE botanical_species (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            scientific_name VARCHAR(200) NOT NULL,
            common_name VARCHAR(200) NULL,
            family VARCHAR(120) NULL,
            genus VARCHAR(120) NULL,
            taxonomic_rank VARCHAR(40) NOT NULL DEFAULT 'species',
            gbif_taxon_key BIGINT NULL,
            plantnet_reference VARCHAR(120) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_botanical_species PRIMARY KEY (id),
            CONSTRAINT uq_botanical_species_scientific_name UNIQUE (scientific_name),
            CONSTRAINT uq_botanical_species_gbif_taxon_key UNIQUE (gbif_taxon_key),
            CONSTRAINT ck_botanical_species_scientific_name_min_length
                CHECK (char_length(trim(scientific_name)) >= 2),
            CONSTRAINT ck_botanical_species_taxonomic_rank_valid CHECK (
                taxonomic_rank IN (
                    'kingdom', 'phylum', 'class', 'order', 'family',
                    'genus', 'species', 'subspecies', 'variety', 'cultivar', 'unknown'
                )
            ),
            CONSTRAINT ck_botanical_species_gbif_taxon_key_positive
                CHECK (gbif_taxon_key IS NULL OR gbif_taxon_key > 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_botanical_species_family_genus
            ON botanical_species (family, genus)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_botanical_species_scientific_name_trgm
            ON botanical_species USING GIN (scientific_name gin_trgm_ops)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_botanical_species_common_name_trgm
            ON botanical_species USING GIN (common_name gin_trgm_ops)
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_botanical_species_set_updated_at
        BEFORE UPDATE ON botanical_species
        FOR EACH ROW
        EXECUTE FUNCTION public.set_updated_at()
        """
    )

    # 3. plant_analyses
    op.execute(
        """
        CREATE TABLE plant_analyses (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'pending',
            botanical_species_id UUID NULL,
            confidence_score NUMERIC(5, 4) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_plant_analyses PRIMARY KEY (id),
            CONSTRAINT fk_plant_analyses_user_id_users
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            CONSTRAINT fk_plant_analyses_botanical_species_id_botanical_species
                FOREIGN KEY (botanical_species_id)
                REFERENCES botanical_species (id) ON DELETE SET NULL,
            CONSTRAINT ck_plant_analyses_status_valid
                CHECK (status IN ('pending', 'processing', 'completed', 'failed', 'inconclusive')),
            CONSTRAINT ck_plant_analyses_confidence_score_range CHECK (
                confidence_score IS NULL
                OR (confidence_score >= 0 AND confidence_score <= 1)
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_plant_analyses_user_created_at
            ON plant_analyses (user_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_plant_analyses_status_created_at
            ON plant_analyses (status, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_plant_analyses_species_id
            ON plant_analyses (botanical_species_id)
            WHERE botanical_species_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_plant_analyses_set_updated_at
        BEFORE UPDATE ON plant_analyses
        FOR EACH ROW
        EXECUTE FUNCTION public.set_updated_at()
        """
    )

    # 4. plant_images (metadata only; binary images live in external file storage)
    op.execute(
        """
        CREATE TABLE plant_images (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            analysis_id UUID NOT NULL,
            image_type VARCHAR(32) NOT NULL,
            storage_path VARCHAR(512) NOT NULL,
            mime_type VARCHAR(64) NOT NULL,
            file_size INTEGER NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_plant_images PRIMARY KEY (id),
            CONSTRAINT fk_plant_images_analysis_id_plant_analyses
                FOREIGN KEY (analysis_id) REFERENCES plant_analyses (id) ON DELETE CASCADE,
            CONSTRAINT ck_plant_images_image_type_valid CHECK (
                image_type IN (
                    'leaf', 'whole_plant', 'flower', 'fruit',
                    'stem', 'soil', 'environment', 'other'
                )
            ),
            CONSTRAINT ck_plant_images_mime_type_allowed
                CHECK (mime_type IN ('image/jpeg', 'image/png', 'image/webp')),
            CONSTRAINT ck_plant_images_file_size_bounds
                CHECK (file_size > 0 AND file_size <= 20971520)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_plant_images_analysis_id
            ON plant_images (analysis_id)
        """
    )

    # 5. plant_identifications
    op.execute(
        """
        CREATE TABLE plant_identifications (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            analysis_id UUID NOT NULL,
            botanical_species_id UUID NULL,
            provider VARCHAR(32) NOT NULL,
            confidence_score NUMERIC(5, 4) NOT NULL,
            alternatives JSONB NOT NULL DEFAULT '[]'::jsonb,
            raw_response JSONB NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_plant_identifications PRIMARY KEY (id),
            CONSTRAINT fk_plant_identifications_analysis_id_plant_analyses
                FOREIGN KEY (analysis_id) REFERENCES plant_analyses (id) ON DELETE CASCADE,
            CONSTRAINT fk_plant_identifications_botanical_species_id_botanical_species
                FOREIGN KEY (botanical_species_id)
                REFERENCES botanical_species (id) ON DELETE SET NULL,
            CONSTRAINT ck_plant_identifications_provider_valid
                CHECK (provider IN ('plantnet', 'gbif', 'consolidated')),
            CONSTRAINT ck_plant_identifications_confidence_score_range
                CHECK (confidence_score >= 0 AND confidence_score <= 1),
            CONSTRAINT ck_plant_identifications_alternatives_is_array
                CHECK (jsonb_typeof(alternatives) = 'array')
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_plant_identifications_analysis_confidence
            ON plant_identifications (analysis_id, confidence_score DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_plant_identifications_species_id
            ON plant_identifications (botanical_species_id)
            WHERE botanical_species_id IS NOT NULL
        """
    )

    # 6. health_diagnostics (1:0..1 with plant_analyses)
    op.execute(
        """
        CREATE TABLE health_diagnostics (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            analysis_id UUID NOT NULL,
            general_health VARCHAR(32) NOT NULL,
            visible_symptoms JSONB NOT NULL DEFAULT '[]'::jsonb,
            possible_diseases JSONB NOT NULL DEFAULT '[]'::jsonb,
            water_stress_indicators JSONB NOT NULL DEFAULT '{}'::jsonb,
            recommendations JSONB NOT NULL DEFAULT '[]'::jsonb,
            confidence_level VARCHAR(16) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_health_diagnostics PRIMARY KEY (id),
            CONSTRAINT uq_health_diagnostics_analysis_id UNIQUE (analysis_id),
            CONSTRAINT fk_health_diagnostics_analysis_id_plant_analyses
                FOREIGN KEY (analysis_id) REFERENCES plant_analyses (id) ON DELETE CASCADE,
            CONSTRAINT ck_health_diagnostics_general_health_valid CHECK (
                general_health IN (
                    'healthy', 'mild_stress', 'moderate_stress',
                    'severe_stress', 'inconclusive'
                )
            ),
            CONSTRAINT ck_health_diagnostics_confidence_level_valid
                CHECK (confidence_level IN ('low', 'medium', 'high')),
            CONSTRAINT ck_health_diagnostics_visible_symptoms_is_array
                CHECK (jsonb_typeof(visible_symptoms) = 'array'),
            CONSTRAINT ck_health_diagnostics_possible_diseases_is_array
                CHECK (jsonb_typeof(possible_diseases) = 'array'),
            CONSTRAINT ck_health_diagnostics_water_stress_is_object
                CHECK (jsonb_typeof(water_stress_indicators) = 'object'),
            CONSTRAINT ck_health_diagnostics_recommendations_is_array
                CHECK (jsonb_typeof(recommendations) = 'array')
        )
        """
    )

    # 7. environmental_assessments (1:0..1 with plant_analyses)
    op.execute(
        """
        CREATE TABLE environmental_assessments (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            analysis_id UUID NOT NULL,
            apparent_soil_characteristics JSONB NOT NULL DEFAULT '{}'::jsonb,
            lighting_assessment VARCHAR(64) NOT NULL,
            drainage_assessment VARCHAR(64) NOT NULL,
            cultivation_recommendations JSONB NOT NULL DEFAULT '[]'::jsonb,
            limitations TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_environmental_assessments PRIMARY KEY (id),
            CONSTRAINT uq_environmental_assessments_analysis_id UNIQUE (analysis_id),
            CONSTRAINT fk_environmental_assessments_analysis_id_plant_analyses
                FOREIGN KEY (analysis_id) REFERENCES plant_analyses (id) ON DELETE CASCADE,
            CONSTRAINT ck_environmental_assessments_apparent_soil_is_object
                CHECK (jsonb_typeof(apparent_soil_characteristics) = 'object'),
            CONSTRAINT ck_environmental_assessments_cultivation_recommendations_is_array
                CHECK (jsonb_typeof(cultivation_recommendations) = 'array')
        )
        """
    )

    # 8. ai_provider_logs (operational metrics only; never stores tokens/API keys)
    op.execute(
        """
        CREATE TABLE ai_provider_logs (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            analysis_id UUID NULL,
            provider VARCHAR(32) NOT NULL,
            model VARCHAR(100) NULL,
            operation VARCHAR(64) NOT NULL,
            status VARCHAR(24) NOT NULL,
            latency_ms INTEGER NOT NULL,
            error_category VARCHAR(64) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_ai_provider_logs PRIMARY KEY (id),
            CONSTRAINT fk_ai_provider_logs_analysis_id_plant_analyses
                FOREIGN KEY (analysis_id) REFERENCES plant_analyses (id) ON DELETE SET NULL,
            CONSTRAINT ck_ai_provider_logs_provider_valid
                CHECK (provider IN ('gemini', 'grok', 'plantnet', 'gbif')),
            CONSTRAINT ck_ai_provider_logs_status_valid CHECK (
                status IN ('success', 'fallback_success', 'error', 'timeout', 'rate_limited')
            ),
            CONSTRAINT ck_ai_provider_logs_latency_non_negative CHECK (latency_ms >= 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_ai_provider_logs_analysis_id
            ON ai_provider_logs (analysis_id)
            WHERE analysis_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE INDEX ix_ai_provider_logs_provider_created_at
            ON ai_provider_logs (provider, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_ai_provider_logs_errors
            ON ai_provider_logs (created_at DESC)
            WHERE status <> 'success'
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ai_provider_logs")
    op.execute("DROP TABLE IF EXISTS environmental_assessments")
    op.execute("DROP TABLE IF EXISTS health_diagnostics")
    op.execute("DROP TABLE IF EXISTS plant_identifications")
    op.execute("DROP TABLE IF EXISTS plant_images")
    op.execute("DROP TABLE IF EXISTS plant_analyses")
    op.execute("DROP TABLE IF EXISTS botanical_species")
    op.execute("DROP TABLE IF EXISTS users")
