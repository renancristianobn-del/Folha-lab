"""SQLAlchemy declarative base and shared column mixins.

Domain tables (users, plant_analyses, plant_identifications, health_diagnostics,
environmental_assessments, plant_images, botanical_species, ai_provider_logs)
will be modeled and migrated starting in Phase 2.
"""

from app.core.database import Base

__all__ = ["Base"]
