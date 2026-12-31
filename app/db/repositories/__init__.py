"""
TalentForge AI — Database Repositories Package
===============================================
Aggregates all repository classes in one package namespace.
"""

from app.db.repositories.ai_cache import AICacheRepository
from app.db.repositories.ai_history import AIHistoryRepository
from app.db.repositories.attrition import (
    AttritionRepository,
    RetentionStrategyRepository,
)
from app.db.repositories.audit import AuditRepository
from app.db.repositories.base import BaseRepository, TenantRepository
from app.db.repositories.candidate import CandidateRepository
from app.db.repositories.employee import EmployeeRepository
from app.db.repositories.export_job import ExportJobRepository
from app.db.repositories.interview_kit import InterviewKitRepository
from app.db.repositories.job_description import JobDescriptionRepository
from app.db.repositories.learning import (
    LearningPlanRepository,
    TrainingRecordRepository,
)
from app.db.repositories.onboarding import (
    OnboardingPlanRepository,
    OnboardingTaskRepository,
)
from app.db.repositories.performance import PerformanceReviewRepository
from app.db.repositories.policy import (
    PolicyChunkRepository,
    PolicyDocumentRepository,
)
from app.db.repositories.resume import ResumeRepository
from app.db.repositories.user import UserRepository

__all__ = [
    "BaseRepository",
    "TenantRepository",
    "UserRepository",
    "EmployeeRepository",
    "CandidateRepository",
    "ResumeRepository",
    "JobDescriptionRepository",
    "OnboardingPlanRepository",
    "OnboardingTaskRepository",
    "PerformanceReviewRepository",
    "AttritionRepository",
    "RetentionStrategyRepository",
    "LearningPlanRepository",
    "TrainingRecordRepository",
    "AuditRepository",
    "AICacheRepository",
    "AIHistoryRepository",
    "ExportJobRepository",
    "InterviewKitRepository",
    "PolicyDocumentRepository",
    "PolicyChunkRepository",
]
