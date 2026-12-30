# Proposed v1.0 reconciliation contract

TallyDiff explains **File A minus File B**. Each matching key gets one
finding with a financial category and a separate flag for required review.

## What enters a run

Select one table per file, ordered key pairs and one amount column per side.
Discovery suggestions require explicit adoption. [File ingestion](reference.md#supported-inputs)
trims text keys and reads XLSX cell values. Numeric `101` displayed as
`00101` gives key `101`. Invalid required values and selected XLSX formulas
or errors block the run.

For a supported run, use the same number of key components in the same
order on every row of both files. The app enforces this by pairing columns.
In Python, `reconcile` with `key_normalization=None` treats `("101",)` and
`("101", "North")` as distinct keys. The plain exception CSV can show both,
but a review session or an HTML or Excel report requires a single shared
mapping. An [explicit normalization configuration](python-api.md#reconciliation-kernel)
checks every key against its rule count even when all rules are off.

Key normalization defaults to off. Each key pair uses the same rules on both
sides. TallyDiff applies enabled rules once, starting with Unicode case folding,
then collapsing whitespace, removing Unicode punctuation and stripping leading
zeros from ASCII digit strings. An all-zero string keeps one zero.

A blank key component blocks the run. So do distinct full keys in one file
that converge after normalization. Repeated identical keys are duplicates.
Keys from opposite files can converge safely.

## How a group is classified

Every record contributes exactly once. Findings sort by key and retain the
original evidence in source order. Logical CSV records and worksheet rows
include the header at 1.

One row per side gives **Exact match** for equal amounts, **Within tolerance**
for a nonzero absolute difference up to the inclusive limit, and **Amount
mismatch** above it. Arithmetic uses exact decimals without rounding.
Tolerance must be finite and nonnegative. It defaults to zero.
A lone row gives **File A only** or **File B only**, even at zero.

| When either side has multiple rows | Rule |
| --- | --- |
| **Unique records** (default) | **Duplicate / ambiguous** even if totals agree or one side is absent. |
| **Group by matching key** | Check presence first, then compare the two totals using the same tolerance rule. Rows remain unpaired. |
| **Bounded one-to-many** | Search only when one side has a single row. A unique exact subset of at least two opposite rows gives **Exact match** if it uses every row, or **Amount mismatch** if any remain. All unresolved groups stay **Duplicate / ambiguous**. |

The bounded policy `exact_unique_v1` tests nonempty subsets in either
direction. Equal-valued rows are separate choices. A single row can compete
with a split but cannot establish one. Two solutions establish ambiguity.
Secondary fields and tolerance never choose a subset.

TallyDiff skips keys with more than 12 candidates at no cost. Each eligible
search reserves `2^n − 1` subsets for `n` candidates in key order, even if it
stops early. When a reservation would exceed the run budget of 1,000,000
subsets, TallyDiff skips that key and all later eligible searches.

## Which findings need review

Review every missing side, amount mismatch, unresolved duplicate, inferred
split and secondary mismatch. Secondary comparisons use exact evidence
strings. Grouped mode compares each field's distinct values independently
when both sides are present. Other modes compare only one-row pairs.
All other groups retain evidence marked `not_comparable`.

Only **Within tolerance** findings that need no review count as accepted
variance. Each delta is the signed difference between the two group totals.

```text
File A total − File B total = sum of all finding deltas
                            = sum of exception deltas + net accepted variance
```

Filters, notes and analyst decisions leave these numbers and the exception
list unchanged. Agreement alone cannot establish which file is correct.

## A settlement that balances three ways

Both files total **221.00**. The CSV ledger lists branch `NORTH` and invoice
`00-101`. The workbook uses `north` and numeric `101`. Fold case for the branch,
remove punctuation and leading zeros for the invoice, compare team names
and set tolerance to **0.01**. Bold outcomes require review.

| Invoice | File A | File B | Delta | Unique | Grouped | Bounded |
| --- | ---: | ---: | ---: | --- | --- | --- |
| 101 | 100 | 60 + 40 | 0 | **Duplicate** | Exact | **Exact split** |
| 102 | 100 | 60 + 40 − 0.01 | +0.01 | **Duplicate** | Within tolerance | **Mismatch** |
| 103 | −20 | −20.01 | +0.01 | **Within tolerance** | **Within tolerance** | **Within tolerance** |
| 104 | 30 | 30.01 | −0.01 | Within tolerance | Within tolerance | Within tolerance |
| 105 | 25 − 25 | Absent | 0 | **Duplicate** | **A only** | **Duplicate** |
| 106 | 5 + 3 + 3 | 8 | +3.00 | **Duplicate** | **Mismatch** | **Ambiguous** |
| 107 | Absent | 3.01 | −3.01 | **B only** | **B only** | **B only** |

Invoice 102 leaves a one-cent credit outside the exact split. Invoice 103
has different team values, `Returns` and `returns`. For invoice 106, either
three-unit row could complete the payment. Matching team names cannot break
that tie.

Unique and bounded modes each yield **six** review items and **−0.01** net
accepted variance. Grouped mode yields **four** review items and two accepted
differences that cancel. In the collision variant, changing one of the two
numeric references for invoice 101 to text `0101` blocks all three modes.

Run the [executable examples](../tests/test_reconciliation_contract.py)
with `uv run --locked pytest tests/test_reconciliation_contract.py`.
