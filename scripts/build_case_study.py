"""Build the self-contained split-payment example with TallyDiff's public API."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import tallydiff as td

ARCHIVE = "split-payment-example.zip"
NOTE = "Confirm receipts PM-71 and PM-73 with Treasury."
GUIDE = """TallyDiff  |  A split payment at month-end

Extract the entire ZIP into a new folder. All records are synthetic.

Start with the result

Open report.html in your browser. Both files total 415.50. Why does invoice
INV-4101 still need attention? In report.xlsx, open Source evidence and
compare the 325.00 due with receipts PM-71 (125.00) and PM-73 (200.00).
The amounts agree. Treasury still needs to confirm the payment references.

See Analyst review in the workbook or open reviewed.csv for the saved note.

Reopen the work in TallyDiff

1. In Files, upload invoices.csv as File A and payments.csv as File B.
   Use these two extracted files unchanged. Choose Continue to mapping.
2. Open Reuse a mapping profile, upload mapping.json and choose Apply profile.
3. Continue to Run. Check Bounded one-to-many and an amount tolerance of 0.
   Choose Run reconciliation.
4. In Results, open Save or resume a review, then Resume a saved review.
   Upload review.json and choose Apply review session.
5. Choose Inspect exceptions and select INV-4101. Check Needs follow-up
   and the note about PM-71 and PM-73.

The mapping JSON sets up the comparison. The review JSON restores the note
and disposition. If a review fails to load, start again using fresh copies
of the two CSVs from this ZIP. Resaving a CSV can change its bytes.
"""


def example_files() -> dict[str, bytes]:
    """Use only these synthetic rows, independent of local data and checkout line endings."""
    invoices = b"Invoice,Amount due\r\nINV-4101,325.00\r\nINV-4102,90.50\r\n"
    payments = (
        b"Receipt,Invoice ref,Amount paid\r\n"
        b"PM-71,INV-4101,125.00\r\nPM-72,INV-4102,90.50\r\nPM-73,INV-4101,200.00\r\n"
    )
    mapping = td.ColumnMapping((("Invoice", "Invoice ref"),), "Amount due", "Amount paid")
    mode = td.ReconciliationMode.BOUNDED_ONE_TO_MANY
    left = td.ingest_csv(
        invoices.decode(),
        source=td.Source.A,
        key_columns=mapping.keys_a,
        amount_column=mapping.amount_a,
    )
    right = td.ingest_csv(
        payments.decode(),
        source=td.Source.B,
        key_columns=mapping.keys_b,
        amount_column=mapping.amount_b,
    )
    result = td.reconcile(left, right, mode=mode)
    inputs = dict(data_a=invoices, data_b=payments, mapping=mapping, format_a="csv", format_b="csv")
    binding = td.bind_review_result(result, **inputs)
    review = td.ReviewSession.unreviewed(binding).with_review(
        td.FindingReview(("INV-4101",), td.ReviewDisposition.NEEDS_FOLLOW_UP, NOTE)
    )
    report = td.build_report(
        result, **inputs, label_a="invoices.csv", label_b="payments.csv", review_session=review
    )
    return {
        "Read me first.txt": GUIDE.replace("\n", "\r\n").encode(),
        "invoices.csv": invoices,
        "payments.csv": payments,
        "mapping.json": td.export_mapping_profile(mapping, reconciliation_mode=mode),
        "review.json": td.export_review_session(review),
        "reviewed.csv": td.export_reviewed_exceptions_csv(binding, review),
        "report.html": td.export_report_html(report),
        "report.xlsx": td.export_report_xlsx(report),
    }


def main() -> None:
    files = example_files()
    output = Path("dist") / ARCHIVE
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    print(output)


if __name__ == "__main__":
    main()
