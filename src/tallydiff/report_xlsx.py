"""Bounded, passive XLSX format v1 over an admitted reporting snapshot.

All financial values are fixed-point text. Arbitrary evidence is compact,
ASCII-escaped, key-sorted JSON; ordered raw fields are arrays of [name, value]
pairs. Literal OOXML escape prefixes are JSON-escaped too. Decode JSON to recover
original strings, controls and line endings. This renderer never recalculates
matches or changes existing HTML/CSV/JSON contracts.

The limits below bound serialization work, not engine capacity or process RSS.
The existing snapshot, plan, openpyxl cells and XML/ZIP buffers coexist in memory.
No worksheet scratch files or user-visible files are written by this API.
"""

import json
import re
from dataclasses import fields, replace
from decimal import Decimal
from io import BytesIO
from xml.etree.ElementTree import iterparse
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._writer import WorksheetWriter
from openpyxl.writer.excel import ExcelWriter

from tallydiff.models import FindingCategory, ReconciliationFinding, SourceRecord, SubsetSolution
from tallydiff.reporting import ReportError, ReportSnapshot

WORKBOOK_FORMAT_VERSION = 1
MAX_WORKSHEET_ROWS = 1_048_576
MAX_WORKSHEET_COLUMNS = 16_384
MAX_CELL_TEXT = 32_767
MAX_REPORT_ROWS = 50_000
MAX_REPORT_CELLS = 250_000
MAX_TOTAL_TEXT_BYTES = 16 * 1024 * 1024
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_XML_BYTES = 64 * 1024 * 1024
MAX_EXACT_INTEGER = 999_999_999_999_999
MAX_DECIMAL_EXPONENT = 32_767

FINDINGS_COLUMNS = (
    "Matching key JSON",
    "Category",
    "File A amount text",
    "File B amount text",
    "Delta text",
    "File A references JSON",
    "File B references JSON",
    "File A row count",
    "File B row count",
    "Review required",
    "Accepted tolerance",
    "Secondary status JSON",
    "Secondary evidence JSON",
    "Correspondence status",
    "Correspondence evidence JSON",
)
SOURCE_COLUMNS = (
    "Source",
    "Source row",
    "Matching key JSON",
    "Original key JSON",
    "Original amount text",
    "Raw fields JSON",
)
REVIEW_COLUMNS = ("Matching key JSON", "Disposition", "Note JSON")
_SHEETS = ("Summary", "Configuration", "Findings", "Source evidence", "Analyst review")
_XSTRING = re.compile(r"_(?=[xX][0-9A-Fa-f]{4}_)")
_FALLBACK = (
    " Retain existing CSV/HTML reports and original source inputs; "
    "the CSV is not a complete raw-field archive."
)


class WorkbookExportError(ReportError):
    """An invalid or excessive report cannot be exported without losing evidence."""


def _fail(message: str) -> None:
    raise WorkbookExportError(message + _FALLBACK)


def _integer(value: int, where: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_EXACT_INTEGER:
        _fail(f"{where}: count or ordinal exceeds the exact integer policy.")
    return value


def _string(value: str, where: str) -> None:
    if not isinstance(value, str):
        _fail(f"{where}: evidence must be text.")
    if len(value) > MAX_CELL_TEXT:
        _fail(f"{where}: text cannot fit a single encoded cell.")


def _decimal_length(value: Decimal, where: str, *, signed: bool = False) -> int:
    if not isinstance(value, Decimal) or not value.is_finite():
        _fail(f"{where}: financial value must be a finite Decimal.")
    sign, digits, exponent = value.as_tuple()
    if abs(exponent) > MAX_DECIMAL_EXPONENT or len(digits) > MAX_CELL_TEXT:
        _fail(f"{where}: Decimal expansion exceeds the workbook policy.")
    if exponent >= 0:
        length = 1 if value.is_zero() else len(digits) + exponent
    else:
        length = max(len(digits) + 1, 2 - exponent)
    length += bool(sign or (signed and value > 0))
    if length > MAX_CELL_TEXT:
        _fail(f"{where}: fixed-point Decimal text exceeds cell capacity.")
    return length


def _decimal_text(value: Decimal, where: str, *, signed: bool = False) -> str:
    _decimal_length(value, where, signed=signed)
    return format(value, "+f" if signed and value > 0 else "f")


def _json_length(value: object, where: str) -> int:
    """Bound encoded length before allocating a JSON string or escaping a cell."""

    if isinstance(value, str):
        _string(value, where)
        length = 2
        protected = {match.start() for match in _XSTRING.finditer(value)}
        for index, character in enumerate(value):
            code = ord(character)
            if index in protected:
                length += 6
            elif character in '\\"\b\f\n\r\t':
                length += 2
            elif 0x20 <= code <= 0x7E:
                length += 1
            else:
                length += 6 if code <= 0xFFFF else 12
            if length > MAX_CELL_TEXT:
                _fail(f"{where}: encoded JSON exceeds cell capacity.")
    elif value is None:
        length = 4
    elif type(value) is bool:
        length = 4 if value else 5
    elif type(value) is int:
        _integer(value, where)
        length = len(str(value))
    elif isinstance(value, tuple | list):
        length = 2
        for index, item in enumerate(value):
            length += _json_length(item, where) + bool(index)
            if length > MAX_CELL_TEXT:
                _fail(f"{where}: encoded JSON exceeds cell capacity.")
    elif isinstance(value, dict):
        length = 2
        for index, (key, item) in enumerate(value.items()):
            if not isinstance(key, str):
                _fail(f"{where}: JSON object keys must be text.")
            length += _json_length(key, where) + 1 + _json_length(item, where) + bool(index)
            if length > MAX_CELL_TEXT:
                _fail(f"{where}: encoded JSON exceeds cell capacity.")
    else:
        _fail(f"{where}: unsupported evidence type.")
    return length


def _json(value: object, where: str) -> str:
    expected = _json_length(value, where)
    text = json.dumps(
        value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    text = _XSTRING.sub(lambda _: "\\u005f", text)
    if len(text) != expected or len(text) > MAX_CELL_TEXT:
        _fail(f"{where}: encoded JSON cannot be represented exactly.")
    return text


def _references(rows: tuple[SourceRecord, ...]) -> list[list[str | int]]:
    return [[row.source.value, row.source_row] for row in rows]


def _policy(policy) -> dict[str, object] | None:
    if policy is None:
        return None
    return {item.name: getattr(policy, item.name) for item in fields(policy)}


def _solution(solution: SubsetSolution) -> dict[str, object]:
    return {
        "rows_a": _references(solution.rows_a),
        "rows_b": _references(solution.rows_b),
        "amount": _decimal_text(solution.amount, "correspondence solution"),
    }


def _correspondence(finding: ReconciliationFinding) -> dict[str, object] | None:
    analysis = finding.correspondence_analysis
    if analysis is None:
        return None
    anchor = None
    if len(finding.rows_a) == 1 and len(finding.rows_b) > 1:
        anchor = [finding.rows_a[0].source.value, finding.rows_a[0].source_row]
    elif len(finding.rows_b) == 1 and len(finding.rows_a) > 1:
        anchor = [finding.rows_b[0].source.value, finding.rows_b[0].source_row]
    return {
        "policy": _policy(analysis.policy),
        "policy_id": analysis.policy.policy_id,
        "status": analysis.status.value,
        "reason": analysis.reason.value if analysis.reason is not None else None,
        "anchor": anchor,
        "accepted_solution": (
            _solution(analysis.accepted_solution)
            if analysis.accepted_solution is not None
            else None
        ),
        "unassigned_rows_a": _references(analysis.unassigned_rows_a),
        "unassigned_rows_b": _references(analysis.unassigned_rows_b),
        "ambiguity_witnesses": [_solution(solution) for solution in analysis.ambiguity_witnesses],
        "planned_combinations": analysis.planned_combinations,
        "examined_combinations": analysis.examined_combinations,
        "reserved_combinations": analysis.reserved_combinations,
        "search_complete": analysis.search_complete,
    }


def _guard_graph(report: ReportSnapshot) -> None:
    """Reject expansion/collection hazards before deep validation or generation."""

    result = report.result
    if not isinstance(result.findings, tuple) or len(result.findings) > MAX_REPORT_ROWS:
        _fail("Findings: complete population exceeds the workbook row policy.")
    rows = len(result.findings)
    for name in ("total_a", "total_b", "amount_tolerance"):
        _decimal_length(getattr(result, name), f"Result {name}")
    _string(report.application_version, "Application version")
    for source in (report.source_a, report.source_b):
        _string(source.label, "Source label")
        _string(source.sha256, "Source digest")
        _integer(source.record_count, "Source record count")
        if source.worksheet is not None:
            _string(source.worksheet, "Selected worksheet")
    if len(report.key_pairs) > (MAX_CELL_TEXT - 2) // 8:
        _fail("Configuration: too many key mappings for one encoded cell.")
    if len(result.comparison_fields) > (MAX_CELL_TEXT - 2) // 8:
        _fail("Configuration: too many secondary mappings for one encoded cell.")
    for pair in report.key_pairs:
        for column in pair:
            _string(column, "Key mapping")
    _string(report.amount_a, "File A amount mapping")
    _string(report.amount_b, "File B amount mapping")
    for finding in result.findings:
        _decimal_length(finding.amount_a, "Finding File A amount")
        _decimal_length(finding.amount_b, "Finding File B amount")
        if len(finding.key) > (MAX_CELL_TEXT - 1) // 3:
            _fail("Findings: too many matching-key components for one encoded cell.")
        for component in finding.key:
            _string(component, "Matching key")
        for source_rows in (finding.rows_a, finding.rows_b):
            if not isinstance(source_rows, tuple):
                _fail("Source evidence: source records must be immutable tuples.")
            rows += len(source_rows)
            if rows > MAX_REPORT_ROWS:
                _fail("Source evidence: complete population exceeds the workbook row policy.")
            if len(source_rows) > (MAX_CELL_TEXT - 2) // 8:
                _fail("Findings: too many source references for one encoded cell.")
            for row in source_rows:
                _integer(row.source_row, "Source ordinal")
                _decimal_length(row.amount, "Original source amount")
                if len(row.key) > (MAX_CELL_TEXT - 1) // 3:
                    _fail("Source evidence: too many original-key components for one encoded cell.")
                for component in row.key:
                    _string(component, "Original source key")
                # Even pairs of empty strings require eight JSON characters each.
                if len(row.raw_fields) > (MAX_CELL_TEXT - 2) // 8:
                    _fail("Source evidence: too many raw fields for one encoded cell.")
                for name, value in row.raw_fields.items():
                    _string(name, "Original field name")
                    _string(value, "Original field value")
        if len(finding.field_comparisons) > (MAX_CELL_TEXT - 2) // 8:
            _fail("Findings: too many secondary comparisons for one encoded cell.")
        for comparison in finding.field_comparisons:
            _string(comparison.mapping.file_a, "Secondary File A column")
            _string(comparison.mapping.file_b, "Secondary File B column")
            for values in (comparison.values_a, comparison.values_b):
                if len(values) > (MAX_CELL_TEXT - 1) // 3:
                    _fail("Findings: too many secondary values for one encoded cell.")
                for value in values:
                    _string(value, "Secondary evidence")
        analysis = finding.correspondence_analysis
        if analysis is not None:
            if len(analysis.ambiguity_witnesses) > (MAX_CELL_TEXT - 2) // 8:
                _fail("Correspondence: too many witnesses for one encoded cell.")
            for unassigned in (analysis.unassigned_rows_a, analysis.unassigned_rows_b):
                if len(unassigned) > (MAX_CELL_TEXT - 2) // 8:
                    _fail("Correspondence: too many residual references for one encoded cell.")
            solutions = analysis.ambiguity_witnesses
            if analysis.accepted_solution is not None:
                solutions = (analysis.accepted_solution, *solutions)
            for solution in solutions:
                _decimal_length(solution.amount, "Stored correspondence amount")
                if any(
                    len(side) > (MAX_CELL_TEXT - 2) // 8
                    for side in (solution.rows_a, solution.rows_b)
                ):
                    _fail("Correspondence: too many solution references for one encoded cell.")
    if report.review_session is not None:
        rows += len(report.review_session.reviews)
        if rows > MAX_REPORT_ROWS:
            _fail("Report: complete population exceeds the workbook row policy.")
        for review in report.review_session.reviews:
            _string(review.note, "Analyst note")
    if rows > MAX_REPORT_ROWS:
        _fail("Report: complete population exceeds the workbook row policy.")
    for category in report.categories:
        _integer(category.count, "Category finding count")
        for name in ("total_a", "total_b", "net_difference"):
            _decimal_length(
                getattr(category, name), f"Category {name}", signed=name == "net_difference"
            )


def _summary(report: ReportSnapshot) -> list[tuple]:
    result = report.result
    session = report.review_session
    rows = [
        ("Measure", "Value", "File A total text", "File B total text", "Net delta text"),
        ("TallyDiff reconciliation workbook", "Complete stored results"),
        ("Workbook format version", WORKBOOK_FORMAT_VERSION),
        ("Application version", _json(report.application_version, "Application version")),
        ("Reconciliation mode", result.mode.value),
        ("File A control total", _decimal_text(report.total_a, "File A control total")),
        ("File B control total", _decimal_text(report.total_b, "File B control total")),
        (
            "Control difference (A - B)",
            _decimal_text(report.control_difference, "Control difference", signed=True),
        ),
        ("Finding count", report.finding_count),
        ("Review-required finding count", report.review_required_count),
        ("Accepted tolerance variance count", report.accepted_variance_count),
        (
            "Net accepted variance (A - B)",
            _decimal_text(report.accepted_variance, "Accepted variance", signed=True),
        ),
        ("Secondary mismatch finding count", len(result.secondary_mismatch_findings)),
        ("Inferred correspondence finding count", len(result.inferred_correspondence_findings)),
        ("Analyst review snapshot", "attached" if session is not None else "not attached"),
        ("Analyst review complete count", session.complete_count if session is not None else None),
        ("Financial categories", "Complete key-group counts and exact totals"),
    ]
    for category in report.categories:
        rows.append(
            (
                category.category.value,
                category.count,
                _decimal_text(category.total_a, "Category File A total"),
                _decimal_text(category.total_b, "Category File B total"),
                _decimal_text(category.net_difference, "Category net delta", signed=True),
            )
        )
    rows.extend(
        (
            (
                "Financial text",
                "Amounts are exact decimal text; Excel arithmetic/numeric sorting needs "
                "an explicit external conversion. No approximate numeric values are supplied.",
            ),
            (
                "Completeness",
                "Every finding and original source record is included. "
                "Display filters and analyst dispositions never remove financial evidence.",
            ),
            (
                "Control equality",
                "Zero net difference does not imply that every finding is clean. "
                "Opposing differences and accepted variances can cancel.",
            ),
            (
                "Secondary evidence",
                "Exact distinct values, with existing comparability rules; "
                "not occurrence counts, row pairing, associations or allocation.",
            ),
            (
                "Inferred correspondence",
                "Stored bounded analysis only. Accepted inference "
                "requires review. Witnesses are alternatives; residuals remain in their parent.",
            ),
            (
                "Analyst annotations",
                "Saved workflow state only. Review completion does not "
                "change financial categories, deltas, evidence or inference.",
            ),
            (
                "Accounting authority",
                "This workbook does not establish accounting authority "
                "or approval. Discovery remains advisory.",
            ),
            (
                "JSON evidence",
                "Decode compact ASCII JSON to recover exact strings and ordered "
                "arrays. JSON underscore escapes protect literal OOXML escape sequences.",
            ),
            (
                "Source ordinals",
                "CSV uses logical record ordinals; XLSX uses actual worksheet "
                "row numbers. Original source fields are in Source evidence.",
            ),
            (
                "Format compatibility",
                "Check the workbook format version before importing sheets or columns. "
                "The application version identifies the software that created this file.",
            ),
        )
    )
    return rows


def _configuration(report: ReportSnapshot) -> list[tuple]:
    result = report.result
    rows = [("Field", "Value")]
    for source in (report.source_a, report.source_b):
        prefix = f"File {source.source.value}"
        rows.extend(
            (
                (f"{prefix} source role", source.source.value),
                (f"{prefix} label JSON", _json(source.label, f"{prefix} label")),
                (f"{prefix} format", source.input_format),
                (f"{prefix} worksheet JSON", _json(source.worksheet, f"{prefix} worksheet")),
                (f"{prefix} SHA-256", source.sha256),
                (f"{prefix} source-record count", source.record_count),
            )
        )
    normalization = None
    if result.key_normalization is not None:
        normalization = [
            {item.name: getattr(rules, item.name) for item in fields(rules)}
            for rules in result.key_normalization.component_rules
        ]
    rows.extend(
        (
            ("Ordered key mappings JSON", _json(report.key_pairs, "Ordered key mappings")),
            ("Amount mappings JSON", _json((report.amount_a, report.amount_b), "Amount mappings")),
            (
                "Ordered secondary mappings JSON",
                _json(
                    [(mapping.file_a, mapping.file_b) for mapping in result.comparison_fields],
                    "Secondary mappings",
                ),
            ),
            ("Amount tolerance text", _decimal_text(result.amount_tolerance, "Amount tolerance")),
            ("Reconciliation mode", result.mode.value),
            ("Normalization rules JSON", _json(normalization, "Normalization rules")),
            ("Correspondence policy JSON", _json(_policy(result.one_to_many_policy), "Policy")),
            ("Binding fingerprint", report.binding.result_fingerprint),
            (
                "Source identity",
                "Labels are presentation only. Digests and selected formats/"
                "worksheets describe the same run supplied to build_report; "
                "no authenticity is implied.",
            ),
        )
    )
    return rows


def _plan(report: ReportSnapshot) -> list[tuple[str, list[tuple]]]:
    budget = [0, 0, 0]
    plan = []
    for name, rows in (("Summary", _summary(report)), ("Configuration", _configuration(report))):
        for index, row in enumerate(rows, 1):
            _check_row(name, index, row, budget)
        plan.append((name, rows))
    findings = []
    evidence = []

    def append(name, rows, row):
        _check_row(name, len(rows) + 1, row, budget)
        rows.append(row)

    append("Findings", findings, FINDINGS_COLUMNS)
    append("Source evidence", evidence, SOURCE_COLUMNS)
    for finding in report.result.findings:
        key = _json(finding.key, "Matching key")
        comparisons = [
            {
                "mapping": [item.mapping.file_a, item.mapping.file_b],
                "values_a": item.values_a,
                "values_b": item.values_b,
                "status": item.status.value,
            }
            for item in finding.field_comparisons
        ]
        append(
            "Findings",
            findings,
            (
                key,
                finding.category.value,
                _decimal_text(finding.amount_a, "Finding amount A") if finding.rows_a else None,
                _decimal_text(finding.amount_b, "Finding amount B") if finding.rows_b else None,
                _decimal_text(finding.delta, "Finding delta", signed=True),
                _json(_references(finding.rows_a), "File A references"),
                _json(_references(finding.rows_b), "File B references"),
                len(finding.rows_a),
                len(finding.rows_b),
                finding.is_exception,
                finding.category is FindingCategory.WITHIN_TOLERANCE and not finding.is_exception,
                _json(
                    [item.status.value for item in finding.field_comparisons], "Secondary status"
                ),
                _json(comparisons, "Secondary evidence"),
                finding.correspondence_status.value if finding.correspondence_status else "none",
                _json(_correspondence(finding), "Correspondence evidence"),
            ),
        )
        for source_rows in (finding.rows_a, finding.rows_b):
            for row in source_rows:
                append(
                    "Source evidence",
                    evidence,
                    (
                        row.source.value,
                        row.source_row,
                        key,
                        _json(row.key, "Original key"),
                        _decimal_text(row.amount, "Original source amount"),
                        _json(list(row.raw_fields.items()), "Ordered raw fields"),
                    ),
                )
    plan.extend((("Findings", findings), ("Source evidence", evidence)))
    if report.review_session is not None:
        reviews = []
        append("Analyst review", reviews, REVIEW_COLUMNS)
        for review in report.review_session.reviews:
            append(
                "Analyst review",
                reviews,
                (
                    _json(review.matching_key, "Review key"),
                    review.disposition.value,
                    _json(review.note, "Exact analyst note"),
                ),
            )
        plan.append(("Analyst review", reviews))
    return plan


def _check_row(name: str, row_index: int, row: tuple, budget: list[int]) -> None:
    """Charge a row before retaining it, bounding the plan as well as the workbook."""

    if row_index > MAX_WORKSHEET_ROWS:
        _fail(f"{name}: worksheet row limit exceeded.")
    if len(row) > MAX_WORKSHEET_COLUMNS:
        _fail(f"{name}: worksheet column limit exceeded.")
    budget[0] += 1
    budget[1] += len(row)
    if budget[0] > MAX_REPORT_ROWS:
        _fail("Workbook aggregate row budget exceeded.")
    if budget[1] > MAX_REPORT_CELLS:
        _fail("Workbook allocated-cell budget exceeded.")
    for column, value in enumerate(row, 1):
        where = f"{name} row {row_index} column {column}"
        if isinstance(value, str):
            _string(value, where)
            if not value.isascii() or any(ord(character) < 32 for character in value):
                _fail(f"{where}: text must use the authoritative ASCII encoding.")
            budget[2] += len(value)
            if budget[2] > MAX_TOTAL_TEXT_BYTES:
                _fail("Workbook encoded-text budget exceeded.")
        elif type(value) is int:
            _integer(value, where)
        elif value is not None and type(value) is not bool:
            _fail(f"{where}: unsupported spreadsheet cell type.")


def _check_plan(plan: list[tuple[str, list[tuple]]]) -> None:
    budget = [0, 0, 0]
    for name, rows in plan:
        if name not in _SHEETS or len(name) > 31 or re.search(r"[\\/*?:\[\]]", name):
            _fail("Workbook worksheet name is invalid.")
        for row_index, row in enumerate(rows, 1):
            _check_row(name, row_index, row, budget)


class _LimitedBuffer(BytesIO):
    def __init__(self, limit: int, label: str):
        super().__init__()
        self.limit = limit
        self.label = label

    def write(self, data):
        if self.tell() + len(data) > self.limit:
            _fail(f"{self.label} budget exceeded.")
        return super().write(data)


class _LimitedArchive(ZipFile):
    def __init__(self, output):
        super().__init__(output, "w", ZIP_DEFLATED, allowZip64=False)
        self.xml_bytes = 0

    def writestr(self, name, data, *args, **kwargs):
        size = len(data.encode("utf-8")) if isinstance(data, str) else len(data)
        if self.xml_bytes + size > MAX_XML_BYTES:
            _fail("Workbook cumulative XML budget exceeded.")
        self.xml_bytes += size
        return super().writestr(name, data, *args, **kwargs)

    def write(self, *args, **kwargs):
        _fail("Workbook serializer attempted a filesystem-backed archive operation.")


class _MemoryExcelWriter(ExcelWriter):
    """Keep openpyxl worksheet XML in memory instead of its default temp files.

    The narrow adapter uses openpyxl's worksheet writer (tested against the locked
    runtime) for this fixed, link/chart/comment-free schema. Unsupported writer
    changes fail closed; there is no disk-backed fallback.
    """

    def write_worksheet(self, worksheet):
        with _LimitedBuffer(MAX_XML_BYTES, "Worksheet XML") as output:
            writer = WorksheetWriter(worksheet, out=output)
            try:
                writer.write()
                worksheet._rels = writer._rels
                self._archive.writestr(worksheet.path[1:], output.getvalue())
                self.manifest.append(worksheet)
            finally:
                writer.close()


def _render(plan: list[tuple[str, list[tuple]]]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.properties.creator = "TallyDiff"
    workbook.properties.title = "TallyDiff reconciliation workbook"
    workbook.properties.description = (
        "Workbook format v1; exact financial text; no accounting approval"
    )
    header_fill = PatternFill("solid", fgColor="213D54")
    header_font = Font(name="Arial", size=10, color="FFFFFF", bold=True)
    body_font = Font(name="Arial", size=10, color="172333")
    rule = Border(bottom=Side(style="thin", color="C6D0D8"))
    widths = {
        "Summary": (47, 74, 25, 25, 25),
        "Configuration": (38, 100),
        "Findings": (36, 25, 27, 27, 27, 28, 28, 18, 18, 18, 20, 30, 60, 27, 70),
        "Source evidence": (12, 20, 36, 36, 29, 100),
        "Analyst review": (36, 25, 100),
    }
    try:
        for name, rows in plan:
            sheet = workbook.create_sheet(name)
            sheet.sheet_view.showGridLines = False
            sheet.sheet_view.zoomScale = 90
            sheet.freeze_panes = "B2" if name in ("Findings", "Source evidence") else "A2"
            if name != "Summary":
                sheet.auto_filter.ref = f"A1:{get_column_letter(len(rows[0]))}{len(rows)}"
            for index, width in enumerate(widths[name], 1):
                sheet.column_dimensions[get_column_letter(index)].width = width
            for row_index, values in enumerate(rows, 1):
                for column, value in enumerate(values, 1):
                    cell = sheet.cell(row_index, column, value)
                    cell.font = header_font if row_index == 1 else body_font
                    cell.alignment = Alignment(
                        vertical="top",
                        wrap_text=True,
                        horizontal="center" if row_index == 1 else "left",
                    )
                    if isinstance(value, str):
                        cell.data_type = "s"
                        cell.number_format = "@"
                    elif type(value) is int:
                        cell.number_format = "0"
                    if row_index == 1:
                        cell.fill = header_fill
                        cell.border = rule
                if row_index == 1:
                    sheet.row_dimensions[row_index].height = 32
            sheet.sheet_properties.pageSetUpPr.fitToPage = True
            sheet.page_setup.orientation = "landscape"
            sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
            sheet.page_setup.fitToWidth = 1
            sheet.page_setup.fitToHeight = 0
            sheet.print_title_rows = "1:1"
        with _LimitedBuffer(MAX_ARTIFACT_BYTES, "Workbook ZIP artifact") as output:
            with _LimitedArchive(output) as archive:
                _MemoryExcelWriter(workbook, archive).save()
            return output.getvalue()
    finally:
        workbook.close()


def _check_serialized(data: bytes, sheet_count: int) -> None:
    expected = {
        "[Content_Types].xml",
        "_rels/.rels",
        "docProps/app.xml",
        "docProps/core.xml",
        "xl/theme/theme1.xml",
        "xl/styles.xml",
        "xl/workbook.xml",
        "xl/_rels/workbook.xml.rels",
        *(f"xl/worksheets/sheet{index}.xml" for index in range(1, sheet_count + 1)),
    }
    with ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        if len(names) != len(expected) or set(names) != expected:
            _fail("Workbook contains unexpected or duplicated archive content.")
        if sum(item.file_size for item in archive.infolist()) > MAX_XML_BYTES:
            _fail("Workbook serialized XML budget exceeded.")
        for name in names:
            with archive.open(name) as source:
                for event, element in iterparse(source, events=("start", "end")):
                    if event == "start":
                        tag = element.tag.rsplit("}", 1)[-1]
                        if tag in {"f", "hyperlink", "externalLink", "oleObject", "connection"}:
                            _fail("Workbook contains executable or externally linked content.")
                        if tag == "Relationship" and (
                            element.get("TargetMode") == "External"
                            or element.get("Type", "").endswith(("/hyperlink", "/externalLink"))
                        ):
                            _fail("Workbook contains an external relationship.")
                        if tag == "c" and element.get("t") in {"f", "e"}:
                            _fail("Workbook contains a formula or error cell.")
                    else:
                        element.clear()


def export_report_xlsx(report: ReportSnapshot) -> bytes:
    """Return an all-or-error, in-memory XLSX v1 of the complete stored report.

    Existing ReportSnapshot admission remains authoritative. A separate validation
    copy protects the input from its post-init derived-field assignment. All
    representation/size checks precede Workbook construction; serialization has
    additional XML/ZIP high-water limits. Invalid arguments/snapshots and excess
    data raise WorkbookExportError. No source bytes, matching, discovery, subset
    search, automatic file persistence or spreadsheet financial formulas are used.
    Logical contents are deterministic; ZIP/core metadata may vary across time.
    """

    try:
        if not isinstance(report, ReportSnapshot):
            _fail("Workbook export requires a ReportSnapshot.")
        _guard_graph(report)
        validated = replace(report)
        if len(validated.categories) != len(report.categories) or any(
            stored.category is not expected.category
            or stored.count != expected.count
            or any(
                getattr(stored, name).as_tuple() != getattr(expected, name).as_tuple()
                for name in ("total_a", "total_b", "net_difference")
            )
            for stored, expected in zip(report.categories, validated.categories, strict=True)
        ):
            _fail("Snapshot cached category totals are inconsistent with its result.")
        plan = _plan(report)
        _check_plan(plan)
        data = _render(plan)
        _check_serialized(data, len(plan))
        return data
    except WorkbookExportError:
        raise
    except Exception as exc:
        raise WorkbookExportError(
            f"Workbook export rejected invalid data or a serializer failure ({type(exc).__name__})."
            + _FALLBACK
        ) from exc
