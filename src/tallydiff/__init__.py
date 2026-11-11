"""TallyDiff: traceable reconciliation for structured financial exports."""

from tallydiff.amounts import AmountParseError, parse_amount
from tallydiff.configuration import ColumnMapping, ComparisonFieldMapping
from tallydiff.engine import NormalizationCollisionError, ReconciliationIntegrityError, reconcile
from tallydiff.export import export_exceptions_csv, export_reviewed_exceptions_csv
from tallydiff.html_report import export_report_html
from tallydiff.ingest import IngestionError, ingest_csv, inspect_csv_columns
from tallydiff.models import (
    EXACT_UNIQUE_ONE_TO_MANY_POLICY,
    CorrespondenceAnalysis,
    CorrespondenceReason,
    CorrespondenceStatus,
    FieldComparison,
    FieldComparisonStatus,
    FindingCategory,
    OneToManyPolicy,
    ReconciliationFinding,
    ReconciliationMode,
    ReconciliationResult,
    Source,
    SourceRecord,
    SubsetSolution,
)
from tallydiff.normalization import (
    KeyNormalizationError,
    NormalizationCollision,
    OriginalKeyEvidence,
)
from tallydiff.normalization_config import KeyNormalizationConfig, KeyNormalizationRules
from tallydiff.profiles import (
    MappingProfile,
    ProfileError,
    export_mapping_profile,
    load_mapping_profile,
)
from tallydiff.report_xlsx import WorkbookExportError, export_report_xlsx
from tallydiff.reporting import (
    REPORT_FORMAT_VERSION,
    CategoryTotals,
    ReportError,
    ReportSnapshot,
    ReportSource,
    build_report,
)
from tallydiff.review import (
    FindingReview,
    ReviewBinding,
    ReviewDisposition,
    ReviewSession,
    ReviewSessionError,
    bind_review_result,
    export_review_session,
    load_review_session,
)
from tallydiff.xlsx import ingest_xlsx, inspect_xlsx_columns, inspect_xlsx_sheets

__all__ = [
    "EXACT_UNIQUE_ONE_TO_MANY_POLICY",
    "REPORT_FORMAT_VERSION",
    "AmountParseError",
    "CategoryTotals",
    "ColumnMapping",
    "ComparisonFieldMapping",
    "CorrespondenceAnalysis",
    "CorrespondenceReason",
    "CorrespondenceStatus",
    "FieldComparison",
    "FieldComparisonStatus",
    "FindingCategory",
    "FindingReview",
    "IngestionError",
    "KeyNormalizationConfig",
    "KeyNormalizationError",
    "KeyNormalizationRules",
    "MappingProfile",
    "NormalizationCollision",
    "NormalizationCollisionError",
    "OriginalKeyEvidence",
    "OneToManyPolicy",
    "ProfileError",
    "ReconciliationFinding",
    "ReconciliationIntegrityError",
    "ReconciliationMode",
    "ReconciliationResult",
    "ReportError",
    "ReportSnapshot",
    "ReportSource",
    "ReviewBinding",
    "ReviewDisposition",
    "ReviewSession",
    "ReviewSessionError",
    "Source",
    "SourceRecord",
    "SubsetSolution",
    "WorkbookExportError",
    "bind_review_result",
    "build_report",
    "export_exceptions_csv",
    "export_mapping_profile",
    "export_report_html",
    "export_report_xlsx",
    "export_review_session",
    "export_reviewed_exceptions_csv",
    "ingest_csv",
    "ingest_xlsx",
    "inspect_csv_columns",
    "inspect_xlsx_columns",
    "inspect_xlsx_sheets",
    "load_mapping_profile",
    "load_review_session",
    "parse_amount",
    "reconcile",
]
