"""Botanical species taxonomic catalog model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.analysis import PlantAnalysis, PlantIdentification


class BotanicalSpecies(Base):
    """Normalized taxonomic catalog referencing GBIF and Pl@ntNet."""

    __tablename__ = "botanical_species"
    __table_args__ = (
        UniqueConstraint("scientific_name", name="uq_botanical_species_scientific_name"),
        UniqueConstraint("gbif_taxon_key", name="uq_botanical_species_gbif_taxon_key"),
        CheckConstraint(
            "char_length(trim(scientific_name)) >= 2",
            name="scientific_name_min_length",
        ),
        CheckConstraint(
            "taxonomic_rank IN ('kingdom', 'phylum', 'class', 'order', 'family', "
            "'genus', 'species', 'subspecies', 'variety', 'cultivar', 'unknown')",
            name="taxonomic_rank_valid",
        ),
        CheckConstraint(
            "gbif_taxon_key IS NULL OR gbif_taxon_key > 0",
            name="gbif_taxon_key_positive",
        ),
        Index("ix_botanical_species_family_genus", "family", "genus"),
        Index(
            "ix_botanical_species_scientific_name_trgm",
            "scientific_name",
            postgresql_using="gin",
            postgresql_ops={"scientific_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_botanical_species_common_name_trgm",
            "common_name",
            postgresql_using="gin",
            postgresql_ops={"common_name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    scientific_name: Mapped[str] = mapped_column(String(200), nullable=False)
    common_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    family: Mapped[str | None] = mapped_column(String(120), nullable=True)
    genus: Mapped[str | None] = mapped_column(String(120), nullable=True)
    taxonomic_rank: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        server_default=text("'species'"),
    )
    gbif_taxon_key: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    plantnet_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    analyses: Mapped[list["PlantAnalysis"]] = relationship(back_populates="botanical_species")
    identifications: Mapped[list["PlantIdentification"]] = relationship(
        back_populates="botanical_species"
    )
