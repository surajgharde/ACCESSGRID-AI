"""Import every model so metadata and Alembic are complete."""

from app.models.enums import *  # noqa: F401,F403
from app.models.geospatial import (  # noqa: F401
    EssentialDestination,
    GraphEdge,
    GraphNode,
    InfrastructureAsset,
    IssueEdgeLink,
    RouteSnapshot,
)
from app.models.government import (  # noqa: F401
    City,
    Department,
    DepartmentIssueRule,
    Jurisdiction,
    Officer,
    Ward,
)
from app.models.identity import (  # noqa: F401
    LoginAttempt,
    MobilityProfile,
    Role,
    Session,
    User,
    UserRole,
)
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument  # noqa: F401
from app.models.operations import (  # noqa: F401
    AuditLog,
    BackgroundJob,
    Notification,
    OutboxEvent,
)
from app.models.repair import (  # noqa: F401
    RepairCandidate,
    RepairPlan,
    RepairPlanItem,
    SimulationResult,
)
from app.models.reporting import (  # noqa: F401
    AIAnalysisRun,
    ExternalSubmission,
    Issue,
    IssueAssignment,
    IssueComment,
    IssueConfirmation,
    IssueReportLink,
    IssueStatusHistory,
    Report,
    ReportMedia,
    VerificationEvent,
)
