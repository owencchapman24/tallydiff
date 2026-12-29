"""Portable HTML is complete, exact, passive and reversible for included strings."""

import json
from dataclasses import replace
from decimal import Decimal, localcontext
from html.parser import HTMLParser

import pytest

from tallydiff import (
    ColumnMapping,
    ComparisonFieldMapping,
    FindingReview,
    KeyNormalizationConfig,
    KeyNormalizationRules,
    ReconciliationMode,
    ReviewDisposition,
    ReviewSession,
    Source,
    SourceRecord,
    export_exceptions_csv,
    export_review_session,
    export_reviewed_exceptions_csv,
    reconcile,
)
from tallydiff.html_report import export_report_html
from tallydiff.reporting import REPORT_FORMAT_VERSION, ReportSnapshot, build_report


class Document(HTMLParser):
    """Inspect actual HTML structure and decode text without a browser dependency."""

    def __init__(self, data):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.attributes = []
        self.tables = {}
        self.codes = []
        self.table = None
        self.row = None
        self.cell = None
        self.code = None
        self.feed(data.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)
        if tag == "table":
            self.table = dict(attrs)["id"]
            self.tables[self.table] = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag == "code":
            self.code = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        if self.code is not None:
            self.code.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.row.append("".join(self.cell))
            self.cell = None
        elif tag == "tr":
            self.tables[self.table].append(self.row)
            self.row = None
        elif tag == "table":
            self.table = None
        elif tag == "code":
            self.codes.append("".join(self.code))
            self.code = None

    def rows(self, table):
        return self.tables[table][1:]

    def measures(self, table="financial-controls"):
        return dict(self.rows(table))


def _report(
    specifications=(("MISMATCH", ("3.00",), ("2.00",)),),
    *,
    mode=ReconciliationMode.UNIQUE,
    tolerance="0",
    comparisons=(),
    value_a="A value",
    value_b="B value",
    key_normalization=None,
    label_a="File A.csv",
    label_b="File B.csv",
    format_a="csv",
    format_b="csv",
    worksheet_a=None,
    worksheet_b=None,
    key_columns=None,
):
    ledgers = []
    arity = (
        len(specifications[0][0])
        if specifications and isinstance(specifications[0][0], tuple)
        else 1
    )
    key_columns = key_columns or tuple((f"id{index}", f"id{index}") for index in range(arity))
    for source in Source:
        records = []
        for key, amounts_a, amounts_b in specifications:
            key = key if isinstance(key, tuple) else (key,)
            for amount in amounts_a if source is Source.A else amounts_b:
                raw = {
                    **{
                        pair[0 if source is Source.A else 1]: part
                        for pair, part in zip(key_columns, key, strict=True)
                    },
                    "amount": amount,
                    "secondary_a": value_a,
                    "secondary_b": value_b,
                    "unselected_private_field": "NOT INCLUDED IN THE HTML RAW DUMP",
                }
                for mapping in comparisons:
                    raw[mapping.file_a if source is Source.A else mapping.file_b] = (
                        value_a if source is Source.A else value_b
                    )
                records.append(SourceRecord(source, len(records) + 2, key, Decimal(amount), raw))
        ledgers.append(tuple(records))
    result = reconcile(
        *ledgers,
        mode=mode,
        amount_tolerance=Decimal(tolerance),
        comparison_fields=comparisons,
        key_normalization=key_normalization,
    )
    return build_report(
        result,
        data_a=b"exact input bytes A",
        data_b=b"exact input bytes B",
        mapping=ColumnMapping(key_columns, "amount", "amount", comparison_fields=comparisons),
        label_a=label_a,
        label_b=label_b,
        format_a=format_a,
        format_b=format_b,
        worksheet_a=worksheet_a,
        worksheet_b=worksheet_b,
    )


def test_html_controls_categories_and_complete_findings_have_independent_expected_values():
    report = _report(
        (
            ("A_ONLY", ("5.00",), ()),
            ("B_ONLY", (), ("1.00",)),
            ("CLEAN", ("2.00",), ("2.00",)),
            ("MISMATCH", ("3.00",), ("2.00",)),
            ("TOLERATED", ("4.00",), ("4.01",)),
        ),
        tolerance="0.01",
    )
    document = Document(export_report_html(report))
    measures = document.measures()
    assert measures == {
        "File A control total": "14.00",
        "File B control total": "9.01",
        "Control difference (A - B)": "+4.99",
        "Sum of all finding deltas (A - B)": "+4.99",
        "Complete finding count (key groups)": "5",
        "Review-required finding count": "3",
        "Accepted tolerance variance count": "1",
        "Net accepted variance (A - B)": "-0.01",
    }
    rows = document.rows("findings")
    assert [json.loads(row[0]) for row in rows] == [
        ["A_ONLY"],
        ["B_ONLY"],
        ["CLEAN"],
        ["MISMATCH"],
        ["TOLERATED"],
    ]
    assert rows[0][2:8] == ["Yes", "5.00", "Absent", "+5.00", "[2]", "[]"]
    assert rows[1][2:8] == ["Yes", "Absent", "1.00", "-1.00", "[]", "[2]"]
    assert rows[2][1:6] == ["Exact match", "No", "2.00", "2.00", "0.00"]
    assert rows[4][1:6] == ["Within tolerance", "No", "4.00", "4.01", "-0.01"]
    assert [row[:2] for row in document.rows("category-totals")] == [
        ["Exact match", "1"],
        ["Within tolerance", "1"],
        ["Amount mismatch", "1"],
        ["File A only", "1"],
        ["File B only", "1"],
        ["Duplicate / ambiguous", "0"],
    ]
    assert document.rows("category-totals")[2] == ["Amount mismatch", "1", "3.00", "2.00", "+1.00"]


@pytest.mark.parametrize("specifications", [(), (("CLEAN", ("10.1234",), ("10.1234",)),)])
def test_header_only_and_completely_clean_runs_still_have_complete_reports(specifications):
    report = _report(specifications)
    data = export_report_html(report)
    document = Document(data)
    assert document.measures()["Review-required finding count"] == "0"
    assert len(document.rows("category-totals")) == 6
    assert len(document.rows("findings")) == len(specifications)
    assert "No analyst review snapshot attached" in data.decode()
    assert "review-notes" not in document.tables


@pytest.mark.parametrize("mode", list(ReconciliationMode))
def test_all_modes_render_stored_categories_and_source_ordinals_without_pairing(mode):
    report = _report((("GROUP", ("1", "2"), ("3",)),), mode=mode)
    document = Document(export_report_html(report))
    row = document.rows("findings")[0]
    expected = "Duplicate / ambiguous" if mode is ReconciliationMode.UNIQUE else "Exact match"
    assert row[1] == expected
    assert row[6:] == ["[2,3]", "[2]"]
    assert row[2] == ("No" if mode is ReconciliationMode.GROUPED_BY_KEY else "Yes")
    if mode is ReconciliationMode.BOUNDED_ONE_TO_MANY:
        evidence = json.loads(document.rows("correspondence-evidence")[0][1])
        assert evidence["status"] == "unique_exact"
        assert evidence["anchor"]["source"] == "B"
        assert evidence["anchor"]["source_row"] == 2
        assert [row["source_row"] for row in evidence["accepted_solution"]["rows_a"]] == [2, 3]
        assert evidence["accepted_solution"]["amount"] == "3"
        assert evidence["search_complete"] is True
        assert evidence["planned_combinations"] == evidence["reserved_combinations"] == 3


def test_secondary_only_zero_delta_finding_retains_exact_values_and_not_financial_relabeling():
    comparisons = (ComparisonFieldMapping("secondary_a", "secondary_b"),)
    report = _report((("SECONDARY", ("10.00",), ("10.00",)),), comparisons=comparisons)
    document = Document(export_report_html(report))
    assert document.rows("findings")[0][1:6] == ["Exact match", "Yes", "10.00", "10.00", "0.00"]
    assert json.loads(document.rows("secondary-evidence")[0][1]) == [
        {
            "mapping": ["secondary_a", "secondary_b"],
            "values_a": ["A value"],
            "values_b": ["B value"],
            "status": "mismatch",
        }
    ]


@pytest.mark.parametrize(
    ("amounts_a", "amounts_b", "status", "reason"),
    [
        (("3",), ("1", "2", "4"), "unique_exact", None),
        (("3",), ("1", "2", "3"), "ambiguous", None),
        (("8",), ("1", "2"), "no_exact_subset", None),
        (("3",), ("3", "8"), "singleton_only", None),
        (("3",), ("1",) * 13, "bound_exceeded", "candidate_row_limit"),
        (("1", "2"), ("1", "2"), "not_eligible", "both_sides_multiple"),
    ],
)
def test_correspondence_details_preserve_status_counters_witnesses_and_residuals(
    amounts_a, amounts_b, status, reason
):
    report = _report((("KEY", amounts_a, amounts_b),), mode=ReconciliationMode.BOUNDED_ONE_TO_MANY)
    document = Document(export_report_html(report))
    analysis = report.result.findings[0].correspondence_analysis
    evidence = json.loads(document.rows("correspondence-evidence")[0][1])
    assert evidence["status"] == status
    assert evidence["reason"] == reason
    assert evidence["policy_id"] == "exact_unique_v1"
    assert evidence["planned_combinations"] == analysis.planned_combinations
    assert evidence["examined_combinations"] == analysis.examined_combinations
    assert evidence["reserved_combinations"] == analysis.reserved_combinations
    assert evidence["search_complete"] is analysis.search_complete
    assert len(evidence["ambiguity_witnesses"]) == len(analysis.ambiguity_witnesses)
    assert [row["source_row"] for row in evidence["unassigned_rows_a"]] == [
        row.source_row for row in analysis.unassigned_rows_a
    ]
    assert [row["source_row"] for row in evidence["unassigned_rows_b"]] == [
        row.source_row for row in analysis.unassigned_rows_b
    ]
    policy = json.loads(
        document.measures("configuration")["Bounded correspondence policy (null means disabled)"]
    )
    assert policy == {
        "policy_id": "exact_unique_v1",
        "max_candidate_rows": 12,
        "minimum_accepted_subset_rows": 2,
        "max_planned_combinations_per_run": 1_000_000,
        "max_ambiguity_witnesses": 2,
        "exact_amounts_only": True,
        "physical_row_uniqueness": True,
        "singleton_rivals_count": True,
    }


def test_opposing_tolerated_differences_cancel_without_disappearing():
    report = _report(
        (("A", ("10.00",), ("9.99",)), ("B", ("10.00",), ("10.01",))), tolerance="0.01"
    )
    document = Document(export_report_html(report))
    assert document.measures()["Control difference (A - B)"] == "0.00"
    assert document.measures()["Accepted tolerance variance count"] == "2"
    assert document.measures()["Net accepted variance (A - B)"] == "0.00"
    assert [row[5] for row in document.rows("findings")] == ["+0.01", "-0.01"]


def test_arbitrary_precision_scale_and_signed_zero_do_not_depend_on_decimal_context():
    report = _report(
        (
            ("PRECISION", ("0.123456789012345678900",), ("0.100000000000000000000",)),
            ("ZERO", ("-0.000",), ()),
        )
    )
    expected = export_report_html(report)
    with localcontext() as context:
        context.prec = 2
        assert export_report_html(report) == expected
    rows = Document(expected).rows("findings")
    assert rows[0][3:6] == [
        "0.123456789012345678900",
        "0.100000000000000000000",
        "+0.023456789012345678900",
    ]
    # The engine's finding total is positive zero; the original signed zero stays
    # on the retained source record. Rendering must describe the stored result.
    assert rows[1][3] == "0.000"
    assert format(report.result.findings[1].rows_a[0].amount, "f") == "-0.000"


def test_composite_labels_that_collide_remain_distinct_ordered_json_identities():
    report = _report(((("A", "B / C"), ("3",), ("2",)), (("A / B", "C"), ("4",), ("2",))))
    rows = Document(export_report_html(report)).rows("findings")
    assert [json.loads(row[0]) for row in rows] == [["A", "B / C"], ["A / B", "C"]]


@pytest.mark.parametrize(
    "text",
    [
        '<script src="https://evil.invalid/x">alert(1)</script>',
        '</code><style>@import "https://evil.invalid";</style><img src=x onerror=alert(1)>',
        '=HYPERLINK("https://evil.invalid","click")',
        "+00123",
        "-00123",
        "@SUM(1,2)",
        "#N/A",
        "caf\u00e9 e\u0301 \U0001f9fe\r\nline\rreturn\nnext\tcolumn\x00\x1f\x85\u2028",
        "quotes \" and ' and & and < and > and literal \\r\\n",
    ],
)
def test_untrusted_labels_keys_headers_comparisons_and_notes_round_trip_as_passive_json(text):
    comparisons = (ComparisonFieldMapping(text, "other"),)
    report = _report(
        ((text, ("1",), ("2",)),),
        label_a=text,
        label_b=text,
        key_columns=((text + " key", "id"),),
        comparisons=comparisons,
        value_a=text,
        value_b=text + " other",
        format_a="xlsx",
        worksheet_a=text,
    )
    session = ReviewSession(
        report.binding,
        (
            FindingReview(
                (text,),
                ReviewDisposition.REVIEW_COMPLETE,
                text.replace("\x00", "").replace("\x1f", "").replace("\x85", ""),
            ),
        ),
    )
    report = replace(report, review_session=session)
    data = export_report_html(report)
    document = Document(data)
    assert not (
        {"script", "img", "iframe", "a", "link", "object", "embed", "form"} & set(document.tags)
    )
    assert document.tags.count("style") == 1
    assert all(not name.startswith("on") for name, _ in document.attributes)
    assert all(
        name not in {"href", "src", "srcset", "action", "style"} for name, _ in document.attributes
    )
    assert json.loads(document.rows("source-manifest")[0][1]) == text
    assert json.loads(document.rows("source-manifest")[0][3]) == text
    assert json.loads(document.rows("findings")[0][0]) == [text]
    assert json.loads(
        document.measures("configuration")["Ordered key mappings [File A, File B]"]
    ) == [[text + " key", "id"]]
    assert json.loads(document.rows("secondary-evidence")[0][1])[0]["values_a"] == [text]
    assert json.loads(document.rows("review-notes")[0][2]) == session.reviews[0].note
    assert all(ord(character) < 128 for code in document.codes for character in code)
    assert not any(ord(character) < 32 and character not in "\n\t\r" for character in data.decode())


def test_optional_review_is_separate_and_does_not_hide_completed_exceptions_or_raw_notes():
    report = _report((("A", ("3",), ("2",)), ("B", ("5",), ("4",))))
    session = ReviewSession(
        report.binding,
        (
            FindingReview(("A",), ReviewDisposition.REVIEW_COMPLETE, "=1+2\r\nChecked caf\u00e9"),
            FindingReview(("B",), ReviewDisposition.NEEDS_FOLLOW_UP, "  follow-up\t "),
        ),
    )
    report = replace(report, review_session=session)
    data = export_report_html(report)
    document = Document(data)
    assert document.measures("review-progress") == {
        "Total review-required": "2",
        "Unreviewed": "0",
        "Needs follow-up": "1",
        "Review complete": "1",
        "Reviewed (follow-up or complete)": "2",
        "Open (unreviewed or follow-up)": "1",
    }
    assert [row[2] for row in document.rows("findings")] == ["Yes", "Yes"]
    assert [json.loads(row[2]) for row in document.rows("review-notes")] == [
        review.note for review in session.reviews
    ]
    assert "NOT INCLUDED IN THE HTML RAW DUMP" not in data.decode()
    assert "not a full raw-source archive" in data.decode()
    assert "does not establish accounting authority or approval" in data.decode()


def test_long_secondary_evidence_is_complete_without_spreadsheet_cell_truncation():
    value = "long evidence \r\n" + "x" * 40_000 + "\x00 END"
    report = _report(
        comparisons=(ComparisonFieldMapping("secondary_a", "secondary_b"),), value_a=value
    )
    document = Document(export_report_html(report))
    evidence = json.loads(document.rows("secondary-evidence")[0][1])
    assert evidence[0]["values_a"] == [value]


def test_configuration_manifest_and_exact_normalization_are_explicit():
    normalization = KeyNormalizationConfig((KeyNormalizationRules(casefold=True),))
    report = _report(
        (("KEY", ("3",), ("2",)),),
        key_normalization=normalization,
        format_b="xlsx",
        worksheet_b="Sheet <2>",
    )
    document = Document(export_report_html(report))
    manifest = document.rows("source-manifest")
    assert manifest[0][0] == "File A"
    assert json.loads(manifest[0][2]) == "csv"
    assert json.loads(manifest[0][3]) is None
    assert json.loads(manifest[1][3]) == "Sheet <2>"
    assert [row[5] for row in manifest] == ["1", "1"]
    assert json.loads(manifest[0][4]) == report.source_a.sha256
    assert json.loads(
        document.measures("configuration")["Key normalization (null means exact)"]
    ) == [
        {
            "casefold": True,
            "collapse_whitespace": False,
            "remove_punctuation": False,
            "strip_leading_zeros": False,
        }
    ]
    assert json.loads(document.rows("findings")[0][0]) == ["key"]


def test_repeated_renders_are_deterministic_without_processing_or_changing_legacy_artifacts(
    monkeypatch,
):
    report = _report((("A", ("3",), ("2",)), ("CLEAN", ("5",), ("5",))))
    session = ReviewSession.unreviewed(report.binding)
    report = replace(report, review_session=session)
    csv_before = export_exceptions_csv(report.result)
    reviewed_before = export_reviewed_exceptions_csv(report.binding, session)
    session_before = export_review_session(session)
    original_findings = report.result.findings

    def forbidden(*args, **kwargs):
        pytest.fail("HTML rendering repeated input processing or reconciliation")

    for module, names in (
        ("tallydiff.ingest", ("ingest_csv", "inspect_csv_columns")),
        ("tallydiff.xlsx", ("ingest_xlsx", "inspect_xlsx_columns", "inspect_xlsx_sheets")),
        ("tallydiff.engine", ("reconcile",)),
        ("tallydiff.normalization", ("normalize_key", "find_normalization_collisions")),
        ("tallydiff.subset_matching", ("analyze_bounded_one_to_many",)),
        ("tallydiff.discovery", ("discover_csv", "discover_xlsx")),
    ):
        for name in names:
            monkeypatch.setattr(module + "." + name, forbidden)
    data = export_report_html(report)
    assert data == export_report_html(report)
    assert data.startswith(b'<!doctype html>\n<html lang="en">')
    assert not data.startswith(b"\xef\xbb\xbf")
    assert f"Report format version {REPORT_FORMAT_VERSION}" in data.decode()
    assert "@media print" in data.decode()
    assert "table-header-group" in data.decode()
    assert report.result.findings is original_findings
    assert len(Document(data).rows("findings")) == 2
    assert export_exceptions_csv(report.result) == csv_before
    assert export_reviewed_exceptions_csv(report.binding, session) == reviewed_before
    assert export_review_session(session) == session_before


@pytest.mark.parametrize("value", [None, {}, (), "report", b"report"])
def test_renderer_requires_a_report_snapshot(value):
    with pytest.raises(TypeError, match="ReportSnapshot"):
        export_report_html(value)


def test_renderer_signature_and_return_type_are_explicit():
    import inspect

    signature = inspect.signature(export_report_html)
    assert list(signature.parameters) == ["report"]
    assert signature.parameters["report"].annotation is ReportSnapshot
    assert signature.return_annotation is bytes
