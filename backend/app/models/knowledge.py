"""Indexed scientific botanical knowledge cache model (Phase 7 RAG)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class BotanicalKnowledgeCache(Base):
    """Species-indexed cache of verified scientific references (never unverified guesses)."""

    __tablename__ = "botanical_knowledge_cache"
    __table_args__ = (
        CheckConstraint(
            "topic IN ('taxonomy', 'morphology', 'diseases', 'pests', "
            "'nutritional_deficiencies', 'cultivation')",
            name="topic_valid",
        ),
        CheckConstraint(
            "source_tier IN ('institutional_curated', 'peer_reviewed_api', 'taxonomic_authority')",
            name="tier_valid",
        ),
        CheckConstraint(
            "jsonb_typeof(summary_payload) = 'object'",
            name="payload_is_object",
        ),
        Index(
            "ix_botanical_knowledge_species_topic",
            text("lower(scientific_name)"),
            "topic",
        ),
        Index(
            "ix_botanical_knowledge_gbif_key",
            "gbif_taxon_key",
            postgresql_where=text("gbif_taxon_key IS NOT NULL"),
        ),
        Index("ix_botanical_knowledge_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    scientific_name: Mapped[str] = mapped_column(String(200), nullable=False)
    gbif_taxon_key: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    family: Mapped[str | None] = mapped_column(String(120), nullable=True)
    topic: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    summary_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
