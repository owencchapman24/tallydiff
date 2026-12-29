"""Immutable, same-run reporting context over completed reconciliation evidence.

Use ``build_report`` with the bytes and configuration from the successful run.
It validates stored evidence and its review binding, but never ingests sources or
repeats matching. The caller remains responsible for supplying that same run's
inputs: a digest is a consistency identifier, not proof of provenance or authority.
Only source digests are retained, not uploaded bytes or copies of source records.
"""

import hashlib
from dataclasses import dataclass, field
from decimal import Decimal
from importlib.metadata import version
from typing import Literal

from tallydiff._decimal import sum_decimals
from tallydiff.configuration import ColumnMapping
from tallydiff.models import FindingCategory, ReconciliationResult, Source
from tallydiff.review import ReviewBinding, ReviewSession, ReviewSessionError, bind_review_result

REPORT_FORMAT_VERSION = 1


class ReportError(ValueError):
    """Invalid completed-run metadata, evidence, or attached review information."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReportError(message)


def _text(value: object, label: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string")
    _require(bool(value.strip()), f"{label} must not be blank")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ReportError(f"{label} must be UTF-8 encodable") from None


@dataclass(frozen=True, slots=True)
class ReportSource:
    """Source role, presentation label, and exact input digest; no source bytes.

    CSV ordinals count logical records; XLSX ordinals are worksheet row numbers.
    ``record_count`` counts original data records, not key groups or physical CSV
    lines. Labels are presentation only and do not participate in review identity.
    """

    source: Source
    label: str
    input_format: Literal["csv", "xlsx"]
    worksheet: str | None
    sha256: str
    record_count: int

    def __post_init__(self) -> None:
        if not isinstance(self.source, Source):
            raise TypeError("source must be a Source enum member")
        _text(self.label, "source label")
        _require(
            type(self.input_format) is str and self.input_format in ("csv", "xlsx"),
            "source format must be csv or xlsx",
        )
        if self.input_format == "csv":
            _require(self.worksheet is None, "CSV worksheet must be None")
        else:
            _text(self.worksheet, "XLSX worksheet")
        _require(
            type(self.sha256) is str
            and len(self.sha256) == 64
            and all(character in "0123456789abcdef" for character in self.sha256),
            "source sha256 must be 64 lowercase hexadecimal characters",
        )
        if type(self.record_count) is not int:
            raise TypeError("source record_count must be an integer")
        _require(self.record_count >= 0, "source record_count must be nonnegative")


@dataclass(frozen=True, slots=True)
class CategoryTotals:
    """Complete financial category totals; never analyst disposition totals."""

    category: FindingCategory
    count: int
    total_a: Decimal
    total_b: Decimal
    net_difference: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.category, FindingCategory):
            raise TypeError("category must be a FindingCategory enum member")
        if type(self.count) is not int:
            raise TypeError("category count must be an integer")
        _require(self.count >= 0, "category count must be nonnegative")
        for name in ("total_a", "total_b", "net_difference"):
            value = getattr(self, name)
            if not isinstance(value, Decimal):
                raise TypeError(f"category {name} must be a Decimal")
            _require(value.is_finite(), f"category {name} must be finite")
        _require(
            self.net_difference == sum_decimals((self.total_a, self.total_b.copy_negate())),
            "category net difference must equal total_a minus total_b",
        )


@dataclass(frozen=True, slots=True)
class ReportSnapshot:
    """Complete stored truth and separate optional analyst annotations.

    ``build_report`` is the same-run admission boundary. Direct construction
    validates structure/conservation but cannot authenticate supplied manifests
    against an opaque fingerprint without the caller's original bytes. The
    retained binding/result and source records are the original immutable objects;
    the mapping is captured as immutable tuples/strings rather than editable UI
    state or a joined display label. No filtered population is accepted.
    """

    binding: ReviewBinding
    source_a: ReportSource
    source_b: ReportSource
    key_pairs: tuple[tuple[str, str], ...]
    amount_a: str
    amount_b: str
    review_session: ReviewSession | None = None
    categories: tuple[CategoryTotals, ...] = field(init=False)
    application_version: str = field(default_factory=lambda: version("tallydiff"), init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.binding, ReviewBinding):
            raise TypeError("binding must be a ReviewBinding")
        try:
            ReviewBinding.__post_init__(self.binding)
        except ReviewSessionError as exc:
            raise ReportError(str(exc)) from exc
        for source, manifest, side in (
            (Source.A, self.source_a, "a"),
            (Source.B, self.source_b, "b"),
        ):
            if not isinstance(manifest, ReportSource):
                raise TypeError(f"source_{side} must be a ReportSource")
            ReportSource.__post_init__(manifest)
            _require(manifest.source is source, f"source_{side} has the wrong source role")
            count = sum(len(getattr(finding, f"rows_{side}")) for finding in self.result.findings)
            _require(manifest.record_count == count, f"source_{side} record count is inconsistent")
        _require(
            isinstance(self.key_pairs, tuple) and bool(self.key_pairs),
            "key_pairs must be a nonempty tuple",
        )
        for pair in self.key_pairs:
            _require(isinstance(pair, tuple) and len(pair) == 2, "key pairs must be two-tuples")
            for column in pair:
                _text(column, "key mapping column")
        for side in (0, 1):
            names = tuple(pair[side] for pair in self.key_pairs)
            _require(len(set(names)) == len(names), "key columns must be unique on each side")
        for side, column in (("a", self.amount_a), ("b", self.amount_b)):
            _text(column, f"amount_{side}")
            _require(
                all(
                    getattr(mapping, f"file_{side}") != column
                    for mapping in self.result.comparison_fields
                ),
                "secondary mappings must not use the amount column",
            )
        _require(
            all(len(finding.key) == len(self.key_pairs) for finding in self.result.findings),
            "key mapping arity does not match result",
        )
        normalization = self.result.key_normalization
        _require(
            normalization is None or len(normalization.component_rules) == len(self.key_pairs),
            "normalization arity does not match key mapping",
        )
        if self.review_session is not None:
            self._validate_review()
        categories = []
        for category in FindingCategory:
            findings = tuple(item for item in self.result.findings if item.category is category)
            categories.append(
                CategoryTotals(
                    category,
                    len(findings),
                    sum_decimals(item.amount_a for item in findings),
                    sum_decimals(item.amount_b for item in findings),
                    sum_decimals(item.delta for item in findings),
                )
            )
        _require(
            sum_decimals(item.net_difference for item in categories) == self.control_difference,
            "category differences do not conserve the control difference",
        )
        object.__setattr__(self, "categories", tuple(categories))

    def _validate_review(self) -> None:
        session = self.review_session
        if not isinstance(session, ReviewSession):
            raise TypeError("review_session must be a ReviewSession or None")
        _require(isinstance(session.binding, ReviewBinding), "review session binding is invalid")
        _require(session.binding.result is self.result, "review session belongs to another result")
        try:
            ReviewBinding.__post_init__(session.binding)
            ReviewSession.__post_init__(session)
        except ReviewSessionError as exc:
            raise ReportError(str(exc)) from exc
        _require(
            session.binding.result_fingerprint == self.binding.result_fingerprint,
            "review session fingerprint does not match the same-run binding",
        )
        _require(
            session.binding.exception_keys == self.binding.exception_keys,
            "review session exception keys do not match the binding",
        )

    @property
    def result(self) -> ReconciliationResult:
        return self.binding.result

    @property
    def total_a(self) -> Decimal:
        return self.result.total_a

    @property
    def total_b(self) -> Decimal:
        return self.result.total_b

    @property
    def control_difference(self) -> Decimal:
        return self.result.control_difference

    @property
    def finding_count(self) -> int:
        return len(self.result.findings)

    @property
    def review_required_count(self) -> int:
        return len(self.binding.exception_keys)

    @property
    def accepted_variance_count(self) -> int:
        return len(self.result.tolerated_findings)

    @property
    def accepted_variance(self) -> Decimal:
        return self.result.tolerated_delta_total


def build_report(
    result: ReconciliationResult,
    *,
    data_a: bytes,
    data_b: bytes,
    mapping: ColumnMapping,
    label_a: str,
    label_b: str,
    format_a: Literal["csv", "xlsx"],
    format_b: Literal["csv", "xlsx"],
    worksheet_a: str | None = None,
    worksheet_b: str | None = None,
    review_session: ReviewSession | None = None,
) -> ReportSnapshot:
    """Capture a completed run without repeating its reconciliation.

    Supply exact bytes, directional mappings, formats and sheets from that run,
    not current editable controls. This function cannot prove their origin without
    re-ingestion; that same-run responsibility belongs to the caller. It validates
    stored-result conservation and existing binding rules, then keeps hashes only.
    Labels may change without changing review identity. An attached session must
    refer to this exact result object and an equivalent same-run review binding.
    Invalid run metadata raises ReportError; ordinary argument type checks may
    raise TypeError. Full stored-evidence validation is on demand, not a cached or
    constant-time operation. No file writes, Streamlit, discovery, normalization
    or matching runs.
    """

    _text(label_a, "File A label")
    _text(label_b, "File B label")
    try:
        binding = bind_review_result(
            result,
            data_a=data_a,
            data_b=data_b,
            mapping=mapping,
            format_a=format_a,
            format_b=format_b,
            worksheet_a=worksheet_a,
            worksheet_b=worksheet_b,
        )
    except ReviewSessionError as exc:
        raise ReportError(str(exc)) from exc
    source_a = ReportSource(
        Source.A,
        label_a,
        format_a,
        worksheet_a,
        hashlib.sha256(data_a).hexdigest(),
        sum(len(item.rows_a) for item in result.findings),
    )
    source_b = ReportSource(
        Source.B,
        label_b,
        format_b,
        worksheet_b,
        hashlib.sha256(data_b).hexdigest(),
        sum(len(item.rows_b) for item in result.findings),
    )
    return ReportSnapshot(
        binding,
        source_a,
        source_b,
        tuple((left, right) for left, right in mapping.key_pairs),
        mapping.amount_a,
        mapping.amount_b,
        review_session,
    )
