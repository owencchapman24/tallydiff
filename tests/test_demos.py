"""Exercise the walkthroughs in docs/demo.md with the shipped CSV files."""

from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
from test_app import ROOT, _exception_table, _uploaded_app
from test_app_comparisons import _comparisons
from test_app_review import _save_note, _select, _widget
from test_app_review_persistence import _apply, _prepare
from test_app_review_persistence import downloads as downloads

from tallydiff import (
    CorrespondenceStatus,
    FindingCategory,
    ReconciliationMode,
    ReconciliationResult,
    ReviewDisposition,
)


def _mapped_demo(file_a, file_b, *, keys, amounts) -> AppTest:
    samples = ROOT / "sample_data"
    app = _uploaded_app(
        (samples / file_a).read_bytes(),
        (samples / file_b).read_bytes(),
        name_a=file_a,
        name_b=file_b,
    )
    for side, key, amount in zip(("a", "b"), keys, amounts, strict=True):
        app.selectbox(key=f"map_key_{side}_0").set_value(key)
        app.selectbox(key=f"map_amount_{side}").set_value(amount)
    app.run()
    assert not app.exception
    return app


def _run(app: AppTest, *, total: str) -> ReconciliationResult:
    assert not app.button(key="run").disabled
    app.button(key="run").click().run()
    assert not app.exception and not app.error
    result = app.session_state["completed"][1]
    assert result.total_a == result.total_b == Decimal(total)
    assert result.control_difference == 0
    return result


def test_ledger_demo_reveals_a_cost_center_difference_without_changing_amounts(downloads):
    app = _mapped_demo(
        "ledger.csv",
        "statement.csv",
        keys=("Entry ID", "Posting ref"),
        amounts=("Posted amount", "Amount"),
    )
    original = _run(app, total="485.00")
    assert len(original.findings) == 3
    assert all(f.category is FindingCategory.EXACT_MATCH for f in original.findings)
    assert not original.exceptions
    assert _exception_table(app) is None

    app.button(key="review_prepare_xlsx").click().run()
    assert not app.exception and not app.error
    book = load_workbook(BytesIO(downloads["Download XLSX"]["data"]))
    try:
        assert book["Findings"].max_row == 4  # Header and three matched entries.
        assert book["Source evidence"].max_row == 7
    finally:
        book.close()
    app.button(key="review_prepare_html").click().run()
    assert not app.exception and not app.error
    summary = downloads["Download HTML"]["data"]
    assert all(entry in summary for entry in (b"TX-201", b"TX-202", b"TX-203", b"-24.75"))

    _comparisons(app, ("Cost center", "Department"))
    assert "completed" not in app.session_state
    compared = _run(app, total="485.00")
    assert len(compared.findings) == 3
    assert all(f.category is FindingCategory.EXACT_MATCH for f in compared.findings)
    (exception,) = compared.exceptions
    assert exception.key == ("TX-202",)
    assert exception.amount_a == exception.amount_b == Decimal("149.25")
    (difference,) = exception.secondary_mismatches
    assert difference.values_a == ("Sales",)
    assert difference.values_b == ("Support",)
    assert _exception_table(app).value["Matching key"].tolist() == ["TX-202"]


def _invoice_demo() -> AppTest:
    return _mapped_demo(
        "invoices.csv",
        "payments.csv",
        keys=("Invoice", "Invoice ref"),
        amounts=("Amount due", "Amount paid"),
    )


def test_split_payment_demo_preserves_the_review_across_sessions(downloads):
    app = _invoice_demo()
    unique = _run(app, total="415.50")
    (duplicate,) = unique.exceptions
    assert duplicate.key == ("INV-4101",)
    assert duplicate.category is FindingCategory.DUPLICATE_AMBIGUOUS

    mode = ReconciliationMode.BOUNDED_ONE_TO_MANY
    app.radio(key="reconciliation_mode").set_value(mode).run()
    result = _run(app, total="415.50")
    assert len(result.findings) == 2
    assert all(f.category is FindingCategory.EXACT_MATCH for f in result.findings)
    (split,) = result.exceptions
    assert split.key == ("INV-4101",)
    assert split.correspondence_status is CorrespondenceStatus.UNIQUE_EXACT
    assert split.inferred_solution.amount == Decimal("325.00")
    receipts = split.inferred_solution.rows_b
    assert [(row.source_row, row.raw_fields["Receipt"], row.amount) for row in receipts] == [
        (2, "PM-71", Decimal("125.00")),
        (4, "PM-73", Decimal("200.00")),
    ]
    _select(app)
    disposition = ReviewDisposition.NEEDS_FOLLOW_UP
    _widget(app, "Analyst disposition").set_value(disposition).run()
    note = "Confirm receipts PM-71 and PM-73 with Treasury."
    _save_note(app, note)
    _prepare(app)
    saved = downloads["Download review session"]["data"]

    fresh = _invoice_demo()
    fresh.radio(key="reconciliation_mode").set_value(mode).run()
    assert _run(fresh, total="415.50") == result
    _apply(fresh, saved)
    _select(fresh)
    assert _widget(fresh, "Analyst disposition").value is disposition
    assert _widget(fresh, "Analyst note").value == note
    assert fresh.session_state["completed"][1] == result
