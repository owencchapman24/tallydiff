"""The workbook is passive, bounded, exact, and losslessly joins stored evidence."""

import hashlib
import inspect
import json
import re
import sys
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal, Inexact, InvalidOperation, Rounded, localcontext
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

import tallydiff
import tallydiff.discovery as discovery
import tallydiff.engine as engine
import tallydiff.ingest as ingestion
import tallydiff.normalization as normalization
import tallydiff.report_xlsx as workbook_export
import tallydiff.reporting as reporting
import tallydiff.review as review_domain
import tallydiff.subset_matching as subset_matching
import tallydiff.xlsx as xlsx_input
from tallydiff import (
    ColumnMapping,
    ComparisonFieldMapping,
    FindingReview,
    KeyNormalizationConfig,
    KeyNormalizationRules,
    ReconciliationMode,
    ReviewBinding,
    ReviewDisposition,
    ReviewSession,
    Source,
    SourceRecord,
    export_exceptions_csv,
    export_mapping_profile,
    export_report_html,
    export_review_session,
    export_reviewed_exceptions_csv,
    reconcile,
)
from tallydiff.report_xlsx import WorkbookExportError, export_report_xlsx
from tallydiff.reporting import ReportError, ReportSnapshot, ReportSource, build_report

SHEETS = ["Summary", "Configuration", "Findings", "Source evidence"]
SOURCE_HEADERS = [
    "Source",
    "Source row",
    "Matching key JSON",
    "Original key JSON",
    "Original amount text",
    "Raw fields JSON",
]
REVIEW_HEADERS = ["Matching key JSON", "Disposition", "Note JSON"]
FINDING_HEADERS = [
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
]
CORE = (
    ("A_ONLY", ("5.00",), ()),
    ("B_ONLY", (), ("1.00",)),
    ("CLEAN", ("2.00",), ("2.00",)),
    ("MISMATCH", ("3.00",), ("2.00",)),
    ("TOLERATED", ("4.00",), ("4.01",)),
    ("SECONDARY", ("6.00",), ("6.00",)),
    ("DUP", ("3.00",), ("1.00", "2.00")),
)


def _snapshot(
    specifications=CORE,
    *,
    mode=ReconciliationMode.UNIQUE,
    tolerance="0.01",
    comparisons=True,
    raw_text="untouched evidence",
    value_a="USD",
    value_b="USD",
    label_a="Ledger A.csv",
    label_b="Ledger B.xlsx",
    key_pairs=None,
    normalization=None,
):
    key_pairs = key_pairs or (("vendor_a", "supplier_b"), ("document_a", "reference_b"))
    fields = (ComparisonFieldMapping("memo_a", "memo_b"),) if comparisons else ()
    records_a, records_b = [], []
    for key, amounts_a, amounts_b in specifications:
        key = key if isinstance(key, tuple) else (key, "001")
        for source, records, amounts, memo in (
            (Source.A, records_a, amounts_a, value_a),
            (Source.B, records_b, amounts_b, "CAD" if key[0] == "SECONDARY" else value_b),
        ):
            side = 0 if source is Source.A else 1
            for amount in amounts:
                raw = {pair[side]: part for pair, part in zip(key_pairs, key, strict=True)}
                raw.update(
                    {
                        "amount_a" if source is Source.A else "gross_b": amount,
                        "memo_a" if source is Source.A else "memo_b": memo,
                        "unselected": raw_text,
                    }
                )
                records.append(SourceRecord(source, len(records) + 2, key, Decimal(amount), raw))
    result = reconcile(
        records_a,
        records_b,
        mode=mode,
        amount_tolerance=Decimal(tolerance),
        comparison_fields=fields,
        key_normalization=normalization,
    )
    return build_report(
        result,
        data_a=b"source A bytes",
        data_b=b"source B bytes",
        mapping=ColumnMapping(key_pairs, "amount_a", "gross_b", comparison_fields=fields),
        label_a=label_a,
        label_b=label_b,
        format_a="csv",
        format_b="xlsx",
        worksheet_b="Transactions",
    )


@contextmanager
def _book(payload):
    assert isinstance(payload, bytes) and payload.startswith(b"PK")
    book = load_workbook(BytesIO(payload), data_only=False, keep_links=False)
    try:
        yield book
    finally:
        book.close()


def _rows(sheet):
    headers = [cell.value for cell in sheet[1]]
    return [dict(zip(headers, row, strict=True)) for row in sheet.iter_rows(min_row=2)]


def _metrics(sheet):
    return {row[0].value: row[1] for row in sheet.iter_rows() if len(row) >= 2}


def _json(cell):
    assert cell.data_type == "s" and isinstance(cell.value, str)
    assert cell.value.isascii()
    parsed = json.loads(cell.value)
    # Literal OOXML _xHHHH_ prefixes deliberately use an additional JSON
    # underscore escape; JSON decoding is the authoritative reconstruction.
    return parsed


def _logical(book):
    return tuple(
        (
            sheet.title,
            tuple(tuple((cell.value, cell.data_type) for cell in row) for row in sheet.iter_rows()),
        )
        for sheet in book
    )


def _forbid_workbook(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Invalid report reached workbook allocation before complete preflight")

    monkeypatch.setattr(workbook_export, "Workbook", forbidden)


def test_public_workbook_api_is_additive_and_explicit():
    assert tallydiff.export_report_xlsx is export_report_xlsx
    assert tallydiff.WorkbookExportError is WorkbookExportError
    assert issubclass(WorkbookExportError, ReportError)
    assert workbook_export.WORKBOOK_FORMAT_VERSION == 1
    assert "WORKBOOK_FORMAT_VERSION" not in tallydiff.__all__
    signature = inspect.signature(export_report_xlsx)
    assert list(signature.parameters) == ["report"]
    assert signature.parameters["report"].annotation is ReportSnapshot
    assert signature.return_annotation is bytes


@pytest.mark.parametrize("mode", tuple(ReconciliationMode))
def test_all_modes_keep_independent_controls_counts_and_complete_source_population(mode):
    report = _snapshot(mode=mode)
    payload = export_report_xlsx(report)
    with _book(payload) as book:
        assert book.sheetnames == SHEETS
        summary = _metrics(book["Summary"])
        assert summary["Workbook format version"].value == 1
        assert _json(summary["Application version"]) == report.application_version
        expected = {
            "File A control total": "23.00",
            "File B control total": "18.01",
            "Control difference (A - B)": "+4.99",
            "Net accepted variance (A - B)": "-0.01",
        }
        for label, value in expected.items():
            assert summary[label].value == value and summary[label].data_type == "s"
        assert summary["Finding count"].value == 7
        assert summary["Review-required finding count"].value == (
            4 if mode is ReconciliationMode.GROUPED_BY_KEY else 5
        )
        assert summary["Accepted tolerance variance count"].value == 1
        rows = _rows(book["Findings"])
        assert [cell.value for cell in book["Findings"][1]] == FINDING_HEADERS
        assert len(rows) == 7
        assert [_json(row["Matching key JSON"]) for row in rows] == [
            [key, "001"]
            for key in ("A_ONLY", "B_ONLY", "CLEAN", "DUP", "MISMATCH", "SECONDARY", "TOLERATED")
        ]
        source = _rows(book["Source evidence"])
        assert [cell.value for cell in book["Source evidence"][1]] == SOURCE_HEADERS
        assert len(source) == 13
        assert sum(row["Source"].value == "A" for row in source) == 6
        assert sum(row["Source"].value == "B" for row in source) == 7
        expected_records = {
            (record.source.value, record.source_row): (finding.key, record)
            for finding in report.result.findings
            for record in (*finding.rows_a, *finding.rows_b)
        }
        assert len(expected_records) == 13
        for row in source:
            identity = (row["Source"].value, row["Source row"].value)
            key, original = expected_records.pop(identity)
            assert _json(row["Matching key JSON"]) == list(key)
            assert _json(row["Original key JSON"]) == list(original.key)
            assert row["Original amount text"].value == format(original.amount, "f")
            assert row["Original amount text"].data_type == "s"
            assert row["Source row"].data_type == "n"
            assert _json(row["Raw fields JSON"]) == [
                list(pair) for pair in original.raw_fields.items()
            ]
        assert not expected_records
        by_key = {tuple(_json(row["Matching key JSON"])): row for row in rows}
        expected_financial = {
            "A_ONLY": ("a_only", "5.00", None, "+5.00", 1, 0, True, False),
            "B_ONLY": ("b_only", None, "1.00", "-1.00", 0, 1, True, False),
            "CLEAN": ("exact_match", "2.00", "2.00", "0.00", 1, 1, False, False),
            "MISMATCH": ("amount_mismatch", "3.00", "2.00", "+1.00", 1, 1, True, False),
            "SECONDARY": ("exact_match", "6.00", "6.00", "0.00", 1, 1, True, False),
            "TOLERATED": ("within_tolerance", "4.00", "4.01", "-0.01", 1, 1, False, True),
            "DUP": (
                "duplicate_ambiguous" if mode is ReconciliationMode.UNIQUE else "exact_match",
                "3.00",
                "3.00",
                "0.00",
                1,
                2,
                mode is not ReconciliationMode.GROUPED_BY_KEY,
                False,
            ),
        }
        financial_columns = [
            "Category",
            "File A amount text",
            "File B amount text",
            "Delta text",
            "File A row count",
            "File B row count",
            "Review required",
            "Accepted tolerance",
        ]
        for key, values in expected_financial.items():
            row = by_key[(key, "001")]
            assert tuple(row[column].value for column in financial_columns) == values
            for column in ("File A amount text", "File B amount text", "Delta text"):
                if row[column].value is not None:
                    assert row[column].data_type == "s"
            assert row["Review required"].data_type == row["Accepted tolerance"].data_type == "b"
            assert len(_json(row["File A references JSON"])) == values[4]
            assert len(_json(row["File B references JSON"])) == values[5]
        expected_categories = {
            "exact_match": (
                2 if mode is ReconciliationMode.UNIQUE else 3,
                "8.00" if mode is ReconciliationMode.UNIQUE else "11.00",
                "8.00" if mode is ReconciliationMode.UNIQUE else "11.00",
                "0.00",
            ),
            "within_tolerance": (1, "4.00", "4.01", "-0.01"),
            "amount_mismatch": (1, "3.00", "2.00", "+1.00"),
            "a_only": (1, "5.00", "0", "+5.00"),
            "b_only": (1, "0", "1.00", "-1.00"),
            "duplicate_ambiguous": (1, "3.00", "3.00", "0.00")
            if mode is ReconciliationMode.UNIQUE
            else (0, "0", "0", "0"),
        }
        category_rows = {
            row[0].value: row
            for row in book["Summary"].iter_rows()
            if row[0].value in expected_categories
        }
        assert set(category_rows) == set(expected_categories)
        for category, expected in expected_categories.items():
            assert tuple(cell.value for cell in category_rows[category][1:5]) == expected
            assert all(cell.data_type == "s" for cell in category_rows[category][2:5])


@pytest.mark.parametrize("empty", (False, True), ids=("clean", "header-only"))
@pytest.mark.parametrize("with_review", (False, True), ids=("no-review", "attached-empty-review"))
def test_clean_and_header_only_reports_have_fixed_complete_sheets(empty, with_review):
    report = _snapshot(() if empty else (("CLEAN", ("10.1234",), ("10.1234",)),))
    if with_review:
        report = replace(report, review_session=ReviewSession.unreviewed(report.binding))
    with _book(export_report_xlsx(report)) as book:
        assert book.sheetnames == SHEETS + (["Analyst review"] if with_review else [])
        assert book["Findings"].max_row == (1 if empty else 2)
        assert book["Source evidence"].max_row == (1 if empty else 3)
        assert _metrics(book["Summary"])["Review-required finding count"].value == 0
        if with_review:
            assert book["Analyst review"].max_row == 1
            assert [cell.value for cell in book["Analyst review"][1]] == REVIEW_HEADERS


def test_optional_review_preserves_all_dispositions_and_exact_unprefixed_notes():
    report = _snapshot()
    notes = (
        "",
        '=HYPERLINK("https://evil.invalid","x")\r\n\t caf\u00e9 \U0001f9fe',
        '  @SUM(1,2) "quote" \\ trailing ',
        "+00123",
        "#N/A",
    )
    dispositions = tuple(ReviewDisposition)
    reviews = tuple(
        FindingReview(key, dispositions[index % 3], notes[index])
        for index, key in enumerate(report.binding.exception_keys)
    )
    report = replace(report, review_session=ReviewSession(report.binding, reviews))
    with _book(export_report_xlsx(report)) as book:
        rows = _rows(book["Analyst review"])
        assert [cell.value for cell in book["Analyst review"][1]] == REVIEW_HEADERS
        assert len(rows) == 5
        for row, original in zip(rows, reviews, strict=True):
            assert _json(row["Matching key JSON"]) == list(original.matching_key)
            assert row["Disposition"].value == original.disposition.value
            assert row["Disposition"].data_type == "s"
            assert _json(row["Note JSON"]) == original.note
            assert not _json(row["Note JSON"]).startswith("Note: ")
        assert len(_rows(book["Findings"])) == 7


@pytest.mark.parametrize(
    "text",
    (
        '=HYPERLINK("https://evil.invalid","x")',
        "+00123",
        "-00123",
        "@SUM(1,2)",
        "#N/A",
        "#REF!",
        "https://evil.invalid/track?q=1",
        "  leading space\t",
        'quote " \\ <script>& caf\u00e9 e\u0301 \U0001f9fe\r\nCR\rLF\nTAB\tNUL\x00CTRL\x1f\x85',
    ),
)
def test_untrusted_values_round_trip_as_canonical_literal_json_in_fixed_sheets(text):
    pairs = ((text + " key", "B header"), ("A component 2", "B component 2"))
    report = _snapshot(
        (((text, "000000000000000000000123"), ("1.00",), ("2.00",)),),
        raw_text=text,
        value_a=text,
        value_b=text + " B",
        label_a=text,
        label_b=text,
        key_pairs=pairs,
    )
    with _book(export_report_xlsx(report)) as book:
        assert book.sheetnames == SHEETS
        rows = _rows(book["Source evidence"])
        for row in rows:
            key = _json(row["Original key JSON"])
            assert key == [text, "000000000000000000000123"]
            raw = _json(row["Raw fields JSON"])
            assert raw[-1] == ["unselected", text]
            assert raw[0][0] == (text + " key" if row["Source"].value == "A" else "B header")
        for sheet in book:
            for row in sheet:
                for cell in row:
                    assert cell.data_type not in ("f", "e")
                    assert cell.hyperlink is None
        configuration = _metrics(book["Configuration"])
        assert any(
            _json(cell) == text
            for cell in configuration.values()
            if cell.data_type == "s" and isinstance(cell.value, str) and cell.value.startswith('"')
        )


def test_no_executable_or_externally_linked_zip_parts_xml_or_relationships():
    report = _snapshot(raw_text="=1+2 https://evil.invalid <script> #N/A")
    report = replace(report, review_session=ReviewSession.unreviewed(report.binding))
    payload = export_report_xlsx(report)
    with ZipFile(BytesIO(payload)) as archive:
        expected = {
            "docProps/app.xml",
            "docProps/core.xml",
            "xl/theme/theme1.xml",
            "xl/styles.xml",
            "_rels/.rels",
            "xl/workbook.xml",
            "xl/_rels/workbook.xml.rels",
            "[Content_Types].xml",
            *(f"xl/worksheets/sheet{index}.xml" for index in range(1, 6)),
        }
        assert set(archive.namelist()) == expected
        for name in archive.namelist():
            if name.endswith((".xml", ".rels")):
                root = ElementTree.fromstring(archive.read(name))
                for node in root.iter():
                    assert node.tag.rsplit("}", 1)[-1] not in ("f", "hyperlink", "oleObject")
                    if node.tag.rsplit("}", 1)[-1] == "Relationship":
                        assert node.get("TargetMode") != "External"
                        assert not node.get("Type", "").endswith("/hyperlink")


def test_composite_identity_and_original_normalized_keys_remain_distinct():
    normalization_config = KeyNormalizationConfig(
        (KeyNormalizationRules(casefold=True), KeyNormalizationRules(casefold=True))
    )
    report = _snapshot(
        ((("A", "B / C"), ("1",), ("1",)), (("A / B", "C"), ("2",), ("2",))),
        normalization=normalization_config,
    )
    with _book(export_report_xlsx(report)) as book:
        keys = [_json(row["Matching key JSON"]) for row in _rows(book["Findings"])]
        assert keys == [["a", "b / c"], ["a / b", "c"]]
        assert len({" / ".join(key) for key in keys}) < len(keys)
        originals = [_json(row["Original key JSON"]) for row in _rows(book["Source evidence"])]
        assert ["A", "B / C"] in originals and ["A / B", "C"] in originals


@pytest.mark.parametrize("value", (None, {}, (), "report", b"report"))
def test_renderer_requires_reporting_snapshot(value):
    with pytest.raises(WorkbookExportError, match="ReportSnapshot"):
        export_report_xlsx(value)


@pytest.mark.parametrize(
    "text",
    ("_x000D_", "_x0041_", "_x005F_", "_x005F_x0041_", "_X00aF_", r"_x0000_ literal \u005f \n"),
)
def test_literal_ooxml_escape_tokens_are_protected_without_changing_decoded_evidence(text):
    report = _snapshot(
        ((text, ("1",), ("2",)),), raw_text=text, value_a=text, value_b=text, label_a=text
    )
    session = ReviewSession(
        report.binding,
        (FindingReview((text, "001"), ReviewDisposition.REVIEW_COMPLETE, text),),
    )
    report = replace(report, review_session=session)
    with _book(export_report_xlsx(report)) as book:
        configuration = _metrics(book["Configuration"])
        assert _json(configuration["File A label JSON"]) == text
        source = _rows(book["Source evidence"])
        for row in source:
            assert _json(row["Original key JSON"]) == [text, "001"]
            assert _json(row["Raw fields JSON"])[-1] == ["unselected", text]
            assert "\\u005f" in row["Raw fields JSON"].value
            assert re.search(r"_[xX][0-9a-fA-F]{4}_", row["Raw fields JSON"].value) is None
        note = _rows(book["Analyst review"])[0]["Note JSON"]
        assert _json(note) == text and "\\u005f" in note.value


def test_export_writes_no_worksheet_scratch_files(monkeypatch):
    report = _snapshot(mode=ReconciliationMode.BOUNDED_ONE_TO_MANY)

    def forbidden(*args, **kwargs):
        pytest.fail("The workbook renderer attempted to create a worksheet temporary file")

    monkeypatch.setattr("openpyxl.worksheet._writer.create_temporary_file", forbidden)
    with _book(export_report_xlsx(report)) as book:
        assert book.sheetnames == SHEETS
        assert book["Source evidence"].max_row == 14


def test_aggregate_text_budget_stops_encoding_incrementally_before_workbook_allocation(monkeypatch):
    report = _snapshot(
        tuple((f"KEY{index:03d}", ("1",), ("1",)) for index in range(100)),
        comparisons=False,
        raw_text="x" * 1024,
    )
    real_json = workbook_export._json
    encoded_source_rows = []

    def counted(value, where):
        if where == "Ordered raw fields":
            encoded_source_rows.append(value)
            assert len(encoded_source_rows) < 20, "The complete excessive plan was encoded first"
        return real_json(value, where)

    monkeypatch.setattr(workbook_export, "MAX_TOTAL_TEXT_BYTES", 12_000)
    monkeypatch.setattr(workbook_export, "_json", counted)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError, match="encoded-text budget"):
        export_report_xlsx(report)
    assert 0 < len(encoded_source_rows) < 20


@pytest.mark.parametrize(
    "limit", ("MAX_WORKSHEET_ROWS", "MAX_WORKSHEET_COLUMNS", "MAX_REPORT_ROWS")
)
def test_row_column_and_aggregate_boundaries_are_inclusive_without_large_fixtures(
    monkeypatch, limit
):
    report = _snapshot(())
    with _book(export_report_xlsx(report)) as book:
        if limit == "MAX_WORKSHEET_ROWS":
            boundary = max(sheet.max_row for sheet in book)
        elif limit == "MAX_WORKSHEET_COLUMNS":
            boundary = max(sheet.max_column for sheet in book)
        else:
            boundary = sum(sheet.max_row for sheet in book)
    monkeypatch.setattr(workbook_export, limit, boundary)
    assert export_report_xlsx(report).startswith(b"PK")
    monkeypatch.setattr(workbook_export, limit, boundary - 1)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError):
        export_report_xlsx(report)


@pytest.mark.parametrize(
    "amounts_a,amounts_b,status,reason,planned,examined,complete",
    (
        (("300",), ("100", "200", "25"), "unique_exact", None, 7, 7, True),
        (("300",), ("100", "100", "200"), "ambiguous", None, 7, 6, False),
        (("8",), ("1", "2"), "no_exact_subset", None, 3, 3, True),
        (("3",), ("3", "8"), "singleton_only", None, 3, 3, True),
        (("3",), ("1",) * 13, "bound_exceeded", "candidate_row_limit", 0, 0, False),
        (("1", "2"), ("1", "2"), "not_eligible", "both_sides_multiple", 0, 0, False),
    ),
)
def test_bounded_stored_witnesses_residuals_policy_and_search_evidence_are_complete(
    amounts_a,
    amounts_b,
    status,
    reason,
    planned,
    examined,
    complete,
):
    report = _snapshot(
        (("KEY", amounts_a, amounts_b),), mode=ReconciliationMode.BOUNDED_ONE_TO_MANY
    )
    with _book(export_report_xlsx(report)) as book:
        row = _rows(book["Findings"])[0]
        assert row["Correspondence status"].value == status
        evidence = _json(row["Correspondence evidence JSON"])
        assert evidence["status"] == status and evidence["reason"] == reason
        assert evidence["planned_combinations"] == evidence["reserved_combinations"] == planned
        assert evidence["examined_combinations"] == examined
        assert evidence["search_complete"] is complete
        assert evidence["policy"] == {
            "policy_id": "exact_unique_v1",
            "max_candidate_rows": 12,
            "minimum_accepted_subset_rows": 2,
            "max_planned_combinations_per_run": 1_000_000,
            "max_ambiguity_witnesses": 2,
            "exact_amounts_only": True,
            "physical_row_uniqueness": True,
            "singleton_rivals_count": True,
        }
        if status == "unique_exact":
            assert evidence["accepted_solution"]["amount"] == "300"
            assert evidence["accepted_solution"]["rows_b"] == [["B", 2], ["B", 3]]
            assert evidence["unassigned_rows_b"] == [["B", 4]]
            residual = next(
                item
                for item in _rows(book["Source evidence"])
                if item["Source"].value == "B" and item["Source row"].value == 4
            )
            assert residual["Original amount text"].value == "25"
            assert evidence["unassigned_rows_a"] == evidence["ambiguity_witnesses"] == []
        else:
            assert evidence["accepted_solution"] is None
            assert evidence["unassigned_rows_a"] == [
                ["A", index] for index in range(2, 2 + len(amounts_a))
            ]
            assert evidence["unassigned_rows_b"] == [
                ["B", index] for index in range(2, 2 + len(amounts_b))
            ]
        if status == "ambiguous":
            witnesses = evidence["ambiguity_witnesses"]
            assert len(witnesses) == 2
            assert [witness["rows_b"] for witness in witnesses] == [
                [["B", 2], ["B", 4]],
                [["B", 3], ["B", 4]],
            ]
            # Identical 100-value physical rows remain different evidence identities.
            source = _rows(book["Source evidence"])
            assert sum(row["Original amount text"].value == "100" for row in source) == 2
        assert _json(row["Secondary status JSON"]) == ["not_comparable"]
        assert _json(row["Secondary evidence JSON"])[0] == {
            "mapping": ["memo_a", "memo_b"],
            "values_a": ["USD"],
            "values_b": ["USD"],
            "status": "not_comparable",
        }


def test_tolerated_secondary_exception_is_not_mislabeled_as_accepted_variance():
    report = _snapshot((("KEY", ("10.00",), ("10.01",)),), value_a="USD", value_b="CAD")
    with _book(export_report_xlsx(report)) as book:
        row = _rows(book["Findings"])[0]
        assert row["Category"].value == "within_tolerance"
        assert row["Review required"].value is True
        assert row["Accepted tolerance"].value is False
        assert _metrics(book["Summary"])["Accepted tolerance variance count"].value == 0
        assert _json(row["Secondary evidence JSON"]) == [
            {
                "mapping": ["memo_a", "memo_b"],
                "values_a": ["USD"],
                "values_b": ["CAD"],
                "status": "mismatch",
            }
        ]


@pytest.mark.parametrize(
    "tolerance,expected_review,expected_accepted", (("0", 2, 0), ("0.01", 0, 2))
)
def test_opposing_nonzero_deltas_do_not_disappear_when_net_difference_is_zero(
    tolerance,
    expected_review,
    expected_accepted,
):
    report = _snapshot(
        (("A", ("10.00",), ("9.99",)), ("B", ("10.00",), ("10.01",))), tolerance=tolerance
    )
    with _book(export_report_xlsx(report)) as book:
        summary = _metrics(book["Summary"])
        assert summary["Control difference (A - B)"].value == "0.00"
        assert summary["Review-required finding count"].value == expected_review
        assert summary["Accepted tolerance variance count"].value == expected_accepted
        assert [row["Delta text"].value for row in _rows(book["Findings"])] == ["+0.01", "-0.01"]
        disclosures = " ".join(str(cell.value) for row in book["Summary"] for cell in row)
        assert "accounting" in disclosures.lower() and "approval" in disclosures.lower()
        assert "does not imply" in disclosures.lower() and "clean" in disclosures.lower()


def test_precision_scale_original_negative_zero_and_extreme_small_values_are_literal_text():
    report = _snapshot(
        (
            (
                "PRECISION",
                ("12345678901234567890.123456789012345678900",),
                ("12345678901234567890.100000000000000000000",),
            ),
            ("ZERO", ("-0.000",), ()),
            ("SMALL", ("0." + "0" * 1000 + "12300",), ()),
        )
    )
    with localcontext() as context:
        context.prec, context.Emin, context.Emax = 1, -1, 1
        for signal in (Inexact, InvalidOperation, Rounded):
            context.traps[signal] = True
        context.clear_flags()
        payload = export_report_xlsx(report)
        assert not any(context.flags.values())
    with _book(payload) as book:
        rows = {tuple(_json(row["Matching key JSON"])): row for row in _rows(book["Findings"])}
        assert rows[("PRECISION", "001")]["Delta text"].value == "+0.023456789012345678900"
        assert rows[("PRECISION", "001")]["File A amount text"].value == (
            "12345678901234567890.123456789012345678900"
        )
        source = _rows(book["Source evidence"])
        zero = next(row for row in source if _json(row["Original key JSON"])[0] == "ZERO")
        small = next(row for row in source if _json(row["Original key JSON"])[0] == "SMALL")
        assert zero["Original amount text"].value == "-0.000"
        assert small["Original amount text"].value == "0." + "0" * 1000 + "12300"
        assert (
            zero["Original amount text"].data_type == small["Original amount text"].data_type == "s"
        )


def test_workbook_formatting_is_restrained_tabular_and_exact_text_limitations_are_explicit():
    report = _snapshot()
    report = replace(report, review_session=ReviewSession.unreviewed(report.binding))
    with _book(export_report_xlsx(report)) as book:
        assert [cell.value for cell in book["Configuration"][1]] == ["Field", "Value"]
        for name in ("Findings", "Source evidence", "Analyst review"):
            sheet = book[name]
            assert sheet.freeze_panes == ("A2" if name == "Analyst review" else "B2")
            assert sheet.auto_filter.ref is not None
            assert sheet.auto_filter.ref.endswith(str(sheet.max_row))
            assert sheet["A1"].font.bold is True
            assert sheet.column_dimensions["A"].width > 8
        content = " ".join(str(cell.value) for sheet in book for row in sheet for cell in row)
        assert "exact decimal text" in content.lower()
        assert "arithmetic" in content.lower() and "sorting" in content.lower()
        assert "source" in content.lower() and "csv" in content.lower()


@pytest.mark.parametrize("escaped", (False, True), ids=("ASCII", "JSON-escaped-Unicode"))
def test_real_excel_text_capacity_boundary_is_accepted_without_truncation(escaped):
    text = "\u00e9" * 5460 + "x" * 5 if escaped else "x" * 32765
    assert len(json.dumps(text, ensure_ascii=True)) == 32767
    report = _snapshot((), label_a=text)
    with _book(export_report_xlsx(report)) as book:
        cells = [
            cell
            for row in book["Configuration"]
            for cell in row
            if isinstance(cell.value, str) and len(cell.value) == 32767
        ]
        assert len(cells) == 1 and _json(cells[0]) == text


@pytest.mark.parametrize("escaped", (False, True), ids=("ASCII", "JSON-escaped-Unicode"))
def test_encoded_cell_overflow_is_rejected_before_workbook_allocation(monkeypatch, escaped):
    text = "\u00e9" * 5460 + "x" * 6 if escaped else "x" * 32766
    report = _snapshot((), label_a=text)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError, match="(?i)(cell|text|length)"):
        export_report_xlsx(report)


@pytest.mark.parametrize(
    "constant,value",
    (
        ("MAX_WORKSHEET_ROWS", 2),
        ("MAX_WORKSHEET_COLUMNS", 5),
        ("MAX_REPORT_ROWS", 1),
        ("MAX_REPORT_CELLS", 1),
        ("MAX_TOTAL_TEXT_BYTES", 1),
    ),
)
def test_sheet_and_aggregate_budget_overflows_are_preflighted(monkeypatch, constant, value):
    report = _snapshot()
    monkeypatch.setattr(workbook_export, constant, value)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError):
        export_report_xlsx(report)


def _direct_large_ordinal_or_decimal(*, ordinal=2, amount="1"):
    original = SourceRecord(
        Source.A, ordinal, ("001",), Decimal(amount), {"id": "001", "raw": amount}
    )
    result = reconcile((original,), ())
    binding = ReviewBinding(result, "0" * 64, (("001",),))
    return ReportSnapshot(
        binding,
        ReportSource(Source.A, "A.csv", "csv", None, "0" * 64, 1),
        ReportSource(Source.B, "B.csv", "csv", None, "1" * 64, 0),
        (("id", "ref"),),
        "amount",
        "gross",
    )


def test_maximum_exact_numeric_source_ordinal_is_preserved():
    report = _direct_large_ordinal_or_decimal(ordinal=999_999_999_999_999)
    with _book(export_report_xlsx(report)) as book:
        ordinal = _rows(book["Source evidence"])[0]["Source row"]
        assert ordinal.value == 999_999_999_999_999 and ordinal.data_type == "n"


def test_numeric_ordinal_overflow_is_rejected_before_workbook_allocation(monkeypatch):
    report = _direct_large_ordinal_or_decimal(ordinal=1_000_000_000_000_000)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError, match="(?i)(integer|ordinal|numeric|exact)"):
        export_report_xlsx(report)


@pytest.mark.parametrize("amount", ("1E+1000000", "1E-1000000", "0E-1000000"))
def test_pathological_decimal_expansion_is_rejected_before_workbook_allocation(monkeypatch, amount):
    # Direct domain construction avoids Stage 1's caller-byte fingerprint JSON,
    # which is deliberately outside the bounded workbook renderer's contract.
    report = _direct_large_ordinal_or_decimal(amount=amount)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError, match="(?i)(decimal|exponent|expansion|text)"):
        export_report_xlsx(report)


@pytest.mark.parametrize("constant", ("MAX_ARTIFACT_BYTES", "MAX_XML_BYTES"))
def test_serialized_artifact_and_xml_budgets_fail_without_returning_partial_bytes(
    monkeypatch, constant
):
    monkeypatch.setattr(workbook_export, constant, 1024)
    report = _snapshot()
    result = None
    with pytest.raises(WorkbookExportError):
        result = export_report_xlsx(report)
    assert result is None


@pytest.mark.parametrize(
    "corruption", ("source-count", "key-arity", "stored-total", "review", "categories")
)
def test_invalid_snapshots_are_rejected_without_mutating_or_repairing_them(monkeypatch, corruption):
    report = _snapshot()
    if corruption == "source-count":
        object.__setattr__(report, "source_a", replace(report.source_a, record_count=99))
    elif corruption == "key-arity":
        object.__setattr__(report, "key_pairs", (("id", "ref"),))
    elif corruption == "stored-total":
        object.__setattr__(report.result, "total_a", Decimal("999"))
    elif corruption == "review":
        other = _snapshot((("OTHER", ("3",), ("2",)),))
        object.__setattr__(report, "review_session", ReviewSession.unreviewed(other.binding))
    else:
        modified = replace(report.categories[0], count=99)
        object.__setattr__(report, "categories", (modified, *report.categories[1:]))
    original = (
        report.categories,
        report.result.findings,
        report.source_a,
        report.review_session,
        report.key_pairs,
        report.result.total_a,
    )
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError):
        export_report_xlsx(report)
    assert (
        report.categories,
        report.result.findings,
        report.source_a,
        report.review_session,
        report.key_pairs,
        report.result.total_a,
    ) == original
    assert report.categories is original[0] and report.result.findings is original[1]


@pytest.mark.parametrize("field,value", (("total_a", "8.0"), ("net_difference", "-0.00")))
def test_numerically_equal_but_differently_scaled_or_signed_cached_totals_are_rejected(
    monkeypatch,
    field,
    value,
):
    report = _snapshot()
    original = report.categories[0]
    changed = replace(original, **{field: Decimal(value)})
    assert getattr(changed, field) == getattr(original, field)
    assert getattr(changed, field).as_tuple() != getattr(original, field).as_tuple()
    corrupted_categories = (changed, *report.categories[1:])
    object.__setattr__(report, "categories", corrupted_categories)
    _forbid_workbook(monkeypatch)
    with pytest.raises(WorkbookExportError, match="cached category"):
        export_report_xlsx(report)
    assert report.categories is corrupted_categories
    assert getattr(report.categories[0], field).as_tuple() == Decimal(value).as_tuple()


def test_export_is_logically_deterministic_and_preserves_snapshot_and_all_existing_outputs():
    import test_reviewed_export as legacy

    for name in ("plain_unique", "comparisons", "correspondence", "mixed", "zero"):
        result = legacy._baseline_result(name)
        report = build_report(
            result,
            data_a=b"complete input A",
            data_b=b"complete input B",
            mapping=ColumnMapping(
                (("id1", "id1"),), "amount", "amount", comparison_fields=result.comparison_fields
            ),
            label_a="A.csv",
            label_b="B.csv",
            format_a="csv",
            format_b="csv",
        )
        session = ReviewSession.unreviewed(report.binding)
        report = replace(report, review_session=session)
        csv_before = export_exceptions_csv(result)
        html_before = export_report_html(report)
        reviewed_before = export_reviewed_exceptions_csv(report.binding, session)
        session_before = export_review_session(session)
        profile_before = export_mapping_profile(
            ColumnMapping(
                report.key_pairs,
                report.amount_a,
                report.amount_b,
                comparison_fields=result.comparison_fields,
            ),
            amount_tolerance=result.amount_tolerance,
            reconciliation_mode=result.mode,
            key_normalization=result.key_normalization,
        )
        originals = (report.categories, report.result.findings, session.reviews)
        first, second = export_report_xlsx(report), export_report_xlsx(report)
        with _book(first) as a, _book(second) as b:
            assert _logical(a) == _logical(b)
        assert export_exceptions_csv(result) == csv_before
        assert hashlib.sha256(csv_before).hexdigest() == legacy.ORIGINAL_BYTE_DIGESTS[name]
        assert export_report_html(report) == html_before
        assert export_reviewed_exceptions_csv(report.binding, session) == reviewed_before
        assert export_review_session(session) == session_before
        assert (
            export_mapping_profile(
                ColumnMapping(
                    report.key_pairs,
                    report.amount_a,
                    report.amount_b,
                    comparison_fields=result.comparison_fields,
                ),
                amount_tolerance=result.amount_tolerance,
                reconciliation_mode=result.mode,
                key_normalization=result.key_normalization,
            )
            == profile_before
        )
        assert report.categories is originals[0]
        assert report.result.findings is originals[1] and session.reviews is originals[2]


def test_export_never_reprocesses_sources_searches_matches_or_rebinds_result(monkeypatch):
    report = _snapshot(mode=ReconciliationMode.BOUNDED_ONE_TO_MANY)
    session = ReviewSession.unreviewed(report.binding)
    report = replace(report, review_session=session)
    targets = {
        id(function)
        for module, names in (
            (engine, ("reconcile",)),
            (ingestion, ("ingest_csv", "inspect_csv_columns")),
            (xlsx_input, ("ingest_xlsx", "inspect_xlsx_columns", "inspect_xlsx_sheets")),
            (normalization, ("normalize_key", "find_normalization_collisions")),
            (subset_matching, ("analyze_bounded_one_to_many",)),
            (reporting, ("build_report",)),
            (review_domain, ("bind_review_result",)),
            (
                discovery,
                (
                    "discover_csv",
                    "discover_xlsx",
                    "profile_csv",
                    "profile_xlsx",
                    "suggest_key_mappings",
                    "suggest_amount_mappings",
                    "compare_key_mapping",
                    "compare_amount_columns",
                    "find_possible_key_differences",
                ),
            ),
        )
        for function in (getattr(module, name) for name in names)
    }

    def forbidden(*args, **kwargs):
        pytest.fail("Workbook export reprocessed inputs, recomputed a result, or rebound the run")

    patched = []
    for module_name, module in tuple(sys.modules.items()):
        if module_name == "tallydiff" or module_name.startswith("tallydiff."):
            for name, value in tuple(vars(module).items()):
                if id(value) in targets:
                    monkeypatch.setattr(module, name, forbidden)
                    patched.append((module_name, name))
    assert ("tallydiff", "reconcile") in patched
    assert ("tallydiff.review", "bind_review_result") in patched
    with _book(export_report_xlsx(report)) as book:
        assert len(_rows(book["Findings"])) == 7
        assert len(_rows(book["Source evidence"])) == 13
        assert len(_rows(book["Analyst review"])) == 5
