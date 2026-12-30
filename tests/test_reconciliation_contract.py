"""Public API examples for the reconciliation contract in docs/reconciliation.md."""

import csv
from decimal import Decimal
from io import StringIO

import pytest

from tallydiff import (
    ColumnMapping,
    ComparisonFieldMapping,
    KeyNormalizationConfig,
    KeyNormalizationRules,
    NormalizationCollisionError,
    ReconciliationMode,
    ReportError,
    ReviewSessionError,
    Source,
    bind_review_result,
    build_report,
    export_exceptions_csv,
    ingest_csv,
    ingest_xlsx,
    reconcile,
)

LEDGER = """Branch,Invoice,Posted,Team
NORTH,00-101,100.00,Cards
NORTH,00-102,100.00,Cards
NORTH,00-103,(20.00),Returns
NORTH,00-104,30.00,Desk
NORTH,00-105,25.00,Cash
NORTH,00-105,-25.00,Cash
NORTH,00-106,5.00,Counter
NORTH,00-106,3.00,Counter
NORTH,00-106,3.00,Warehouse
"""

RULES = KeyNormalizationConfig(
    (
        KeyNormalizationRules(casefold=True),
        KeyNormalizationRules(remove_punctuation=True, strip_leading_zeros=True),
    )
)
TEAMS = (ComparisonFieldMapping("Team", "Department"),)


def _inputs(xlsx_bytes, *, second_receipt=101):
    ledger = ingest_csv(
        LEDGER,
        source=Source.A,
        key_columns=("Branch", "Invoice"),
        amount_column="Posted",
        comparison_columns=("Team",),
    )
    receipts = xlsx_bytes(
        {
            "Receipts": [
                ["Office", "Reference", "Paid", "Department"],
                ["north", 101, 60, "Cards"],
                ["north", 102, 60, "Cards"],
                ["north", second_receipt, 40, "Cards"],
                ["north", 102, 40, "Cards"],
                ["north", 102, -0.01, "Cards"],
                ["north", 103, -20.01, "returns"],
                ["north", 104, 30.01, "Desk"],
                ["north", 106, 8, "Counter"],
                ["north", 107, 3.01, "Cash"],
            ],
        }
    )
    payments = ingest_xlsx(
        receipts,
        source=Source.B,
        worksheet="Receipts",
        key_columns=("Office", "Reference"),
        amount_column="Paid",
        comparison_columns=("Department",),
    )
    return ledger, payments


def _settle(inputs, mode):
    return reconcile(
        *inputs,
        mode=mode,
        key_normalization=RULES,
        amount_tolerance=Decimal("0.01"),
        comparison_fields=TEAMS,
    )


@pytest.mark.parametrize(
    "mode, categories, review, accepted, net_accepted",
    [
        (
            ReconciliationMode.UNIQUE,
            (
                "duplicate_ambiguous",
                "duplicate_ambiguous",
                "within_tolerance",
                "within_tolerance",
                "duplicate_ambiguous",
                "duplicate_ambiguous",
                "b_only",
            ),
            ("101", "102", "103", "105", "106", "107"),
            ("104",),
            "-0.01",
        ),
        (
            ReconciliationMode.GROUPED_BY_KEY,
            (
                "exact_match",
                "within_tolerance",
                "within_tolerance",
                "within_tolerance",
                "a_only",
                "amount_mismatch",
                "b_only",
            ),
            ("103", "105", "106", "107"),
            ("102", "104"),
            "0.00",
        ),
        (
            ReconciliationMode.BOUNDED_ONE_TO_MANY,
            (
                "exact_match",
                "amount_mismatch",
                "within_tolerance",
                "within_tolerance",
                "duplicate_ambiguous",
                "duplicate_ambiguous",
                "b_only",
            ),
            ("101", "102", "103", "105", "106", "107"),
            ("104",),
            "-0.01",
        ),
    ],
)
def test_equal_totals_explain_different_review_queues(
    xlsx_bytes, mode, categories, review, accepted, net_accepted
):
    result = _settle(_inputs(xlsx_bytes), mode)
    assert result.total_a == result.total_b == Decimal("221.00")
    assert result.control_difference == 0
    assert tuple(f.key for f in result.findings) == tuple(
        ("north", invoice) for invoice in ("101", "102", "103", "104", "105", "106", "107")
    )
    assert tuple(f.category.value for f in result.findings) == categories
    assert tuple(f.delta for f in result.findings) == (
        0,
        Decimal("0.01"),
        Decimal("0.01"),
        Decimal("-0.01"),
        0,
        Decimal("3"),
        Decimal("-3.01"),
    )
    assert tuple(f.key[1] for f in result.exceptions) == review
    assert tuple(f.key[1] for f in result.tolerated_findings) == accepted
    assert result.tolerated_delta_total == Decimal(net_accepted)

    # The exported review population includes a zero-net credit pair on just one side.
    rows = list(csv.DictReader(StringIO(export_exceptions_csv(result).decode("utf-8"))))
    assert [row["Matching key"] for row in rows] == [f"north / {invoice}" for invoice in review]
    credit = rows[review.index("105")]
    assert credit["File A amount"] == "0.00" and credit["File B amount"] == ""
    assert credit["File A records"] == "6; 7" and credit["File B records"] == ""
    assert rows[review.index("103")]["Comparison 1 status"] == "mismatch"


def test_bounded_analysis_keeps_the_credit_and_both_physical_alternatives(xlsx_bytes):
    result = _settle(_inputs(xlsx_bytes), ReconciliationMode.BOUNDED_ONE_TO_MANY)
    assert [f.key[1] for f in result.inferred_correspondence_findings] == ["101", "102"]
    full, partial, _, _, missing, rivals, _ = result.findings
    assert full.rows_a[0].key == ("NORTH", "00-101")
    assert [row.source_row for row in full.inferred_solution.rows_b] == [2, 4]
    assert [row.source_row for row in partial.inferred_solution.rows_b] == [3, 5]
    (credit,) = partial.correspondence_analysis.unassigned_rows_b
    assert (credit.source_row, credit.amount) == (6, Decimal("-0.01"))
    assert missing.correspondence_analysis.reason.value == "missing_opposite_side"
    assert rivals.inferred_solution is None
    assert rivals.correspondence_status.value == "ambiguous"
    assert rivals.field_comparisons[0].status.value == "not_comparable"
    assert [
        [row.source_row for row in choice.rows_a]
        for choice in rivals.correspondence_analysis.ambiguity_witnesses
    ] == [[8, 9], [8, 10]]


@pytest.mark.parametrize("mode", list(ReconciliationMode))
def test_changing_one_numeric_reference_to_padded_text_blocks_the_entire_batch(xlsx_bytes, mode):
    with pytest.raises(NormalizationCollisionError) as failure:
        _settle(_inputs(xlsx_bytes, second_receipt="0101"), mode)
    assert not failure.value.collisions_a
    (collision,) = failure.value.collisions_b
    assert collision.normalized_key == ("north", "101")
    assert {
        item.original_key: tuple(row.source_row for row in item.records)
        for item in collision.originals
    } == {("north", "101"): (2,), ("north", "0101"): (4,)}


@pytest.mark.parametrize("mode", list(ReconciliationMode))
def test_different_key_widths_compare_as_distinct_but_cannot_share_a_mapping(mode):
    data_a = b"Invoice,Due\n101,10.00\n"
    data_b = b"Ref,Branch,Paid\n101,North,10.00\n"
    left = ingest_csv(
        data_a.decode(), source=Source.A, key_columns=("Invoice",), amount_column="Due"
    )
    right = ingest_csv(
        data_b.decode(), source=Source.B, key_columns=("Ref", "Branch"), amount_column="Paid"
    )

    result = reconcile(left, right, mode=mode, key_normalization=None)
    assert [(f.key, f.category.value) for f in result.findings] == [
        (("101",), "a_only"),
        (("101", "North"), "b_only"),
    ]
    rows = csv.DictReader(StringIO(export_exceptions_csv(result).decode("utf-8")))
    assert [row["Matching key"] for row in rows] == ["101", "101 / North"]

    inputs = dict(
        data_a=data_a,
        data_b=data_b,
        mapping=ColumnMapping((("Invoice", "Ref"),), "Due", "Paid"),
        format_a="csv",
        format_b="csv",
    )
    with pytest.raises(ReviewSessionError, match="inconsistent key arity"):
        bind_review_result(result, **inputs)
    with pytest.raises(ReportError, match="inconsistent key arity"):
        build_report(result, **inputs, label_a="invoices.csv", label_b="receipts.csv")

    all_off = KeyNormalizationConfig((KeyNormalizationRules(),))
    with pytest.raises(ValueError, match="File B source row 2: configuration length.*key length"):
        reconcile(left, right, mode=mode, key_normalization=all_off)
