"""All SQLAlchemy domain models, registered on the shared Base metadata.

Alembic's env imports this package so `Base.metadata` covers every table.
"""

from app.models.common import TimestampMixin, UUIDMixin, gen_uuid, utcnow
from app.models.documents import (
    Document,
    DocumentPage,
    Evidence,
    ExtractedField,
    ExtractedTable,
    ProcessingRun,
)
from app.models.establishments import Case, CaseNote, Establishment
from app.models.findings import (
    FINDING_STATUSES,
    SEVERITIES,
    AuditLog,
    Finding,
    FindingEvidence,
    InspectorFeedback,
    RiskFactor,
    RiskScore,
)
from app.models.knowledge_base import (
    ComplianceRequirement,
    ComplianceRule,
    KnowledgeBaseVersion,
    LabourCodeSource,
)
from app.models.ml import ExperimentLog, ModelCard
from app.models.normalization import NormalizedFact
from app.models.users import RoleModel, UserModel

__all__ = [
    "AuditLog",
    "Case",
    "CaseNote",
    "ComplianceRequirement",
    "ComplianceRule",
    "Document",
    "DocumentPage",
    "Establishment",
    "Evidence",
    "ExperimentLog",
    "ExtractedField",
    "ExtractedTable",
    "FINDING_STATUSES",
    "Finding",
    "FindingEvidence",
    "InspectorFeedback",
    "KnowledgeBaseVersion",
    "LabourCodeSource",
    "ModelCard",
    "NormalizedFact",
    "ProcessingRun",
    "RiskFactor",
    "RiskScore",
    "RoleModel",
    "SEVERITIES",
    "TimestampMixin",
    "UserModel",
    "UUIDMixin",
    "gen_uuid",
    "utcnow",
]
