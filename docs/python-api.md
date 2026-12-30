# Python API contracts

Start with the [worked example](#from-csv-to-a-report), then see
[CSV ingestion](#csv-ingestion), [reconciliation](#reconciliation-kernel)
and [XLSX reporting](#xlsx-reporting) for details. The [user reference](reference.md) explains
the corresponding controls in the app.

Import the public reconciliation, ingestion, configuration, profile,
normalization, export and review interfaces from `tallydiff`. Import
discovery operations from `tallydiff.discovery`. Discovery adds no
root-level exports or compatibility aliases.

## From CSV to a report

Two exports list different amounts for invoice 001042. Run this example
with TallyDiff installed. It checks that the difference is **+45.00** and
creates the HTML and Excel reports in memory.

```python
from decimal import Decimal

from tallydiff import (
    ColumnMapping,
    Source,
    build_report,
    export_report_html,
    export_report_xlsx,
    ingest_csv,
    reconcile,
)

data_a = b"vendor,invoice,amount\nV001,001042,1250.00\n"
data_b = b"supplier,reference,gross\nV001,001042,1205.00\n"
mapping = ColumnMapping(
    key_pairs=(("vendor", "supplier"), ("invoice", "reference")),
    amount_a="amount",
    amount_b="gross",
)
records_a = ingest_csv(
    data_a.decode("utf-8-sig"),
    source=Source.A,
    key_columns=["vendor", "invoice"],
    amount_column=mapping.amount_a,
)
records_b = ingest_csv(
    data_b.decode("utf-8-sig"),
    source=Source.B,
    key_columns=["supplier", "reference"],
    amount_column=mapping.amount_b,
)
result = reconcile(records_a, records_b)
assert result.control_difference == Decimal("45.00")

snapshot = build_report(
    result,
    data_a=data_a,
    data_b=data_b,
    mapping=mapping,
    label_a="ledger.csv",
    label_b="export.csv",
    format_a="csv",
    format_b="csv",
)
html_bytes = export_report_html(snapshot)
workbook_bytes = export_report_xlsx(snapshot)
```

## Reporting foundation

`build_report` and `export_report_html` produce the HTML summary available
on **Results**. The HTML report has its own format version 1.

`build_report(result, *, data_a, data_b, mapping, label_a, label_b, format_a,
format_b, worksheet_a=None, worksheet_b=None, review_session=None)` uses the
existing review-binding validation over stored evidence. It never ingests,
normalizes, searches subsets, or reconciles again. The caller must supply
inputs from that same completed run. The digest alone cannot prove that
they correspond to the result, authenticate the sources or establish
accounting approval. Labels serve only for display. The builder hashes
uploaded bytes without retaining them.

The frozen, slotted `ReportSnapshot` retains the complete original result and
source-record identities, two `ReportSource` manifests, ordered key and amount
mappings, and `CategoryTotals` for every financial category, including zero-count
categories. Counts, source totals and exact category deltas conserve the stored
result. Accepted tolerance variance is separate. Opposing deltas can cancel.
Optional `review_session` must reference that exact result object, match its
same-run binding fingerprint, and cover all exceptions in order. Dispositions
and notes remain separate from financial findings. Invalid domain information
raises `ReportError`. Argument type checks may also raise `TypeError`. Use the builder
to validate same-run manifests. Direct snapshot construction checks structure
and conservation but cannot authenticate metadata against an opaque digest.
Construction performs full stored-evidence validation on demand. It is not a
constant-time operation or a global cache.

HTML bytes are UTF-8, deterministic, script-free, offline and print-friendly,
with no generated timestamp or external resources. They include every finding,
controls, configuration, category totals, source references, stored secondary
and correspondence evidence, and optional saved analyst annotations. Exact
amounts are never converted to floats or rounded. Arbitrary included strings
use HTML-escaped JSON notation. Decode the JSON to recover Unicode,
control characters and original line endings exactly. Composite keys
remain ordered arrays. The snapshot keeps the full raw source-field
collections. The HTML summary omits them, so retain the original inputs.
There is no automatic persistence or dedicated PDF exporter.

## XLSX reporting

```python
from tallydiff import WorkbookExportError, export_report_xlsx

try:
    workbook_bytes = export_report_xlsx(snapshot)
except WorkbookExportError as exc:
    print(exc)
```

`export_report_xlsx(report: ReportSnapshot) -> bytes` renders the complete stored
snapshot built above, including all findings and original source records. It
validates a separate snapshot copy under the reporting rules and leaves the
input, record identities, categories, binding and optional review session intact.
It does not ingest, reconcile, discover, search subsets, bind again, or persist
files. Workbook format **1** identifies the worksheet layout and encoding
independently of the software version. See the proposed
[compatibility policy](compatibility.md#reports).

Workbook format 1 fixes the worksheet order and the column headings in row 1.

| Worksheet | Columns, in order |
| --- | --- |
| Summary | Measure; Value; File A total text; File B total text; Net delta text |
| Configuration | Field; Value |
| Findings | Matching key JSON; Category; File A amount text; File B amount text; Delta text; File A references JSON; File B references JSON; File A row count; File B row count; Review required; Accepted tolerance; Secondary status JSON; Secondary evidence JSON; Correspondence status; Correspondence evidence JSON |
| Source evidence | Source; Source row; Matching key JSON; Original key JSON; Original amount text; Raw fields JSON |
| Analyst review (only with an attached validated session) | Matching key JSON; Disposition; Note JSON |

Summary includes controls, signed A-minus-B differences, all financial category
counts and totals, accepted tolerance counts and net variance, secondary mismatch
and inferred correspondence counts, and attached-review completion separately.
Zero control difference does not imply clean findings. Saved analyst dispositions
do not change financial categories or establish accounting approval. Clean and
header-only results still produce all four mandatory sheets. An attached session
with no review-required findings produces a header-only fifth sheet.

Configuration retains source roles, JSON presentation labels, formats, selected
worksheets, digests, record counts, ordered directional key and secondary
mappings, amount mappings, exact tolerance, mode, normalization rules, the stored
bounded-correspondence policy and binding fingerprint. Labels do not establish
binding identity or source authenticity. Findings follow stored result order.
Source evidence follows that order, then A before B, then stored record order.
CSV ordinals remain logical records and XLSX ordinals remain worksheet rows.
The source role, ordinal and structured matching key join evidence to findings.
An absent financial side is a blank amount with row count zero.

All authoritative financial values are **fixed-point Decimal text** with no
float conversion, rounding, quantization or approximate numeric columns. Stored
scale and negative zero survive. Positive deltas have an explicit `+` sign.
Excel arithmetic and numeric sorting on these cells require explicit conversion
outside this API. Counts and ordinals are exact numeric cells. Flags are Boolean.

The renderer encodes arbitrary strings as compact canonical ASCII JSON
with `ensure_ascii=True`, `allow_nan=False`, sorted object keys and
separators `(',', ':')`.
Arrays preserve order. Matching and original keys are component arrays, references
are arrays of `[source_role, ordinal]`, and raw fields are ordered arrays of
`[name, value]` pairs. Notes are JSON strings without a `Note: ` prefix. Decode
JSON to recover empty strings, leading zeros, quotes, backslashes, delimiters,
tabs, CR/LF/CRLF, NUL, other controls and supplementary Unicode exactly. An
underscore beginning a literal `_xHHHH_` sequence (also uppercase `X`) is encoded
as JSON `\u005f` so spreadsheet OOXML escape processing cannot reinterpret the
original text. This extra escaping is deterministic and JSON-reversible.

Secondary evidence preserves mappings, distinct values on both sides and stored
comparison status. It does not claim row pairing or occurrence counts.
Correspondence evidence contains the stored policy and ID, status, reason,
anchor reference, accepted solution references and exact amount, residual
references, ambiguity witnesses, planned/examined/reserved combinations and
search completeness. Witnesses are alternatives. Residuals remain in their
parent finding. No export-time inference is performed.

Every text cell is explicitly a string with text number format, including signed
amounts, formula-like inputs, error tokens and URLs. Fixed sheet names, a strict
ZIP-part allowlist and serialized XML checks prohibit formulas, inferred
hyperlinks, external links, macros, scripts, connections and embedded objects.
There are no charts or spreadsheet financial calculations. Headings, wrapping,
column widths, freeze panes and table filters are restrained. No status colors
imply approval. Calculation can remain disabled.

The renderer rejects the entire export using `WorkbookExportError`, a subclass
of `ReportError`, when any value or complete population exceeds a limit in
the following table.

| Limit | Workbook format 1 policy |
| --- | --- |
| Excel worksheet dimensions | 1,048,576 rows; 16,384 columns |
| A single text cell, after authoritative encoding | 32,767 ASCII characters |
| Aggregate worksheet rows, including headers and disclosure rows | 50,000 |
| Aggregate allocated cells, including blanks | 250,000 |
| Aggregate encoded text | 16 MiB |
| Cumulative serialized XML | 64 MiB |
| Final XLSX ZIP artifact | 8 MiB |
| Numeric count or ordinal | Integer from 0 through 999,999,999,999,999 |
| Stored Decimal exponent | Absolute exponent at most 32,767, also subject to the fixed-point cell limit |

These budgets bound worksheet and cell counts and serialization buffers.
The input snapshot, preflight plan, openpyxl cells and XML/ZIP buffers
can coexist in memory, so the budgets cannot guarantee engine capacity
or process memory use. The renderer charges rows, cells and
text while constructing its plan, before workbook allocation. Decimal tuple and
encoded-JSON length checks precede expansion. Numeric limits avoid spreadsheet
precision loss. XML and ZIP budgets also apply during serialization. The narrow
openpyxl worksheet-writer adapter is tested against the locked runtime and keeps
worksheet XML in memory without using openpyxl’s default scratch files.

No value is truncated, split, silently omitted or converted to approximate text.
Invalid snapshots, excessive evidence and serialization failures return no
partial bytes and create no output or worksheet scratch files. Error messages
identify the failed policy where available. Retain existing CSV reports, HTML
summaries and original source inputs when export is rejected. The exception CSV
does not contain every original raw field. ZIP/core metadata may vary across
time. Logical sheet content, ordering and decoded evidence are deterministic.

## Discovery module boundary (v0.8.0)

Import discovery interfaces explicitly from `tallydiff.discovery`.

| Operation | Functions | Result models |
| --- | --- | --- |
| Source observations/profiles | `discover_csv`, `discover_xlsx`; `profile_csv`, `profile_xlsx` | `DiscoverySnapshot`, `TableProfile`, `ColumnProfile` |
| Baseline comparisons | `compare_key_mapping`, `compare_amount_columns`, `compare_headers` | `KeyCompatibility`, `AmountCompatibility`, `HeaderCompatibility` |
| Mapping suggestions | `suggest_key_mappings`, `suggest_amount_mappings` | `KeyMappingSuggestion`, `KeySuggestionResult`, `AmountMappingSuggestion`, `AmountSuggestionResult` |
| Possible key differences | `find_possible_key_differences` | `PossibleKeyDifference`, `PossibleKeyDifferenceResult` |

`discover_csv`/`profile_csv` accept decoded CSV text or a text stream and an
explicit `Source`. XLSX discovery/profile calls accept workbook bytes, `source`,
and the exact `worksheet`. `compare_key_mapping()`, `compare_amount_columns()`,
`suggest_key_mappings()`, and `suggest_amount_mappings()` take Source A's discovery
snapshot first and Source B's second. `compare_headers()` accepts two column-name
strings. Selected `key_pairs` preserve component order and exact column names.
Discovery returns immutable advisory facts. It does not produce
`ReconciliationFinding` objects or change the engine configuration.

Discovery internals can change between releases.
Leading-underscore helpers, snapshot `_key_rows`
storage and Streamlit cache holders are private implementation details.
The engine receives only explicitly configured, normally ingested records.
Discovery does not change its existing API behavior.

## Analyst review

The additive root exports are `ReviewDisposition`, `FindingReview`,
`ReviewBinding`, `ReviewSession`, `ReviewSessionError`, `bind_review_result`,
`export_review_session`, `load_review_session`, and
`export_reviewed_exceptions_csv`. Existing reconciliation exports remain available.

`bind_review_result(result, *, data_a, data_b, mapping, format_a, format_b,
worksheet_a=None, worksheet_b=None)` binds the already completed result to the
same run's input bytes and configuration without rerunning reconciliation.
Formats are `"csv"` or `"xlsx"`. XLSX requires the selected worksheet. Filenames
are deliberately absent. `ReviewSession.unreviewed(binding)` creates a complete
immutable snapshot. `session.with_review(FindingReview(key, disposition, note))`
returns its replacement with other annotations retained.

`export_review_session(session)` returns deterministic UTF-8 JSON bytes.
`load_review_session(data, *, binding)` validates a complete matching
document. Both operations enforce a **64 MiB** limit and raise
`ReviewSessionError` on a size violation. A failed export returns no
partial document. The loader also raises `ReviewSessionError` for other
expected admission failures. See [review compatibility](compatibility.md#review-sessions).
`export_reviewed_exceptions_csv(binding, session)` appends annotations to the
complete original exception evidence. These APIs do not access the filesystem
or alter reconciliation results.

## Reconciliation kernel

`reconcile(records_a, records_b, *, amount_tolerance=Decimal("0"),
mode=ReconciliationMode.UNIQUE, key_normalization=None, comparison_fields=())` defaults to Unique
records, exact key matching, and exact amount equality.
`mode` must be a `ReconciliationMode` enum member (`UNIQUE`, `GROUPED_BY_KEY`,
or `BOUNDED_ONE_TO_MANY`).
Strings and other types raise `TypeError` before inputs are consumed. Tolerance must be a
finite, nonnegative `Decimal`. Other types raise `TypeError`, and non-finite or
negative Decimals raise `ValueError`. No numeric coercion is performed.

`ReconciliationResult.mode`, `.amount_tolerance`, `.key_normalization`, and
`.comparison_fields` record the configured values.
`result.tolerated_findings` contains accepted nonzero differences without a
secondary mismatch, and `result.tolerated_delta_total` is their exact signed net delta.
`finding.is_exception` and `result.exceptions` include primary exceptions,
any secondary mismatch and every accepted inference. Exact and
within-tolerance groups are accepted only in the absence of a secondary
mismatch or accepted correspondence. `result.secondary_mismatch_findings`
is the ordered mismatch subset.
Bounded results carry `.one_to_many_policy`. Legacy results carry `None`.
`.correspondence_analysis_findings` and `.inferred_correspondence_findings`
are ordered subsets. Each analyzed finding has `.correspondence_analysis`,
`.correspondence_status`, `.inferred_solution`, and `.has_inferred_correspondence`.
The public `reconcile` API has no custom-policy or custom-limit parameter.
`result.findings`, control totals, and the integrity invariant include
every group, including accepted variances.

- Inputs are already-parsed `SourceRecord` objects. Amounts must be finite `Decimal`
  values. Floats, other numeric types, NaN, and infinity are rejected.
- Each row has a `Source` enum member, a positive integer source row number, and a
  nonempty tuple of nonblank strings as its key. Row numbers must be unique within
  each file. The same row number may appear in both files.
- Use the same number of key components in the same order on every row
  of both sources. With `key_normalization=None`, `reconcile` treats tuples of
  different lengths as distinct keys. `export_exceptions_csv` can still export
  the result. No single `ColumnMapping` fits those keys, so `bind_review_result`
  raises `ReviewSessionError` and `build_report` raises `ReportError`.
  Passing a `KeyNormalizationConfig` makes `reconcile` raise `ValueError` if
  any key length differs from the number of component rules, even when all
  flags are false.
- With `key_normalization=None`, engine keys are compared exactly, without trimming
  or case conversion. Optional normalization changes finding matching keys only.
  Original record keys and raw fields remain immutable evidence.
- Every input row appears in exactly one finding. In Unique records mode, multiple
  rows on either side produce one ambiguous group containing all rows, even with
  equal totals. In grouped mode, all rows under the matching key contribute to their side total.
  A missing side remains one-sided regardless of its opposite net amount.
- Findings are sorted by key, and rows within each finding by source row number.
  Inputs are snapshotted once, including one-pass iterables.
- Totals and deltas use exact Decimal arithmetic isolated from the caller's Decimal
  context. No rounding or quantization is applied. Tolerance affects classification only.

## Secondary comparison contracts

`ColumnMapping(key_pairs, amount_a, amount_b, *, comparison_fields=())` holds an
ordered tuple of immutable `ComparisonFieldMapping(file_a, file_b)` objects.
`mapping.comparisons_a` and `mapping.comparisons_b` provide directional columns.
`mapping.problem(columns_a, columns_b)` validates complete, unique secondary
selections that do not overlap their side's amount. Keys may overlap comparisons.

Pass the same ordered tuple to `reconcile(..., comparison_fields=...)`, after
selecting the corresponding `comparison_columns` during ingestion. Every source
record must contain those exact raw evidence fields. The engine rejects
missing evidence. The result and each finding retain comparison order.
`finding.field_comparisons` contains immutable
`FieldComparison` objects with `mapping`, sorted distinct `values_a`/`values_b`,
and a `FieldComparisonStatus` of `MATCH`, `MISMATCH` or `NOT_COMPARABLE`.
`finding.has_secondary_mismatch` and `finding.secondary_mismatches` summarize
review differences. Zero comparisons preserve the prior reconciliation/export path.

## Key normalization

`KeyNormalizationRules` is immutable and contains four Boolean fields,
`casefold`, `collapse_whitespace`, `remove_punctuation`, and
`strip_leading_zeros`. `KeyNormalizationConfig(component_rules=(...))` holds
one rule set per ordered key component, shared by both sources. Include default
rule sets for exact components. Types and component counts are validated.
`None` preserves exact engine matching.

`reconcile(..., key_normalization=config)` performs normalization and same-source
collision preflight before classification or search in all modes. `KeyNormalizationError`
reports a blank normalized component with source/row/component/original context.
`NormalizationCollisionError.collisions_a` and `.collisions_b` provide structured
`NormalizationCollision` objects with the normalized key and
`OriginalKeyEvidence` entries containing full original keys and original records.
The original `SourceRecord` objects are retained in findings and collision evidence.

## Mapping profiles

`ColumnMapping` now lives in `tallydiff.configuration` because both profiles and
the UI use it. The existing `tallydiff.presentation.ColumnMapping` import remains
available for compatibility. Import the public profile APIs from `tallydiff`.

- `export_mapping_profile(mapping, *, amount_tolerance=Decimal("0"),
  reconciliation_mode=ReconciliationMode.UNIQUE, key_normalization=None) -> bytes`
  validates a complete configuration and returns UTF-8 JSON without writing files.
- `load_mapping_profile(data: bytes | str) -> MappingProfile` returns immutable,
  validated `mapping`, `amount_tolerance`, `reconciliation_mode`, and
  `key_normalization` fields. Version 1 loads as Unique with no normalization.
  Version 2 preserves its mode with no normalization. Version 3 preserves all four
  settings with zero comparisons. Version 4 also restores ordered comparison
  mappings. All-false rules canonicalize to `None`. Version 5 validates the fixed
  bounded policy ID, exposed as `profile.one_to_many_policy`. Legacy profiles have
  no policy. Current exports use version 5.
  The loader accepts a UTF-8 BOM on byte input and raises `ProfileError`
  for invalid contents.
- `profile.validate_columns(columns_a, columns_b)` raises `ProfileError` listing
  missing directional key, amount, or secondary columns. Extra columns are allowed.
  Call it before applying settings to currently uploaded files.

Both loading and exporting enforce an **8 MiB** UTF-8 size limit.
An oversized profile raises `ProfileError`. A compact input can exceed
the limit when exported with indentation. See the
[profile compatibility rules](compatibility.md#mapping-profiles).

These APIs do not ingest financial records, run reconciliation, or access
the filesystem. Profiles configure the existing reconciliation path.

## CSV ingestion

`inspect_csv_columns(data, source=...)` returns validated column names in their
original order, without requiring mappings or validating data records. It shares
header validation with `ingest_csv`. For text streams, inspection consumes the
header. Rewind the stream or provide the original text before ingestion.

`ingest_csv` accepts decoded CSV text or an open text file-like object, plus an
explicit `Source`, ordered key column names, an amount column name, and optional
keyword-only `comparison_columns=()`. Selected comparison names must be present,
unique, and separate from the amount column. Key overlap is allowed. It returns
an immutable tuple of validated `SourceRecord` objects only after the entire input
passes validation. No rows are returned on failure.

See [From CSV to a report](#from-csv-to-a-report) for a complete example.

- CSV uses commas, double-quoted fields, and doubled double quotes for escaping.
  Fields containing commas or newlines must be quoted.
- The header is source record **1**. The first data record is **2**. A quoted field
  spanning physical lines is still part of one CSV record. `source_row` gives
  the record ordinal, which can differ from the physical line number.
- Header names and column selections are exact, including case and surrounding
  whitespace. Missing headers, blank names, duplicate names (including unselected
  columns), and missing selected columns block ingestion. No mappings are guessed.
- Key values are strings, with only surrounding whitespace trimmed for matching.
  Leading zeroes, case, punctuation, and internal whitespace are preserved.
  Blank required key components block ingestion.
- `raw_fields` preserves every original field value as parsed by `csv`, including
  whitespace and embedded line endings. CSV quoting is decoded. Stored evidence
  is never trimmed or transformed to match the finding key. Optional normalization
  occurs in the engine after ingestion.
- Blank records, extra or missing fields, malformed quoting, invalid amounts,
  and text read/decoding errors block ingestion. A valid header with no data
  produces an empty tuple. Duplicate **data keys** are retained for the engine
  to classify according to the selected reconciliation mode.
- Caller-owned streams are consumed from their current position and never closed.
  Open files with `newline=""` and an explicit encoding. For UTF-8 files with an
  optional byte-order mark, use `encoding="utf-8-sig"`. Ingestion does not infer
  encodings or remove a byte-order mark from already-decoded text.

`IngestionError` exposes `source`, `source_row`, `column`, `value`, and `reason`
when applicable. Display `str(error)` for a concise diagnostic instead of a
traceback. Ingestion stops at the first error. It does not return partial results.

## XLSX ingestion

`inspect_xlsx_sheets(data: bytes, *, source=...)` lists ordinary worksheets in
stored order, including hidden worksheets. `inspect_xlsx_columns(data, *, source=...,
worksheet=...)` validates the selected sheet's row-1 text headers.

`ingest_xlsx(data, *, source=..., worksheet=..., key_columns=..., amount_column=...,
comparison_columns=())`
validates one worksheet and returns the same immutable `SourceRecord` tuple as CSV
ingestion. `source_row` is the actual worksheet row. Workbooks load read-only and
close on success or failure. See the [XLSX policies](reference.md#xlsx-worksheet-and-cell-policies)
for cell conversion, formulas, evidence, and blank-row behavior.

Expected workbook/input failures raise contextual `IngestionError`. Unexpected
downstream programming errors propagate. `IngestionError` also exposes `worksheet`
for XLSX diagnostics. The engine and mapping-profile APIs remain format-agnostic.

## Monetary text grammar

`parse_amount` constructs `Decimal` directly from validated source text. There is
no float conversion, quantization, tolerance, currency conversion, or automatic
sign inversion. All fractional digits and trailing fractional zeroes are retained.

| Supported form | Examples |
| --- | --- |
| Plain amounts | `1200`, `1200.00`, `0`, `0.00`, `.125`, `1200.` |
| Thousands grouped in threes | `1,200.00`, `1,234,567.8901` |
| Optional dollar prefix | `$1,200.00` |
| Leading sign before any dollar prefix | `-1200.00`, `-$1,200.00`, `+$1,200.00` |
| Accounting negatives | `(1,200.00)`, `($1,200.00)` |

Only whitespace surrounding the entire value is ignored. The grammar uses ASCII
digits, comma thousands separators, and a period decimal separator. Parentheses
cannot be combined with an explicit sign. Blank amounts, malformed commas,
non-finite values, internal whitespace, other currency symbols, decimal-comma
locales, trailing signs, underscores, and scientific notation are rejected with
`AmountParseError` (wrapped in `IngestionError` with CSV record and column context
when ingesting CSV). No malformed amount is converted to zero.
