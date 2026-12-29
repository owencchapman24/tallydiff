# TallyDiff user reference

[Quick start](../README.md#quick-start) · [Launcher guide](launcher.md) · [Worked examples](demo.md)

| Task | Jump to |
| --- | --- |
| Follow the example | [Sample workflow](#sample-workflow) · [Reports and downloads](#reports-and-downloads) |
| Check your files | [Supported inputs](#supported-inputs) · [XLSX rules](#xlsx-worksheet-and-cell-policies) |
| Map columns | [Discovery](#reconciliation-discovery--v080) · [Key normalization](#key-normalization) · [Mapping profiles](#portable-mapping-profiles) |
| Choose comparison rules | [Reconciliation modes](#reconciliation-modes) · [Secondary fields](#secondary-comparison-fields) · [Amount tolerance](#absolute-amount-tolerance) |
| Check the results | [Correctness and traceability](#correctness-and-traceability) · [Known limitations](#known-limitations) |
| Review and save | [Filters and evidence](#exception-review-controls) · [Notes and review sessions](#analyst-review-workflow) · [Exception CSV](#exception-report) |

## Sample workflow

![Results for the sample with totals of 2,550 and 2,305, a difference of +245 and three groups to review](tallydiff-demo.png)

The sample files contain only synthetic records. For a quick
check, choose **Try sample files** → **Continue to mapping** → **Use sample
columns** → **Continue to run** → **Run reconciliation**. Expect **+245**
and **three exceptions**. Only the built-in example offers this shortcut.

To choose the columns yourself, start with a fresh tab and follow these steps.

1. On **Files**, turn on **Try sample files**. Alternatively, upload
   [file_a.csv](../sample_data/file_a.csv) as **File A** and
   [file_b.csv](../sample_data/file_b.csv) as **File B**. Choose **Continue to mapping**.
   When resuming a saved review, use the same source as before. Even a change
   in line endings changes the source bytes.
2. Open **Explore mapping suggestions and column profiles** and expand
   **File A column profile** and **File B column profile**. Each sample has three
   data rows and three columns. Profiling does not execute reconciliation.
3. Review **Key candidate evidence** and **Amount candidate evidence**.
   In the amount table, find **Invoice Amount** and **Gross Amount**.
   Check their candidate totals of **2550** and **2305**. Confirm that the
   columns have the same business meaning before accepting a suggestion.
4. The mapping selectors start empty. For a manual mapping, choose the columns in
   the table and use **+ Add key field** for the second pair. To use suggestions,
   find these pairs in **Key mapping candidate** and **Amount mapping candidate**.
   Click **Use selected key mapping** and **Use selected amount mapping** to apply
   them. Selecting a candidate alone leaves your mapping unchanged.

   | Selection | File A | File B |
   | --- | --- | --- |
   | Key field 1 | Vendor ID | Supplier |
   | Key field 2 | Invoice Number | Invoice Ref |
   | Amount | Invoice Amount | Gross Amount |

5. Choose **Continue to run**. Open **Key overlap, duplicate counts and amount coverage**
   for the selected mapping. The sample has three eligible key rows per side,
   two distinct overlapping keys, and no duplicate excess. Under **Selected
   amount mapping**, all three amounts on each side should be parseable.
6. Optionally expand **Inspect possible key differences** and click the button
   inside. The sample's two unmatched keys differ
   in both components, so no qualifying candidates are identified. That does not
   verify the data or mapping.
7. Leave **Reconciliation mode** at **Unique records** and **Amount tolerance** at
   its default `0`, leave secondary comparisons unconfigured, then click
   **Run reconciliation**.
   The four key groups give a File A total of **2550**, a File B total of
   **2305**, and a net difference of **+245**.

   | Matching key | Category | Delta (A - B) |
   | --- | --- | --- |
   | V001 / 1042 | Amount mismatch | +45 |
   | V002 / 1043 | Exact match | 0 |
   | V003 / 1044 | File A only | +500 |
   | V004 / 1045 | File B only | -300 |

8. Select **V001 / 1042** in the exception table. Both evidence panels show
   source record **2**, including the original amounts **1250** and **1205**.
   Set **Analyst disposition** to **Needs follow-up** and optionally enter an
   **Analyst note**. Click **Save note** to keep it in this session, or
   **Prepare review downloads** to save the current valid note and prepare
   both review files in one action.
9. Click **Download exception report**. The CSV contains exactly the three
   exception groups above, with blank amounts for the missing sides.
10. If needed, click **Prepare review downloads**. Choose **Download reviewed
    exception report** to keep the annotated CSV or **Download review session**
    to resume later. To restore the review, rerun the equivalent reconciliation,
    open **Resume a saved review**, upload the JSON and click **Apply review session**.

Pair order defines the composite key. Incomplete mappings and repeated key
column selections disable reconciliation. A changed file or worksheet resets
all mappings, including secondary fields. Changes to files, worksheets,
mappings, mode, tolerance or normalization clear the result and its review.
Rerun to calculate a new result. [Save your review](#analyst-review-workflow) before
editing. Review controls and evidence selection preserve the current result.

Only your selected configuration goes into reconciliation. Inspecting
discovery suggestions leaves the financial results unchanged.

Try [two demos with equal totals](demo.md) to see a cost-center mismatch
and an invoice paid in two parts.

## Reports and downloads

On **Results**, choose **Prepare HTML** or **Prepare XLSX**, then download the
file. Both formats cover every finding, including clean matches. They also work
for header-only inputs. Filters only change the table on screen.

| What you need | File | Contents |
| --- | --- | --- |
| A printable summary | HTML | Totals, configuration, categories, findings and source references. Opens offline. |
| A detailed workbook | XLSX | Summary, configuration, findings, original source fields and optional analyst review. [Workbook limits](python-api.md#xlsx-reporting) apply. |
| Just the exceptions | CSV | All review-required groups. The original financial export stays independent of analyst edits. |
| Exceptions with annotations | Reviewed CSV | The exception list with committed dispositions and notes. |
| To resume the review | Review session JSON | Saved annotations bound to the same source bytes and configuration. |
| Settings for another pair | Mapping profile JSON | Column pairs and run settings. Download it on **Run**. |

Report annotations are off by default. Select **Save note** before turning
on **Include saved notes and dispositions**. Editing a saved annotation
invalidates prepared reports that include it. Prepare those files again to
use the latest edits. A new run resets report inclusion to off.

**Prepare review downloads** saves the current valid note and prepares the
reviewed CSV and session JSON. You still need to download the files. If the
session exceeds **64 MiB**, save the reviewed CSV first. It contains the full
review but cannot restore a session. Shortening long notes may make the JSON fit.
Keep reports and sessions private when they include sensitive data.

## Reconciliation Discovery — v0.8.0

TallyDiff analyzes both valid uploads before you select mappings. For XLSX,
it uses the chosen worksheet. Select a sheet explicitly if the workbook
contains several. Discovery never adopts a mapping, normalizes source values,
runs reconciliation or creates financial findings by itself.

### Pre-configuration profiles

Under **2. Map columns**, **Discovery — advisory** shows row and column counts.
Expand a column profile to check blank rows, distinct nonblank evidence,
key-eligible rows, distinct baseline keys, duplicate excess, amount-parseable
rows and candidate amount totals. Whitespace-only evidence counts as blank.
Other evidence strings retain their original input representation. Baseline keys
use the usual input conversions, including surrounding-whitespace trim and
XLSX numeric and date conversion, before optional key normalization.

A candidate total is an exact Decimal sum only for a nonempty column whose every
row parses under the existing [amount semantics](python-api.md#monetary-text-grammar).
**—** means unavailable, including empty tables or any invalid/blank amount.
Candidate-invalid values remain advisory during discovery. Structurally malformed
CSV/XLSX sources fail visibly. Selected fields still undergo normal validation
when Run is clicked. Parseability and totals do not establish accounting meaning.
Numeric identifiers can also parse as amounts. No duplicate source rows are dropped.

### Deterministic mapping suggestions and adoption

The app ranks candidates automatically for up to **1,024 column pairs**
(column count in A × column count in B). For example, 32 × 32 qualifies.
Above that limit, choose columns manually or apply a saved mapping profile.
Column profiles and diagnostics for your selections remain available. This
budget applies only to automatic suggestions in the UI.

When ranking runs, key suggestions evaluate **all single-column pairs**. Evidence order is positive
baseline overlap, the smaller directional overlap/eligible-row ratio, the smaller
eligible/total-row ratio, the smaller distinct-key/eligible-row ratio, distinct
overlap count, nonempty exact-header matches, shared header tokens, then lower key
cardinality. Ratios are exact. Undefined ratios rank below defined ratios.
Source-column order makes equal evidence deterministic without resolving its tie.
Header comparisons casefold names and split on nonalphanumeric boundaries. They
do not supply semantic aliases or change source values.

The **top eight single pairs** seed bounded two-component exploration, with at
most **64 composite candidates** evaluated. A tie cut at the seed boundary or an
evaluation-cap cutoff is disclosed as truncation. The app ordinarily requests
eight suggestions, but retains the full leading evidence tie even when it exceeds
that display count. A nontruncated search is still not exhaustive enumeration of
arbitrary composite mappings. Rankings are not confidence estimates. There is no
fuzzy matching, probabilistic scoring, semantic matching, or AI/ML mapping.

Amount suggestions require fully parseable columns on **both nonempty tables**.
They rank only by nonempty exact normalized-header equality and shared header
tokens. The evidence table shows exact candidate totals and signed **A - B control
difference**, but total equality or proximity never influences ranking. Numeric
identifier columns may therefore appear as plausible candidates. Leading ties
remain explicit. Their order does not establish amount semantics.

Selecting **Key mapping candidate** or **Amount mapping candidate** only selects
an advisory row. Apply it with **Use selected key mapping** or **Use selected amount
mapping**. Key adoption replaces the selected key pairs and resets their
normalization rules to default **OFF**. Amount adoption changes only the selected
amount columns. Neither action runs reconciliation. Existing configuration-change
and result-invalidation rules still apply. Manual edits and explicitly applied
mapping profiles remain authoritative until the analyst explicitly changes or
adopts another mapping. Suggestions never overwrite them automatically.

### Selected-configuration diagnostics

With a complete valid column mapping, **Configuration diagnostics — advisory**
appears under **3. Run reconciliation**, before **Run reconciliation**. It describes
the currently selected mapping, even when it differs from the suggestion leader.

An eligible key row has every selected component present under baseline semantics.
Each side's overlap numerator counts its eligible physical rows whose complete
key occurs in the opposite file. Its denominator is that side's eligible rows.
Eligibility uses eligible rows divided by all data rows on the affected side.
**Duplicate excess** counts rows beyond the first occurrence of each key.
Calculate it as `eligible rows - distinct complete baseline keys`. For
example, four rows with the same complete key contribute three excess rows.

Look for warnings about these conditions.

- No eligible baseline key rows on an affected nonempty side.
- Zero distinct baseline overlap when both sides have eligible rows.
- Nonzero but very low overlap, **strictly below 10% on both sides**.
- Poor eligibility, **strictly below 90%** on an affected nonempty side.
- Duplicate excess in **Unique records** mode, without choosing a different mode.
- Incomplete selected-amount parseability, shown as parseable rows / total rows.

Overlap and duplicate evidence precede optional normalization and are independent
of amount tolerance. Zero baseline overlap does not prove that normalized keys
cannot match. Check the accounting meaning of your choices whether or
not you see a warning. **Warnings alone never block a run.** The usual
mapping, ingestion and normalization checks still apply.

### Possible key differences

With a complete valid mapping and at least **two selected key components**,
expand **Inspect possible key differences** under **3. Run reconciliation**.
Click the button in **Possible key differences — advisory** to start the
search. Other widget changes do not start it automatically.

The search finds unmatched baseline composite keys that agree exactly on
every selected component except one. For example, File A `("Vendor-17", "INV-002")`
and File B `("Vendor-17", "INV-003")` share a vendor string. Investigate these
pairs before drawing conclusions. Agreement on the other selected components
cannot establish whether the records represent the same transaction.

Exact complete-key matches and incomplete keys are excluded. Only keys occurring
exactly once within their source can be displayed. Repeated keys remain in source
evidence and can suppress ambiguous relationships. The search excludes cross-file
signature groups with multiple keys and keys with multiple possible partners.
Results sort by differing component index and original complete keys,
without similarity or confidence ranking.

The read-only table preserves complete original baseline key strings as JSON
arrays, with explicit quoting/escapes, and shows the differing component and exact
shared-component evidence. Baseline strings already reflect normal input
conversion. They are not reconstructed Excel display formatting. No fuzzy matching
or automatic normalization occurs. When normalization is enabled, the UI explains
that baseline diagnostics may differ from final reconciliation behavior. Viewing
this evidence never creates or changes a reconciliation finding, financial total,
mapping, or analyst annotation.

| Possible-key-difference limit | Value |
| --- | ---: |
| Source rows per file | 25,000 |
| Combined signature entries | 100,000 |
| Displayed candidate pairs | 20 |

One signature entry represents one unmatched eligible distinct key with one
selected component omitted. The combined count includes both files and repeated
distinct keys retained as ambiguity evidence. Row limits are checked before key
counting, and the signature budget before signature-index construction. The search
does not compare every File A key against every File B key.

An **evaluated search with zero qualifying candidates** is different from a search
**not evaluated because a resource limit was exceeded**. If an evaluated search
has more than 20 qualifying candidates, only its first 20 are displayed and the
**exact qualifying count** is retained with explicit truncation disclosure. Neither
an empty result nor a skipped search validates the data. These bounds apply only
to this diagnostic. See [Known limitations](#known-limitations) for other constraints.

### Session caching and privacy

Discovery caches live only in the current Streamlit session. They hold each
source snapshot, suggestions for the current pair, evidence for the selected
configuration and the latest explicitly requested key-difference result.
Ordinary mapping reruns and unrelated controls reuse these facts. TallyDiff
keeps no discovery history, persistent database or shared cache.

Source discovery identity includes **source role, exact input bytes, input format,
and selected worksheet**, intentionally excluding filename. Uploading identical
multi-sheet XLSX bytes under a different filename preserves worksheet selection
and source/suggestion reuse. Different workbook bytes require a fresh explicit
choice for multi-sheet workbooks. A single worksheet is selected automatically.
Existing upload events still reset manual mappings and completed results.
Dependent caches replace or clear stale evidence when sources, worksheets, or
relevant selections change. Invalid sources/mappings cannot present old facts as
current. Requested key-difference output depends on the ordered key pairs.
Amount mapping, tolerance, mode and normalization do not change the search.
You need a valid configuration to see the result. After changing the keys,
request the search again.

Completed results and review sessions have separate rules for filenames and
input identity. See [Architecture](development.md#architecture). Mapping profiles
save configuration and exclude discovery evidence and suggested candidates.
Uploaded records stay in the local session. Save downloads deliberately, and
never commit real or confidential financial records to GitHub.

## Reconciliation modes

**Unique records** is the default. Exactly one source row on each side is eligible
for an exact, tolerated, or mismatched comparison. More than one row on either
side makes the entire matching-key group **Duplicate / ambiguous**, even when totals
agree, offset to zero, or the other side is absent. All rows remain visible.

**Group by matching key** totals every row sharing the explicitly mapped composite
key independently on each side, then compares those totals. For example, File A
rows of `100` and `200` versus a File B row of `300` form an exact group. This
supports one-to-many, many-to-one, and many-to-many key groups without guessing
row pairs. Presence takes precedence over net amount, so a zero-net group
with no File B rows remains **File A only**, and vice versa.

**Key-total agreement does not establish individual-row correspondence.** Grouped
mode performs no subset-sum search, allocation, or inferred many-to-many matching.
The result discloses its mode and keeps this disclaimer visible. Its **Grouped
exact key totals** table offers selectable evidence only for exact findings with
multiple source rows on at least one side and no secondary mismatch. The overall
**Exact match** count still includes one-to-one exact findings. All counts
represent key groups. You can inspect the individual rows in the evidence.

**Bounded one-to-many** analyzes the entire matching-key group only when one side
has exactly one row, the **sole anchor**, and the other has multiple candidate
rows. Either File A or File B may be the anchor. It searches nonempty subsets
with **exact Decimal equality**. Each physical row is a separate choice, even
when amounts are equal. Singleton solutions compete with multirow solutions.
A unique singleton is reported as **SINGLETON_ONLY** and is never promoted to an
accepted one-to-many inference. Ordinary one-versus-one groups retain the usual
exact/tolerance/mismatch rules.

An accepted solution must be unique and contain at least two candidate rows.
All parent rows remain evidence. A full subset has primary **Exact match**.
Any residual row makes the parent **Amount mismatch**, even if the residual amount
falls within tolerance. **Every accepted inference requires
review**, including exact, signed-credit and zero-anchor solutions. Unresolved
duplicates stay **Duplicate / ambiguous** with an explicit analysis status.
Amount consistency does not establish accounting authority or business validity.

| File A | File B | Search outcome | Result |
| --- | --- | --- | --- |
| `300` | `100, 200` | Unique full subset | Exact match, review required |
| `300` | `100, 200, 50` | Unique subset with residual `50` | Amount mismatch, review required |
| `300` | `100, 200, 150, 150` | Two exact physical subsets | Ambiguous, no accepted allocation |
| `300` | `300, 100, 200` | A singleton competes with a pair | Ambiguous |
| `300, 50` | `100, 200` | Both sides have multiple rows | Ineligible |
| `0` | `150, -150` | Unique signed pair | Exact match, review required |
| `0` | `0, 0` | Two physical singleton rivals | Ambiguous |

The fixed **exact_unique_v1** policy permits **12 candidates** (at most **4,095**
nonempty combinations per key), **1,000,000 planned combinations per run**, and
**two retained ambiguity witnesses**. Groups are processed in sorted canonical-key
order. Each eligible search reserves its entire planned cost before examination.
Early ambiguity still charges that full reservation. The first eligible group
whose cost cannot fit records **RUN_BUDGET_EXHAUSTED**. All later searchable
groups remain unsearched, even if individually cheaper. Structural exclusions
and the **CANDIDATE_ROW_LIMIT** keep their own reason and reserve no work.
Bounded or unsearched results preserve every row and explicitly disclose their
limit. They do not prove that no exact subset exists. Two witnesses establish
ambiguity. Singleton-only analysis retains its sole one-row witness. Witnesses
are never accepted allocations. Secondary fields cannot choose,
rank or disambiguate monetary subsets.

Normalization and collision safety preflight apply before any mode matches
or groups rows. Distinct same-file original keys cannot be combined by normalization.

## Key normalization

Each ordered key pair has its own **Key N normalization** controls. All four rules
start **off**. A selected rule applies identically to that component in File A
and File B. Other components keep their own settings. With every rule off,
matching retains the existing input conversion and surrounding-whitespace trim,
with case, internal whitespace, punctuation, and leading zeroes significant.

TallyDiff applies enabled rules in the following order, regardless of the
order in which you select the checkboxes.

1. **Ignore letter case** uses Unicode `str.casefold()`, so `Straße` and `STRASSE`
   become `strasse`. It does not strip accents or transliterate text.
2. **Collapse whitespace** trims surrounding Unicode whitespace and replaces
   each internal run of Unicode whitespace with one ASCII space.
3. **Ignore punctuation** removes characters whose Unicode category starts
   with `P`. Symbols such as currency signs, mathematical symbols, and emoji remain.
4. **Ignore leading zeros** applies only to a nonempty component containing
   ASCII digits `0`–`9` exclusively. It removes leading zeroes and maps all-zero
   strings to `0`. It does not parse integers, floats, or Decimals.

For example, enabling punctuation removal and leading-zero removal changes
`-001` to `1` because punctuation is removed first. Non-ASCII digits, decimal points
without punctuation removal, signs without punctuation removal, and mixed
letters/digits do not qualify for the digits-only rule.

In this example, all four rules apply to the vendor component. Only
leading-zero removal applies to the invoice component.

| Source | Original vendor | Original invoice | Matching key |
| --- | --- | --- | --- |
| File A | `Vendor-000123<TAB>West` | `000001042` | `vendor000123 west / 1042` |
| File B | `VENDOR000123   WEST` | `1042` | `vendor000123 west / 1042` |

Here `<TAB>` denotes a tab in the source text. Original cell/field values and
`SourceRecord.key` remain unchanged. Findings use the resulting matching key.
A component that becomes blank blocks the run with file, source row, component,
and original-value context.

**Distinct full original keys within the same file must never collapse to one
matching key.** Such a normalization collision blocks **all three** modes before
classification, even when the amounts agree. The collision diagnostic shows the
normalized key, distinct full original keys, every affected source row, and its
original evidence. There is no override. Repeated rows with the same full original
key remain ordinary duplicates. Unique records marks them ambiguous and
Group by matching key totals them. Different keys converging only across File A and File B
are allowed. A shared normalized component is not a collision when the complete
composite keys remain distinct.

Completed results disclose the exact rules used per component, including exact
components. Matching-key tables, search, sorting, and exports use the completed
matching keys. Source evidence retains original values. Changing any rule clears
the result and download until the next run. An all-false configuration is treated
as `None` by app/profile configuration, preserving exact-default behavior.

## Secondary comparison fields

Secondary fields are optional and start with **zero comparisons**. After selecting
matching keys, normalization, and amount columns, use **+ Add comparison field**
to add ordered File A ↔ File B pairs. Names may differ, such as **Department** ↔
**Cost Center**, **Currency** ↔ **Currency Code**, and **Posting Date** ↔
**Document Date**. Each side's secondary columns must be unique and separate from
its primary amount column. A matching-key column may also be a secondary field.
Incomplete or conflicting mappings block the run and profile download. Removing
a pair deletes its selections. Uploads and worksheet changes reset all mappings.

Comparison is exact on preserved deterministic **original evidence strings**,
without secondary normalization, fuzzy matching, numeric/date equivalence, case
conversion, or whitespace trimming. `100` differs from `100.00`, and composed and
decomposed Unicode differ. Blank evidence is a present `""` value. XLSX comparisons
use the existing cell-value conversion, including numeric decimal and ISO date
text. Excel visual formatting does not supply missing characters or zeroes.

- **Unique records** evaluates equality only with exactly one row on each side.
  One-sided findings and duplicate/ambiguous groups report **NOT_COMPARABLE**,
  retaining their observed distinct values. This status adds no independent review
  requirement and does not claim a match. Their primary category still requires review.
- **Group by matching key** compares each field's **independent distinct-value set**
  across every source row. `Sales` versus `Sales, Sales` matches. `Sales, Sales`
  versus `Sales, Marketing` differs. Occurrence counts are ignored. Credits, zero
  lines, offsets, and blank values all contribute evidence. Both sides must be
  present. One-sided groups report **NOT_COMPARABLE** in this mode too.
- **Bounded one-to-many** uses exact secondary equality for ordinary
  one-versus-one comparisons. Every analyzed duplicate-shaped group reports
  **NOT_COMPARABLE** for every configured field, even when whole-key distinct
  sets agree or a monetary inference is accepted. Sets retain all parent rows,
  including residuals. Secondary equality is not evidence of row correspondence.

**Grouped secondary equality establishes no row pairing, cross-field association,
secondary subtotal, or amount allocation.** If Department sets are both
`{Sales, Marketing}` and Currency sets are both `{USD, EUR}`, both comparisons
match even when departments and currencies are associated differently across
individual rows. It does not validate Department/Currency combinations.

Any **MISMATCH** requires review while leaving primary amount/presence categories
and every financial delta unchanged. Here the amounts agree and the departments differ.

| Evidence / result | File A / outcome | File B |
| --- | --- | --- |
| Amount | 1000 | 1000 |
| Department ↔ Cost Center | Sales | Marketing |
| Primary category | Exact match | |
| Financial delta (A - B) | 0 | |
| Review | Exception because the secondary field differs | |

A **Within tolerance** finding with a secondary mismatch is also an exception.
It contributes no accepted tolerated variance. Primary category counts retain
amount/presence meaning. **Secondary field differences** separately counts key
groups with at least one mismatch, excluding NOT_COMPARABLE-only groups.

Results disclose the ordered mappings and mode-specific comparison meaning.
Selecting a finding displays every comparison's field names, sorted distinct
values as JSON arrays, and status above all original source rows. `[]` means no
observed values. `[""]` means a present blank. Original evidence remains traceable.
If punctuation normalization joins keys `ACME-01` and `ACME01`, selecting those
identifier columns as secondary evidence still produces a mismatch. Matching-key
normalization never rewrites secondary evidence.

## Absolute amount tolerance

**Amount tolerance** accepts ordinary monetary text in the same units as the
selected amount columns. It defaults to `0`, requiring exact amount equality.
Negative, blank, malformed, and non-finite values block reconciliation. The
existing monetary grammar is used directly to construct a Decimal. No float
conversion or rounding occurs, and more than two decimal places are supported.

For eligible keys present on both sides, tolerance applies to single records
in Unique records mode and complete key totals in Group by matching key mode. Exact
equality remains **Exact match**. A nonzero difference is **Within tolerance**
when `abs(A - B) <= tolerance` (inclusive). Larger differences are **Amount
mismatch**. At tolerance `0.01`, `100.00` versus `100.01` is within tolerance with
a true delta of `-0.01`. Comparing `100.00` with `100.02` gives an amount mismatch.
One-sided groups always require review, including zero-net grouped keys. Duplicate
/ ambiguous groups in Unique records mode remain exceptions regardless of tolerance.
In Bounded one-to-many, tolerance applies only to ordinary one-versus-one groups.
Subset equality is exact and residual parents remain mismatches regardless of tolerance.

Within-tolerance findings **without a secondary mismatch** are accepted variances,
excluded from exceptions and their CSV report. A secondary mismatch keeps the
Within tolerance primary category but makes the group review-required. The
summary shows the tolerance used and the
Within tolerance group count. A separate **Within tolerance** table retains both
amounts, the actual delta, and selectable original source evidence. Its **Net
accepted variance (A - B)** sums signed differences. Opposing deltas can
cancel, while the count and individual rows still expose every accepted difference.

The app reports reconciliation within tolerance when at least one variance
is accepted and no exceptions remain. Even an exact amount match can require
review, for example when the departments differ. The control totals and net
difference include every signed delta.

## Portable mapping profiles

For recurring exports with the same logical columns, save the current valid
configuration with **Download mapping profile** on **Run**. You can do this before
running reconciliation. The default filename is `tallydiff_profile.json`.

**Profiles can be up to 8 MiB** of UTF-8 JSON, including whitespace and an
optional leading byte order mark. An oversized upload leaves the mapping alone.
An imported file can grow when saved with indentation and escaped characters.
If the download would exceed the limit, you can still reconcile and save your
results. Use fewer mappings or shorter column names to make the profile smaller.

A profile remembers ordered File A ↔ File B key pairs, both amount columns,
reconciliation mode, exact Decimal tolerance (including trailing zeroes such as
`0.0100`), the four normalization flags for each key pair, and ordered secondary
comparison mappings with exact directional column names. Its `one_to_many_policy`
is `"exact_unique_v1"` for bounded mode and `null` for the other two modes.
Profiles cannot change limits or policy behavior. They contain only column
names and configuration. They exclude source rows and values, filenames,
hashes, worksheet names, financial totals, findings, collision evidence,
timestamps and machine-specific paths. Profiles stay local. TallyDiff
uses no external service, profile directory, database, account, browser storage,
or automatic filesystem writes. Saving is an explicit download to a location
you choose.

Before reusing a profile, [save any review](#analyst-review-workflow) you
want to keep. Uploading new files or applying a valid profile clears the
current result, review and exception download. This applies even if the
profile contains the same settings.

1. Upload the new File A and File B exports (CSV or XLSX). Select worksheets
   for workbooks before applying a profile.
2. On **Mapping**, open **Reuse a mapping profile** and upload the JSON. Selecting it alone
   does not change the current configuration.
3. Click **Apply profile**. TallyDiff validates the entire profile and every
   required column on its configured side before changing any setting.
4. Check the restored key pairs, all normalization checkboxes, amount columns,
   mode, tolerance and ordered secondary pairs, then click **Run reconciliation**.
5. Edit any populated control normally if needed, and download a new profile
   when the new configuration is valid. Profiles never lock the controls.

Column names must match exactly on the correct side, including case and
whitespace. Extra columns and changed filenames or header order are allowed.
Profiles work with any CSV/XLSX combination exposing the required columns.
They store neither input type nor worksheet name. For missing or renamed
required columns, the error names each unavailable column. TallyDiff never
guesses or applies a partial mapping. A rejected profile leaves the current
configuration and any completed result intact. Update mappings manually
when schemas change, then save a new profile.

This UTF-8 JSON profile uses schema version **5** and the columns in the
[secondary-comparison workload](validation.md#secondary-comparison-acceptance).
It requires department, currency and date fields that the built-in invoice
example omits. To get a profile for that example, choose **Use sample columns**
and download its mapping profile on **Run**.

```json
{
  "format": "tallydiff-mapping-profile",
  "version": 5,
  "key_pairs": [
    {"file_a": "Vendor ID", "file_b": "Supplier"},
    {"file_a": "Invoice Number", "file_b": "Invoice Ref"}
  ],
  "amount_columns": {
    "file_a": "Amount",
    "file_b": "Gross Amount"
  },
  "amount_tolerance": "0.0100",
  "reconciliation_mode": "grouped_by_key",
  "key_normalization": [
    {
      "casefold": true,
      "collapse_whitespace": true,
      "remove_punctuation": true,
      "strip_leading_zeros": false
    },
    {
      "casefold": false,
      "collapse_whitespace": false,
      "remove_punctuation": false,
      "strip_leading_zeros": true
    }
  ],
  "comparison_fields": [
    {"file_a": "Department", "file_b": "Cost Center"},
    {"file_a": "Currency", "file_b": "Currency Code"},
    {"file_a": "Posting Date", "file_b": "Document Date"}
  ],
  "one_to_many_policy": null
}
```

| Profile schema | Loaded reconciliation mode | Loaded normalization | Secondary comparisons |
| --- | --- | --- | --- |
| Version 1 | Unique records | All rules off | None |
| Version 2 | Stored mode | All rules off | None |
| Version 3 | Stored mode | Stored ordered per-component rules | None |
| Version 4 | Stored mode | Stored ordered per-component rules | Stored ordered pairs |
| Version 5 | Stored mode, including bounded | Stored ordered per-component rules | Stored ordered pairs |

Current downloads always use version 5, including `comparison_fields: []` when
none are configured. Versions 1–3 explicitly clear existing secondary selections.
Versions 1–4 load with no bounded policy and cannot select bounded mode. Version 4
retains comparisons. Version 5 requires the exact policy ID for bounded mode and
`null` for legacy modes. Unknown IDs, policy objects or custom limits are rejected.
The `key_normalization` array has exactly
one object per ordered key pair, each containing exactly the four documented
boolean fields. All-false rules canonicalize to `None` on load and restore every
checkbox to off. Version 1 has neither mode nor normalization fields. Version 2
has mode but no normalization field. Current modes are `"unique"`,
`"grouped_by_key"`, or `"bounded_one_to_many"`.
Tolerance is a JSON string parsed directly with the monetary grammar. JSON
numeric tolerances are rejected. Invalid JSON, duplicate or unknown fields,
unsupported formats or versions, non-boolean flags, component-count mismatches,
blank or repeated key selections, invalid amount names, incomplete/repeated
secondary selections, same-side amount/secondary overlap, and invalid or negative
tolerance are rejected with a concise message. Key/secondary overlap is allowed.

The [profile schema version](compatibility.md) is independent of the app release.

## Supported inputs

- Each input may independently be comma-delimited UTF-8 CSV (optional BOM) or
  `.xlsx`. TallyDiff supports CSV ↔ CSV, CSV ↔ XLSX, XLSX ↔ CSV and XLSX ↔ XLSX.
  Header names and selections are exact. Header-only inputs are valid.
- One or more explicitly paired key columns in the same logical order, and one
  amount column per file, with zero or more ordered secondary pairs. By default,
  matching trims surrounding key whitespace
  only. Optional per-component rules are described under [key normalization](#key-normalization).
- U.S.-style amounts such as `1200.00`, `1,200.00`, `$1,200.00`, `-1200.00`, and
  `(1,200.00)`. Quote CSV fields containing commas. All decimal places are retained.
- Invalid encoding, malformed CSV, missing fields, blank keys, invalid headers,
  or invalid amounts block the run with file/record/column context where available.
  The app's discovery pass profiles every data row and reports invalid candidate
  values as advisory evidence. Structurally malformed sources fail before mapping.
  Reconciliation validates every selected field. The header-inspection Python
  APIs remain header-only and do not replace either validation pass.

See the [monetary grammar](python-api.md#monetary-text-grammar) for the full accepted syntax.

## XLSX worksheet and cell policies

Upload an ordinary, unencrypted **.xlsx** workbook with text column names in
**worksheet row 1** and structured data underneath. A workbook with one ordinary
worksheet selects it automatically. With multiple worksheets, select one explicitly.
TallyDiff never guesses by name or uses Excel's active-sheet setting. Names are
shown exactly, in workbook order, including hidden/very-hidden worksheets.
Chartsheets are not reconciliation worksheets. Only the selected sheet is ingested.
Changing a worksheet clears mappings, results, and the exception download.

Two input limits apply before reconciliation.

| Limit | What counts |
| --- | --- |
| 256 MiB per workbook | The sum of uncompressed sizes declared by all ZIP entries, including hidden sheets, images and other parts. |
| 2,097,152 data cells on the selected sheet | Data rows multiplied by header width. Blank fields count. The header and trailing empty rows do not. |

If a workbook is too large, export the selected sheet on its own or remove
unused columns. Keep the original files for any saved review. A fresh export
changes the bytes required to [resume an earlier review](compatibility.md).
These checks cannot predict how much memory a run or report will need.

Use unique worksheet names and a clean Excel export. Duplicate ZIP entries,
repeated or out-of-order rows or cells, and cell references pointing to a
different row block the read. TallyDiff uses the physical rows even if the
declared worksheet dimensions are wrong.

Headers must be nonblank, unique text, matched exactly. Numeric/date/formula
headers, merged-header interpretation, multiple header rows, and arbitrary layouts
are unsupported. Empty cells after the last header name are unused columns.
Any populated data beyond the named columns blocks ingestion. Trailing wholly
empty rows, including format-only rows, are ignored. A wholly blank row inside
the populated data region blocks ingestion with its row number. Partially populated
rows remain subject to required-key and amount validation. They are never dropped.

**Amounts**

Numeric cells that openpyxl reads as int or float must be finite. TallyDiff
converts them through Python's shortest deterministic decimal text with
`Decimal(str(value))`. For example, `100` becomes `100`, `100.01` becomes `100.01`,
and `-42.5` becomes `-42.5`. TallyDiff preserves the decimal value represented by that
openpyxl value. It does not reconstruct Excel's underlying binary representation
or recover precision already lost in the workbook. No `Decimal(float)` conversion
occurs. Text amounts use the same strict monetary grammar as CSV, including
`$1,200.00` and `(42.50)`. Blank, boolean, error, date/time, and non-finite amounts
block ingestion.

**Keys**

Ingestion retains leading zeroes, case, internal whitespace, and punctuation
in text keys, trimming surrounding whitespace. Optional engine normalization acts
on matching keys afterward and never rewrites this source evidence. Finite numeric keys become
canonical decimal text without locale formatting, exponent notation, or insignificant
fractional zeroes. Numeric `123` remains `"123"`, even with a `000000` number format.
Text `"000123"` remains a different key by default. Store identifiers as **text** in Excel
when leading zeroes matter. Date/datetime/time keys use stable ISO text as exposed
by openpyxl. A date-formatted serial can appear as a datetime ending in
`T00:00:00`. Keep source types consistent when matching dates across exports.
Blank, boolean, Excel error, formula, and duration keys are rejected.

**Formulas**

Workbooks load read-only with `data_only=False`. A formula in any
selected key, amount, or secondary cell blocks ingestion with File A/B, worksheet,
row, and column context. Export or paste those reconciliation fields **as values** first.
TallyDiff never evaluates formulas or uses cached results. Selected secondary
Excel error cells are also rejected. Formula-looking CSV strings remain ordinary
exact evidence. XLSX formula cells must first be exported/pasted as values.
Ordinary formulas in unselected evidence columns are retained as formula text.

**Evidence**

XLSX evidence uses **source cell values** independent of Excel's display
format. It includes original text, numeric decimal text, ISO date/time text,
`TRUE`/`FALSE`, formula/error text, and empty strings for blank cells. Duration
values in unrelated evidence columns use their textual duration representation.
Number formats never infer currency, add commas/currency signs, restore leading
zeroes, invent trailing zeroes, round, or quantize amounts. For example, a cell
with underlying `1234.5` and display format `$#,##0.00` retains `1234.5`.
Styles, colors, comments, and calculated formula values are not preserved.

XLSX source references use **actual worksheet row numbers**, with headers in
row 1 and data starting in row 2. CSV references count logical records, so multiline fields do not
advance the source number. Keep the original workbook and selected sheet with
any exception report to locate its evidence.

Processing is local and in memory using openpyxl. Excel/LibreOffice are not
required. Legacy `.xls`, macro-enabled `.xlsm`, templates, encrypted workbooks,
formula calculation, table/pivot interpretation, named ranges, and reconciling
multiple sheets at once are unsupported. The exception download remains CSV.
Use **Prepare XLSX** on **Results** for a complete workbook.
Schema version 5 profiles store mappings, tolerance, mode, per-component
normalization, ordered secondary pairs and the bounded policy ID independently
of input format, filename or sheet.
Valid versions 1–3 load with zero comparisons and version 4 retains comparisons.
Versions 1/2 also load with normalization off.

## Correctness and traceability

| Category | Unique records | Group by matching key | Bounded one-to-many |
| --- | --- | --- | --- |
| Exact match | One row on each side with equal amounts. | Both sides present with equal key totals. | Ordinary exact pair, or unique full subset requiring review. |
| Within tolerance | One row on each side with a nonzero absolute delta at or below tolerance. | Both sides present with a nonzero absolute key-total delta at or below tolerance. | Ordinary one-versus-one only. |
| Amount mismatch | One row on each side with an absolute delta above tolerance. | Both sides present with an absolute key-total delta above tolerance. | Ordinary mismatch, or accepted subset with any residual rows. |
| File A only | One File A row and no File B row. | One or more File A rows and no File B rows, even with a zero net amount. | One File A row and no File B row. |
| File B only | One File B row and no File A row. | One or more File B rows and no File A rows, even with a zero net amount. | One File B row and no File A row. |
| Duplicate / ambiguous | More than one row on either side. All rows need review. | Never emitted. Every key group is compared by presence and totals after preflight. | Any unresolved analyzed group, including ineligible, singleton-only, no-exact and bounded searches. |

In Unique records mode, duplicates take precedence over other categories, even
when amounts agree or offset to zero. Grouped mode checks presence before totals.
No mode silently discards source rows. Bounded inference is explicit and review-required.
Primary categories describe amount/presence/ambiguity independently of secondary
status. Exact and within-tolerance groups may still require secondary review.
Counts represent key groups, while the evidence panels retain every source row.
A missing side shows an em dash in the table and a blank amount in the export.
A present zero-dollar record shows its actual Decimal amount, such as `0.00`.

On every run, the engine accounts for each row and checks that all deltas sum to the control difference.

```text
File A control total - File B control total = sum of all finding deltas
```

Independent [validation](validation.md) also checks how exceptions and accepted variances divide that difference.

```text
Control difference = sum of exception deltas + net accepted variance
```

Monetary text is parsed directly to `Decimal`. XLSX numeric cells first convert
from openpyxl's int/float value through decimal text, as described above. All
subsequent arithmetic uses exact `Decimal`, without rounding or quantization.
Tolerance changes classification only. Findings are sorted by key, and evidence
by source record number. Cell-value evidence is preserved in immutable snapshots.
XLSX source numbers are actual worksheet rows. In CSV, the header is record
**1** and the first data record is **2**. Quoted multiline fields belong to
a single record, so the record number can differ from the physical line number.

## Exception review controls

Use these controls to change which exceptions appear in the table.

- **Search matching keys** finds a case-insensitive substring within any key
  component of the completed matching key, which may already be normalized.
  Surrounding search whitespace is ignored. Search adds no key transformations,
  fuzzy matching, or regular-expression interpretation.
- **Exception categories** always offers amount mismatch, File A only, File B only,
  and duplicate / ambiguous groups. Exact match and Within tolerance are added
  when such review-required groups exist, including accepted inference. All options start selected.
  Selecting none shows no exceptions.
- **Has secondary field mismatch** appears for configured comparisons and defaults
  to off. When enabled it hides primary-only and NOT_COMPARABLE-only exceptions.
- **Minimum absolute delta** defaults to `0` and includes the boundary. Blank
  means zero. Invalid or negative input shows an error without clearing the
  completed reconciliation. Zero includes exact-amount secondary exceptions. Any
  positive minimum hides their zero delta. This filter does not change amount tolerance.
- **Exception sort order** defaults to ascending matching key, with absolute delta
  options largest or smallest first. Equal absolute deltas use the key as a
  deterministic tie-breaker.
- **Review disposition** separately filters Unreviewed, Needs follow-up, and
  Review complete items. Workflow progress counts always cover all exceptions,
  independently of this filter and the financial category filters.

**Showing X of Y exception groups** distinguishes displayed and total counts. A view
with no matches leaves the completed result available. Selecting any visible row
opens structured comparison details and every original source row for that
finding, including multi-row groups. Changing a review view clears its row selection.
Exact grouped totals and accepted variances retain separate evidence tables.
Analyzed evidence also shows the parent anchor, selected subset, residual rows,
ambiguity witnesses, reason, counters and completeness, while retaining both
complete original source tables.

Review controls and evidence selection do not change configuration identity,
profiles, reconciliation metrics, control totals, or the exception download.
**Download exception report always contains all exceptions**, including those
hidden by the current search or filters.

## Analyst review workflow

Review items are exactly the completed reconciliation's **exceptions**, in all
three modes. Clean exact matches and accepted tolerance findings without a
secondary mismatch or accepted inference are outside review scope. Inferred
Exact matches and secondary-only exceptions are included, even with zero delta.
Each item starts **Unreviewed**. An analyst can mark it **Needs follow-up** or
**Review complete** and attach an optional plain-text note.

Disposition and notes never change category, delta, source evidence,
correspondence analysis, exception membership, tolerance treatment, or control
totals. **Review complete** tracks workflow progress only. It confers no
accounting authority or approval. Notes never affect the reconciliation.
Progress covers all exceptions. The disposition filter is separate from
financial category filters.

**Save a note before switching rows.** Leaving the **Analyst note** field
does not save its contents. Dispositions save independently and retain the
last committed note. Each note accepts up to **16,384 UTF-8 bytes**.

- **Save note** commits a valid note to the local session.
- **Prepare review downloads** commits the current valid note and prepares
  a snapshot of all exceptions, including those hidden by filters.
- If a submitted note is invalid, you can edit it after reading the error.
  The committed note stays unchanged. TallyDiff refuses to prepare a new
  snapshot and keeps the previous downloads available.
- A later committed edit clears prepared review downloads. Prepare them
  again to include your changes.

The original **Download exception report** remains the deterministic
reconciliation artifact. **Download reviewed exception report** saves
`tallydiff_reviewed_exceptions.csv`, preserving the original columns and appending
**Review disposition** and **Review note**. Every nonempty note receives the
literal `Note: ` prefix in CSV. JSON retains the exact note. Existing
source-evidence cells are **not spreadsheet-sanitized**, and reviewed CSV is not
a universal spreadsheet-safety guarantee. Follow the [CSV import guidance](#exception-report).

**Download review session** saves `tallydiff_review_session.json`, format
`tallydiff-review-session`, **version 1**, with the full exception population.
To resume, rerun the equivalent reconciliation, upload that JSON, then explicitly
click **Apply review session**. Upload alone applies nothing. Apply validates the
whole document before replacing all annotations. It does not merge partial
reviews. The deterministic binding covers exact source bytes, input formats and
worksheets, configuration, and completed result evidence. Byte-identical renamed
inputs can restore after the equivalent rerun. Changed source bytes,
configuration, or result evidence are rejected. Review-session documents are
limited to **64 MiB**. If a valid session exceeds that limit on export, the
app offers only the reviewed CSV and explains how to retry. This fallback
does not apply to invalid notes, failed validation or mismatched inputs.

TallyDiff keeps uploads and reviews in the local session, with no automatic
database, cloud, browser or disk storage. Download the files you want to keep.
Saved sessions contain matching keys and analyst notes. Keep them private
when they contain sensitive business information. The
workflow provides no timestamps, history, authentication, or multi-user approvals.

## Exception report

**Download exception report** saves `tallydiff_exceptions.csv` for the complete
reconciliation result, including exceptions hidden by review controls. There
is one row per exception key group, including zero-delta ambiguous and one-sided
groups, exact-amount secondary mismatches and every accepted inference.
Exact/within-tolerance groups are excluded only when they have no secondary
mismatch or accepted inference. The UI offers no exception
download when there are no exceptions.
When accepted variance exists, exception-report deltas alone need not equal the
control difference. Add the net accepted variance shown in the UI to balance the totals.

Every export starts with `Category`, `Matching key`, `File A amount` and
`File B amount`, followed by `Delta (A - B)`, `File A records` and
`File B records`. Matching key components use
` / `, as in the table. With normalization active, these are normalized matching
keys. The original inputs and evidence retain original keys. Amounts and signed
deltas retain the application's exact
Decimal text. Missing-side amounts are blank. A present `0.00` remains `0.00`.

Configured comparisons append `Secondary differences`. The three columns
for each ordered pair are `Comparison N File A values — <A field>`,
`Comparison N File B values — <B field>`, and `Comparison N status`.
Values are exact UTF-8 JSON arrays of sorted distinct evidence strings, including
observed values for NOT_COMPARABLE findings. Status is `match`, `mismatch`, or
`not_comparable`. The secondary summary identifies only mismatching pair numbers
and names. Primary category labels and true financial deltas remain unchanged.

When any exported exception contains stored analysis, append **Correspondence
status** and **Correspondence evidence** after all secondary columns (or after
the seven base columns with zero comparisons). Ordinary rows have blank cells.
An export with no analyzed exceptions omits both columns. The status uses the
machine value, such as `unique_exact` or `bound_exceeded`. Compact, versioned
UTF-8 JSON evidence includes `schema_version: 1`, all eight policy fields, matching-key
array, status, nullable reason and sole-parent anchor, nullable accepted solution,
unassigned rows on each side, ordered ambiguity witnesses, planned/examined/reserved
counters and `search_complete`. Each physical reference has source, original
source-row ordinal, exact amount string and original key array. Each solution
has its amount and rows on both sides. Two witnesses prove ambiguity. A
singleton-only witness records the sole one-row candidate. Neither is accepted
correspondence. JSON object order and complete CSV bytes are deterministic.

Each side lists **all** participating source record numbers, separated by `; `,
including every duplicate. Keep the original input files, selected worksheet
names and the configuration shown in the UI. These references let you trace
a finding without duplicating every raw field in the report. A joined key
label cannot reliably reconstruct components that themselves contain ` / `.

Output is comma-delimited UTF-8 CSV without a BOM, with CRLF record endings and
standard quoting for commas, quotes, and embedded newlines. The UI-independent
`export_exceptions_csv(result)` API returns bytes. A result with no exceptions
produces a header-only CSV.

**Spreadsheet safety**

TallyDiff exports matching-key text as displayed, without
adding an apostrophe or tab prefix. Such prefixes would change identifiers for
downstream CSV consumers. This preserves traceability but means the report is
**not sanitized for spreadsheet formula execution**. Formula-like keys, including
values starting with `=`, `+`, `-`, or `@`, can be interpreted as formulas by a
spreadsheet. CSV quoting alone does not prevent this. Control characters and
locale-specific variants can also matter. See [OWASP's CSV injection guidance](https://community.owasp.org/attacks/CSV_Injection).

Do not open untrusted reports by double-clicking them in a spreadsheet. Use a CSV
reader, or import every column as text with formula evaluation disabled. Text
import also avoids losing leading zeroes or rounding long monetary values in the
spreadsheet. Numeric amount/delta cells are never prefixed or otherwise rewritten.

## Known limitations

- Each run compares **two files** with **one primary amount column per side**.
  CSV must be comma-delimited UTF-8 (optional BOM). Monetary text uses U.S.-style
  syntax. There is no locale inference, currency conversion, automatic sign
  correction or exchange-rate lookup.
- Discovery suggests bounded, deterministic mappings but never adopts them
  automatically or establishes accounting meaning. The UI skips automatic
  ranking above 1,024 column pairs. When ranking runs, top-eight seeds and
  at most 64 composite evaluations do not exhaust
  arbitrary key mappings. Evidence ranks and ties are not confidence estimates.
  Numeric identifiers can be amount candidates. Manual mapping/profile adoption
  remains explicit. Normalization is opt-in per
  component, with only the four documented deterministic rules. There is no fuzzy
  matching, typo correction, accent stripping, transliteration, phonetic matching,
  arbitrary regex transformation, date-normalization system beyond existing input
  semantics, manual equivalence/alias table, or normalization-collision override.
- Possible-key-difference inspection uses complete, unmatched, occurrence-one
  baseline composite keys and suppresses ambiguity. It does not establish record
  correspondence. Its 25,000 rows/file, 100,000 combined signatures, and 20 displayed
  pairs apply only to this diagnostic. TallyDiff discloses skipped, truncated
  and empty searches. Warnings and their absence do not
  validate a mapping or accounting correctness. Baseline evidence is not aware of
  optional key normalization.
- Grouped mode totals rows under the explicitly configured matching key. It does
  not infer row pairs, subset-sum matches, allocations, or one-to-many relationships
  beyond those explicit grouped key totals. Tolerance is one global **absolute**
  amount, with no percentage or per-row tolerance. TallyDiff does not determine
  accounting authority, make accounting decisions, or automate journal entries.
- Bounded one-to-many searches only a whole-key sole anchor against at most twelve
  physical candidates. It does not infer many-to-many matches, select anchors
  inside multirow sides, cross matching keys, use approximate subset equality,
  rank candidates with secondary evidence, or allocate residual amounts. Bounds
  disclose unsearched work. Limits are fixed and inference always needs review.
- Ordinary `.xlsx` is supported. Legacy `.xls`, macro-enabled `.xlsm`, templates,
  and encrypted workbooks are not. XLSX uses one ordinary worksheet with text
  headers in row 1. Selected key/amount/secondary formulas are rejected. Formulas are never
  recalculated and cached results are never used. Arbitrary layouts, merged
  headers, table/pivot interpretation, named ranges, and reconciling several
  worksheets at once are unsupported.
- XLSX evidence represents source cell values. Excel visual formatting, styles,
  comments, and calculated formula values are not reconstructed. Numeric Excel
  identifiers may already have lost leading zeroes before TallyDiff sees them.
  Store meaningful leading zeroes as text. Date/time keys use openpyxl's ISO
  representation and may differ from a text date export.
- Secondary comparisons use exact original evidence only. There is no secondary
  normalization, fuzzy/date-smart equivalence, occurrence-count checking, row
  pairing, cross-field association check, or secondary subtotal/allocation validation.
- Configuration reuse uses explicit schema-version-5 JSON profile downloads,
  with valid versions 1–4 supported. Versions 1–3 restore zero comparisons. Profiles require
  compatible columns and contain configuration only. There is no managed profile library, database,
  reconciliation history, accounting-system integration, authentication, or cloud
  collaboration/service. Run locally using the [launcher](launcher.md).
- Inputs, evidence, and reports are held in memory. There is no streaming
  reconciliation or large-file capacity guarantee. The [100,000-group
  validation](validation.md) measures a synthetic workload. It establishes
  neither a product limit nor a production performance guarantee. Large benchmark
  runs use CSV. Moderate integration fixtures exercise XLSX and mixed formats.
- CSV reports retain matching-key text and exact numeric strings. Import untrusted
  reports as text with formula evaluation disabled. CSV quoting does not prevent
  spreadsheet formula execution. Composite-key labels joined with ` / ` cannot
  reliably reconstruct components. Use original inputs and source references.

No real or confidential financial data should be committed to this repository.
This repository intentionally has no software license. Licensing remains the owner’s decision.
