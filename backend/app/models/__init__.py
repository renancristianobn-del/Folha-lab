"""SQLAlchemy 2.0 declarative models for FolhaLab."""

from app.core.database import Base
from app.models.analysis import (
    AIProviderLog,
    EnvironmentalAssessment,
    HealthDiagnostic,
    PlantAnalysis,
    PlantIdentification,
    PlantImage,
)
from app.models.botanical import BotanicalSpecies
from app.models.user import User, UserSession

__all__ = [
    "AIProviderLog",
    "Base",
    "BotanicalSpecies",
    "EnvironmentalAssessment",
    "HealthDiagnostic",
    "PlantAnalysis",
    "PlantIdentification",
    "PlantImage",
    "User",
    "UserSession",
]
