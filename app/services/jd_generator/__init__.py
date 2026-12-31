"""
TalentForge AI — Job Description Generator Service Package (Subphase 5.3)
"""

from app.services.jd_generator.service import (
    JDGeneratorService,
    get_jd_generator_service,
)

__all__ = ["JDGeneratorService", "get_jd_generator_service"]
