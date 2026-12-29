# TallyDiff

**TallyDiff** compares two structured financial exports locally
and explains which matching key groups account for their difference. Pair key columns, such as
vendor and invoice number, then compare unique records or explicitly aggregate
all rows sharing each key, or review bounded one-to-many correspondence.
Optional normalization handles known differences in
key representation while preserving every original source row as evidence.
Optional secondary fields compare additional evidence after keys are matched.

**TallyDiff v0.9.0** adds a guided workflow, offline HTML summaries, Excel
workbooks, a built-in example and a local launcher. Reconciliation rules
are unchanged from v0.8.0.

[Quick start](#quick-start) · [Try an example](#sample-workflow) ·
[More demos](docs/demo.md) · [Choose a report](#reports-and-downloads)

The current tagged release is [v0.9.0](https://github.com/owencchapman24/tallydiff/tree/v0.9.0).
For the v1.0 development work, see the [release audit](docs/v1-readiness.md),
[reconciliation rules](docs/reconciliation.md) and
[saved-file compatibility plan](docs/compatibility.md).

## What you can compare

- **CSV and XLSX inputs**, including CSV ↔ XLSX in either direction. Select one
  worksheet per workbook; multiple worksheets require an explicit choice.
- **Reconciliation Discovery (v0.8.0)** profiles source columns, suggests
  deterministic key/amount mappings for explicit adoption, and provides advisory
  selected-configuration and possible-key-difference diagnostics.
- **Three reconciliation modes**: **Unique records** keeps duplicate keys ambiguous;
  **Group by matching key** compares key totals without inferring individual
  row correspondence; **Bounded one-to-many** searches exact physical-row subsets
  under a fixed policy and requires review of every accepted inference.
- **Absolute amount tolerance**, defaulting to zero. Accepted nonzero differences
  keep their primary **Within tolerance** category. Differences without a secondary
  mismatch are accepted in a separate review table.
- **Optional ordered secondary comparisons** with asymmetric File A ↔ File B
  column names. Exact original-evidence differences require review, including
  groups whose financial delta is zero.
- **Opt-in normalization per key component**: Unicode casefolding, whitespace
  collapse, punctuation removal, and ASCII leading-zero removal. Every rule starts
  off; same-file normalization collisions block all three reconciliation modes.
- **Reusable mapping profiles** for ordered key pairs, amount columns, tolerance,
  mode, normalization, secondary mappings, and the bounded policy identifier.
  Current downloads use schema version 5; valid versions 1–4 migrate explicitly.
- **Exact Decimal arithmetic and original evidence**. XLSX numeric cells first
  convert through decimal text; Excel display formatting is not reconstructed.
  Formulas and Excel errors in selected key, amount, or secondary fields block ingestion.
- **Analyst review workflow** with dispositions, optional plain-text notes,
  progress counts, and explicitly saved resumable review sessions. Key search,
  category, minimum-delta, secondary-mismatch, and disposition filters support review.
- **Complete exception CSV export**, independent of review filters, with every
  review-required group and its complete source references. Accepted variance
  remains outside this report.

Equal totals alone never imply a reconciliation. TallyDiff reports differences;
it does not decide which source is authoritative. See [known limitations](#known-limitations)
and [XLSX cell policies](#xlsx-worksheet-and-cell-policies) before preparing exports.

TallyDiff v0.7.0 introduced analyst review while retaining bounded correspondence and
mapping-profile schema v5. Review-session JSON uses its independent schema v1.

## Quick start

**Windows development preview** — Extract the entire ZIP and double-click
**Start TallyDiff.cmd**. Keep the window open while you work. See the
[first-run guide](docs/launcher.md) for the setup prompt and sample review.
The v0.9.0 release uses the terminal instructions below.

From the project folder, use [uv](https://docs.astral.sh/uv/) to start
TallyDiff with Python **3.12+** and the locked dependencies.

```bash
uv run --locked tallydiff
```

Open <http://127.0.0.1:8501>. Press **Ctrl+C** in the terminal when finished.
See the [launcher guide](docs/launcher.md) for a different port, the
`python -m tallydiff` command and running from an installed wheel.

The launcher binds to this computer and disables Streamlit usage telemetry.
The first install needs network access. TallyDiff keeps uploaded data and
results in the local session. Download anything you want to keep before
closing or refreshing the page.

| Tab | What to do |
| --- | --- |
| **Files** | Choose the two exports or try the built-in example. Select a worksheet if a workbook has several. |
| **Mapping** | Match keys and amounts manually, inspect suggestions, or reuse a saved profile. Expand secondary comparisons for extra checks. |
| **Run** | Check both sets of columns, choose a mode and tolerance, and read any warnings before running. |
| **Results** | Review totals, trace exceptions back to source records, save notes and prepare reports. |

You can revisit a tab without losing your selections. Changing a source or
worksheet resets the mapping. Save a review session before editing inputs or
configuration because edits can clear the current result and its review.

## Sample workflow

The files in `sample_data/` contain only synthetic records.

For a quick first run in the development preview, choose **Try sample files**
→ **Continue to mapping** → **Use sample columns** → **Continue to run** →
**Run reconciliation**. Expect **+245** and **three exceptions**. The shortcut
applies only to the built-in example. To inspect the columns and choose the
mapping yourself, follow the full walkthrough below.

1. On **Files**, turn on **Try sample files**. Alternatively, upload
   `sample_data/file_a.csv` as **File A** and `sample_data/file_b.csv` as **File B**.
   Choose **Continue to mapping**. When resuming a saved review, use the same
   source as before. A checkout with different line endings changes the bytes.
2. Open **Explore mapping suggestions and column profiles** and expand
   **File A column profile** and **File B column profile**. Each sample has three
   data rows and three columns. Profiling does not execute reconciliation.
3. Review **Key candidate evidence** and **Amount candidate evidence**. Candidate
   order is evidence ordering, not proof of the intended accounting mapping.
4. Choose the exact key and amount pairs below in **Key mapping candidate** and
   **Amount mapping candidate**, then click **Use selected key mapping** and
   **Use selected amount mapping**. Alternatively, select them manually; use
   **+ Add key field** for the second pair. Initial mapping selectors are empty;
   merely selecting a discovery candidate does not apply it.

   | Selection | File A | File B |
   | --- | --- | --- |
   | Key field 1 | Vendor ID | Supplier |
   | Key field 2 | Invoice Number | Invoice Ref |
   | Amount | Invoice Amount | Gross Amount |

5. Choose **Continue to run**. Open **Key overlap, duplicate counts and amount coverage**
   for the selected mapping. The sample has three eligible key rows per side,
   two distinct overlapping keys, and no duplicate excess. Candidate amount
   totals are **2550** and **2305**; these are diagnostics, not mapping authority.
6. Optionally expand **Inspect possible key differences** and click the button
   inside. The sample's two unmatched keys differ
   in both components, so no qualifying candidates are identified. That does not
   verify the data or mapping.
7. Leave **Reconciliation mode** at **Unique records** and **Amount tolerance** at
   its default `0`, leave secondary comparisons unconfigured, then click
   **Run reconciliation**.
   Expect File A total **2550**, File B total **2305**, and net difference **+245**. The four key groups are:

   | Matching key | Category | Delta (A - B) |
   | --- | --- | --- |
   | V001 / 1042 | Amount mismatch | +45 |
   | V002 / 1043 | Exact match | 0 |
   | V003 / 1044 | File A only | +500 |
   | V004 / 1045 | File B only | -300 |

8. Select **V001 / 1042** in the exception table. Both evidence panels show
   source record **2**, including the original amounts **1250** and **1205**.
   Set **Analyst disposition** to **Needs follow-up** and optionally enter an
   **Analyst note**. Click **Save note** to commit it, or **Prepare review downloads**
   to commit the current valid note and prepare both review files in one action.
   Click **Download exception report**. The CSV contains exactly the three
   exception groups above, with blank amounts for the missing sides.

   Click **Prepare review downloads**, then **Download reviewed exception report**
   or **Download review session**. To resume later, rerun the equivalent
   reconciliation, open **Resume a saved review**, upload the JSON and click
   **Apply review session**.

The pair order defines the composite key. Incomplete mappings or repeated key
column selections disable reconciliation. A changed file or worksheet resets
mappings, including secondary selections; any file, worksheet, mapping, mode,
tolerance, or normalization change clears the result and download until you run
again. Review controls and evidence selection preserve the current result.

Discovery does not change these expected financial results. Only the analyst's
selected configuration is passed to reconciliation.

Try [two demos with equal totals](docs/demo.md) to see a cost-center mismatch
and an invoice paid in two parts.

## Reports and downloads

On **Results**, choose **Prepare HTML** or **Prepare XLSX**, then download the
file. Both formats cover every finding, including clean matches. They also work
for header-only inputs. Filters only change the table on screen.

| What you need | File | Contents |
| --- | --- | --- |
| A printable summary | HTML | Totals, configuration, categories, findings and source references. Opens offline. |
| A detailed workbook | XLSX | Summary, configuration, findings, original source fields and optional analyst review. [Workbook limits](#xlsx-reporting) apply. |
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

**Discovery advises; it never changes reconciliation truth.** The UI
analyzes both valid uploads before mappings are selected. XLSX discovery uses the
chosen worksheet; a multi-sheet workbook requires an explicit choice. Discovery
never adopts a mapping, normalizes source values, runs reconciliation, or creates
financial findings by itself.

### Pre-configuration profiles

**Discovery — advisory**, under **2. Map columns**, shows row/column counts and
expandable per-column profiles: blank rows, distinct nonblank evidence,
key-eligible rows, distinct baseline keys, duplicate excess, amount-parseable
rows, and candidate amount totals. Whitespace-only evidence counts as blank;
other evidence strings retain their original input representation. Baseline key
candidates use existing ingestion conversions, including surrounding-whitespace
trim and XLSX numeric/date conversion, before optional key normalization.

A candidate total is an exact Decimal sum only for a nonempty column whose every
row parses under the existing [amount semantics](#monetary-text-grammar).
**—** means unavailable, including empty tables or any invalid/blank amount.
Candidate-invalid values remain advisory during discovery; structurally malformed
CSV/XLSX sources fail visibly. Selected fields still undergo normal validation
when Run is clicked. Parseability and totals do not establish accounting meaning;
numeric identifiers can also parse as amounts. No duplicate source rows are dropped.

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
cardinality. Ratios are exact; undefined ratios rank below defined ratios.
Source-column order makes equal evidence deterministic without resolving its tie.
Header comparisons casefold names and split on nonalphanumeric boundaries; they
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
remain explicit; their order does not establish amount semantics.

Selecting **Key mapping candidate** or **Amount mapping candidate** only selects
an advisory row. Apply it with **Use selected key mapping** or **Use selected amount
mapping**. Key adoption replaces the selected key pairs and resets their
normalization rules to default **OFF**. Amount adoption changes only the selected
amount columns. Neither action runs reconciliation; existing configuration-change
and result-invalidation rules still apply. Manual edits and explicitly applied
mapping profiles remain authoritative until the analyst explicitly changes or
adopts another mapping. Suggestions never overwrite them automatically.

### Selected-configuration diagnostics

With a complete valid column mapping, **Configuration diagnostics — advisory**
appears under **3. Run reconciliation**, before **Run reconciliation**. It describes
the currently selected mapping, even when it differs from the suggestion leader.

An eligible key row has every selected component present under baseline semantics.
Each side's overlap numerator counts its eligible physical rows whose complete
key occurs in the opposite file; its denominator is that side's eligible rows.
Eligibility uses eligible rows divided by all data rows on the affected side.
**Duplicate excess** is `eligible rows - distinct complete baseline keys`: rows
beyond the first occurrence of each key, not the number of distinct duplicated keys.

Warnings identify:

- No eligible baseline key rows on an affected nonempty side.
- Zero distinct baseline overlap when both sides have eligible rows.
- Nonzero but very low overlap, **strictly below 10% on both sides**.
- Poor eligibility, **strictly below 90%** on an affected nonempty side.
- Duplicate excess in **Unique records** mode, without choosing a different mode.
- Incomplete selected-amount parseability, shown as parseable rows / total rows.

Overlap and duplicate evidence precede optional normalization and are independent
of amount tolerance. Zero baseline overlap does not prove that normalized keys
cannot match. A warning does not prove the configuration is incorrect, and no
warnings does not verify accounting correctness. These warnings add **no new
Run-blocking conditions**; existing mapping, ingestion, and normalization checks
still apply.

### Possible key differences

With a complete valid mapping and at least **two selected key components**, click
**Inspect possible key differences** in the subordinate **Possible key differences
— advisory** section under **3. Run reconciliation**. This search is explicitly
requested, not rerun automatically for every widget change.

It identifies unmatched baseline composite keys that agree exactly on every
selected component except one. For example, File A `("Vendor-17", "INV-002")`
and File B `("Vendor-17", "INV-003")` share a vendor string. This is factual
evidence to investigate, not verified correspondence:

> These are possible key differences, not verified matches. Agreement on the other selected components does not establish that the records represent the same transaction.

Exact complete-key matches and incomplete keys are excluded. Only keys occurring
exactly once within their source can be displayed. Repeated keys remain in source
evidence and can suppress ambiguous relationships. Multi-key cross-file signature
groups and keys with multiple possible partners are suppressed rather than paired
arbitrarily. Results sort by differing component index and original complete keys,
without similarity or confidence ranking.

The read-only table preserves complete original baseline key strings as JSON
arrays, with explicit quoting/escapes, and shows the differing component and exact
shared-component evidence. Baseline strings already reflect normal input
conversion; they are not reconstructed Excel display formatting. No fuzzy matching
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
selected component omitted; the combined count includes both files and repeated
distinct keys retained as ambiguity evidence. Row limits are checked before key
counting, and the signature budget before signature-index construction. The search
does not compare every File A key against every File B key.

An **evaluated search with zero qualifying candidates** is different from a search
**not evaluated because a resource limit was exceeded**. If an evaluated search
has more than 20 qualifying candidates, only its first 20 are displayed and the
**exact qualifying count** is retained with explicit truncation disclosure. Neither
an empty result nor a skipped search validates the data. These bounds apply only
to this diagnostic, not to the entire reconciliation engine.

### Session caching and privacy

Discovery caches are local to the current Streamlit session, not persistent
databases or shared services. They retain current per-source snapshots, current
source-pair suggestions, current selected-configuration evidence, and the current
explicitly requested key-difference result, not a history of prior configurations.
Relevant facts are reused across ordinary mapping reruns and unrelated controls.

Source discovery identity includes **source role, exact input bytes, input format,
and selected worksheet**, intentionally excluding filename. Uploading identical
multi-sheet XLSX bytes under a different filename preserves worksheet selection
and source/suggestion reuse. Different workbook bytes require a fresh explicit
choice for multi-sheet workbooks; a single worksheet is selected automatically.
Existing upload events still reset manual mappings and completed results.
Dependent caches replace or clear stale evidence when sources, worksheets, or
relevant selections change; invalid sources/mappings cannot present old facts as
current. Requested key-difference output depends on the ordered selected key pairs,
not amount mapping, tolerance, mode, or normalization, and requires a valid current
configuration before display. A changed key mapping hides it until requested again.

Filename is **not** excluded from every application identity: completed-result
identity and review binding have their own rules described under
[Architecture](#architecture). Mapping profiles save configuration, not discovery
evidence or suggested candidates. Uploaded records stay in the local session;
save downloads deliberately, and never commit real or confidential financial
records to GitHub.

## Reconciliation modes

**Unique records** is the default. Exactly one source row on each side is eligible
for an exact, tolerated, or mismatched comparison. More than one row on either
side makes the entire matching-key group **Duplicate / ambiguous**, even when totals
agree, offset to zero, or the other side is absent. All rows remain visible.

**Group by matching key** totals every row sharing the explicitly mapped composite
key independently on each side, then compares those totals. For example, File A
rows of `100` and `200` versus a File B row of `300` form an exact group. This
supports one-to-many, many-to-one, and many-to-many key groups without guessing
row pairs. Presence takes precedence over net amount: a zero-net group with no
File B rows remains **File A only**, and vice versa.

**Key-total agreement does not establish individual-row correspondence.** Grouped
mode performs no subset-sum search, allocation, or inferred many-to-many matching.
The result discloses its mode and keeps this disclaimer visible. Its **Grouped
exact key totals** table offers selectable evidence only for exact findings with
multiple source rows on at least one side and no secondary mismatch. The overall
**Exact match** count still includes one-to-one exact findings. All counts
represent key groups, not rows.

**Bounded one-to-many** analyzes the entire matching-key group only when one side
has exactly one row, the **sole anchor**, and the other has multiple candidate
rows. Either File A or File B may be the anchor. It searches nonempty subsets
with **exact Decimal equality**, preserving physical row identity: equal-valued
rows are separate choices. Singleton solutions compete with multirow solutions;
a unique singleton is reported as **SINGLETON_ONLY** and is never promoted to an
accepted one-to-many inference. Ordinary one-versus-one groups retain the usual
exact/tolerance/mismatch rules.

An accepted solution must be unique and contain at least two candidate rows.
All parent rows remain evidence. A full subset has primary **Exact match**;
any residual row makes the parent **Amount mismatch**, even if the residual amount
falls within tolerance. **Every accepted inference requires
review**, including exact, signed-credit and zero-anchor solutions. Unresolved
duplicates stay **Duplicate / ambiguous** with an explicit analysis status.
Amount consistency does not establish accounting authority or business validity.

| File A | File B | Bounded outcome |
| --- | --- | --- |
| `300` | `100, 200` | Unique full subset; Exact match; review required |
| `300` | `100, 200, 50` | Unique subset with residual `50`; Amount mismatch; review required |
| `300` | `100, 200, 150, 150` | Two exact physical subsets; ambiguous; no accepted allocation |
| `300` | `300, 100, 200` | Singleton rival competes with a pair; ambiguous |
| `300, 50` | `100, 200` | Both sides have multiple rows; not eligible |
| `0` | `150, -150` | Unique signed pair; Exact match; review required |
| `0` | `0, 0` | Two physical singleton rivals; ambiguous |

The fixed **exact_unique_v1** policy permits **12 candidates** (at most **4,095**
nonempty combinations per key), **1,000,000 planned combinations per run**, and
**two retained ambiguity witnesses**. Groups are processed in sorted canonical-key
order. Each eligible search reserves its entire planned cost before examination;
early ambiguity still charges that full reservation. The first eligible group
whose cost cannot fit records **RUN_BUDGET_EXHAUSTED**; all later searchable
groups remain unsearched, even if individually cheaper. Structural exclusions
and the **CANDIDATE_ROW_LIMIT** keep their own reason and reserve no work.
Bounded or unsearched results preserve every row and explicitly disclose their
limit; they do not prove that no exact subset exists. Two witnesses establish
ambiguity; singleton-only analysis retains its sole one-row witness. Witnesses
are never accepted allocations. Secondary fields cannot choose,
rank or disambiguate monetary subsets.

Normalization and collision safety preflight apply before any mode matches
or groups rows. Distinct same-file original keys cannot be combined by normalization.

## Key normalization

Each ordered key pair has its own **Key N normalization** controls. All four rules
start **off**. A selected rule applies identically to that component in File A
and File B; other components keep their own settings. With every rule off,
matching retains the existing input conversion and surrounding-whitespace trim,
with case, internal whitespace, punctuation, and leading zeroes significant.

Enabled rules always run in this fixed order, independent of checkbox click order:

1. **Ignore letter case** uses Unicode `str.casefold()`: `Straße` and `STRASSE` become
   `strasse`. It does not strip accents or transliterate text.
2. **Collapse whitespace** trims surrounding Unicode whitespace and replaces
   each internal run of Unicode whitespace with one ASCII space.
3. **Ignore punctuation** removes characters whose Unicode category starts
   with `P`. Symbols such as currency signs, mathematical symbols, and emoji remain.
4. **Ignore leading zeros** applies only to a nonempty component containing
   ASCII digits `0`–`9` exclusively. It removes leading zeroes and maps all-zero
   strings to `0`. It does not parse integers, floats, or Decimals.

For example, enabling punctuation removal and leading-zero removal changes
`-001` to `1`: punctuation is removed first. Non-ASCII digits, decimal points
without punctuation removal, signs without punctuation removal, and mixed
letters/digits do not qualify for the digits-only rule.

With all four rules enabled on the vendor component and only leading-zero
removal on the invoice component:

| Source | Original vendor | Original invoice | Matching key |
| --- | --- | --- | --- |
| File A | `Vendor-000123<TAB>West` | `000001042` | `vendor000123 west / 1042` |
| File B | `VENDOR000123   WEST` | `1042` | `vendor000123 west / 1042` |

Here `<TAB>` denotes a tab in the source text. Original cell/field values and
`SourceRecord.key` remain unchanged; findings use the resulting matching key.
A component that becomes blank blocks the run with file, source row, component,
and original-value context.

**Distinct full original keys within the same file must never collapse to one
matching key.** Such a normalization collision blocks **all three** modes before
classification, even when the amounts agree. The collision diagnostic shows the
normalized key, distinct full original keys, every affected source row, and its
original evidence. There is no override. Repeated rows with the same full original
key remain ordinary duplicates: ambiguous in Unique records, or totaled in
Group by matching key. Different keys converging only across File A and File B
are allowed. A shared normalized component is not a collision when the complete
composite keys remain distinct.

Completed results disclose the exact rules used per component, including exact
components. Matching-key tables, search, sorting, and exports use the completed
matching keys; source evidence retains original values. Changing any rule clears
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
a pair deletes its selections; uploads and worksheet changes reset all mappings.

Comparison is exact on preserved deterministic **original evidence strings**,
without secondary normalization, fuzzy matching, numeric/date equivalence, case
conversion, or whitespace trimming. `100` differs from `100.00`, and composed and
decomposed Unicode differ. Blank evidence is a present `""` value. XLSX comparisons
use the existing cell-value conversion, including numeric decimal and ISO date
text; Excel visual formatting does not supply missing characters or zeroes.

- **Unique records:** evaluate equality only with exactly one row on each side.
  One-sided findings and duplicate/ambiguous groups report **NOT_COMPARABLE**,
  retaining their observed distinct values. This status adds no independent review
  requirement and does not claim a match; their primary category still requires review.
- **Group by matching key:** compare each field's **independent distinct-value set**
  across every source row. `Sales` versus `Sales, Sales` matches; `Sales, Sales`
  versus `Sales, Marketing` differs. Occurrence counts are ignored. Credits, zero
  lines, offsets, and blank values all contribute evidence. Both sides must be
  present; one-sided groups report **NOT_COMPARABLE** in this mode too.
- **Bounded one-to-many:** ordinary one-versus-one comparisons use normal exact
  secondary equality. Every analyzed duplicate-shaped group reports
  **NOT_COMPARABLE** for every configured field, even when whole-key distinct
  sets agree or a monetary inference is accepted. Sets retain all parent rows,
  including residuals. Secondary equality is not evidence of row correspondence.

**Grouped secondary equality establishes no row pairing, cross-field association,
secondary subtotal, or amount allocation.** If Department sets are both
`{Sales, Marketing}` and Currency sets are both `{USD, EUR}`, both comparisons
match even when departments and currencies are associated differently across
individual rows. It does not validate Department/Currency combinations.

Any **MISMATCH** requires review while leaving primary amount/presence categories
and every financial delta unchanged. For example:

| Evidence / result | File A / outcome | File B |
| --- | --- | --- |
| Amount | 1000 | 1000 |
| Department ↔ Cost Center | Sales | Marketing |
| Primary category | Exact match | |
| Financial delta (A - B) | 0 | |
| Review | Exception because the secondary field differs | |

A **Within tolerance** finding with a secondary mismatch is also an exception;
it contributes no accepted tolerated variance. Primary category counts retain
amount/presence meaning. **Secondary field differences** separately counts key
groups with at least one mismatch, excluding NOT_COMPARABLE-only groups.

Results disclose the ordered mappings and mode-specific comparison meaning.
Selecting a finding displays every comparison's field names, sorted distinct
values as JSON arrays, and status above all original source rows. `[]` means no
observed values; `[""]` means a present blank. Original evidence remains traceable.
If punctuation normalization joins keys `ACME-01` and `ACME01`, selecting those
identifier columns as secondary evidence still produces a mismatch. Matching-key
normalization never rewrites secondary evidence.

## Absolute amount tolerance

**Amount tolerance** accepts ordinary monetary text in the same units as the
selected amount columns. It defaults to `0`, requiring exact amount equality.
Negative, blank, malformed, and non-finite values block reconciliation. The
existing monetary grammar is used directly to construct a Decimal; no float
conversion or rounding occurs, and more than two decimal places are supported.

Tolerance applies to eligible keys present on both sides: single records in
Unique records mode, or complete key totals in Group by matching key mode. Exact
equality remains **Exact match**. A nonzero difference is **Within tolerance**
when `abs(A - B) <= tolerance` (inclusive); larger differences are **Amount
mismatch**. At tolerance `0.01`, `100.00` versus `100.01` is within tolerance with
a true delta of `-0.01`; `100.00` versus `100.02` remains an amount mismatch.
One-sided groups always require review, including zero-net grouped keys. Duplicate
/ ambiguous groups in Unique records mode remain exceptions regardless of tolerance.
In Bounded one-to-many, tolerance applies only to ordinary one-versus-one groups;
subset equality is exact and residual parents remain mismatches regardless of tolerance.

Within-tolerance findings **without a secondary mismatch** are accepted variances,
excluded from exceptions and their CSV report. A secondary mismatch keeps the
Within tolerance primary category but makes the group review-required. The
summary shows the tolerance used and the
Within tolerance group count. A separate **Within tolerance** table retains both
amounts, the actual delta, and selectable original source evidence. Its **Net
accepted variance (A - B)** is a signed sum: opposing deltas can cancel, while
the count and individual rows still expose every accepted difference.

With only exact matches and accepted differences, the app says **Reconciled
within configured tolerance**. The control totals and net difference always
include all true deltas; tolerance never zeroes, rounds, or hides arithmetic.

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
comparison mappings with exact directional column names, plus `one_to_many_policy`:
`"exact_unique_v1"` for bounded mode and `null` for the two legacy modes.
Limits and semantic switches are fixed by the application, not configurable in profiles.
It contains column names and configuration only: no source rows or values,
filenames or hashes, worksheet names, financial totals, findings, collision
evidence, timestamps, or machine-specific paths. Profiles stay local; TallyDiff
uses no external service, profile directory, database, account, browser storage,
or automatic filesystem writes. Saving is an explicit download to a location
you choose.

To reuse a profile:

1. Upload the new File A and File B exports (CSV or XLSX). Select worksheets
   for workbooks before applying a profile.
2. On **Mapping**, open **Reuse a mapping profile** and upload the JSON. Selecting it alone
   does not change the current configuration.
3. Click **Apply profile**. TallyDiff validates the entire profile and every
   required column on its configured side before changing any setting.
4. Check the restored key pairs, all normalization checkboxes, amount columns,
   mode, tolerance, and ordered secondary pairs, then click **Run reconciliation**.
   Applying a valid profile
   clears any prior result and exception download, even if its configuration is identical.
5. Edit any populated control normally if needed, and download a new profile
   when the new configuration is valid. Profiles never lock the controls.

Column names must match exactly on the correct side, including case and
whitespace. Extra columns and changed filenames or header order are allowed.
Profiles are format-agnostic: they contain no input type or worksheet name and
work with any CSV/XLSX combination exposing the required columns.
Missing or renamed required columns produce an error naming the unavailable
columns; nothing is partially applied or guessed. A rejected profile leaves the
current configuration and any completed result intact. Update mappings manually
when schemas change, then save a new profile.

Current profiles use UTF-8 JSON with schema version **5**. For an export with
these columns, a profile can include:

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
Versions 1–4 load with no bounded policy and cannot select bounded mode; version 4
retains comparisons. Version 5 requires the exact policy ID for bounded mode and
`null` for legacy modes; unknown IDs, policy objects or custom limits are rejected.
The `key_normalization` array has exactly
one object per ordered key pair, each containing exactly the four documented
boolean fields. All-false rules canonicalize to `None` on load and restore every
checkbox to off. Version 1 has neither mode nor normalization fields; version 2
has mode but no normalization field. Current modes are `"unique"`,
`"grouped_by_key"`, or `"bounded_one_to_many"`.
Tolerance is a JSON string parsed directly with the monetary grammar; JSON
numeric tolerances are rejected. Invalid JSON, duplicate or unknown fields,
unsupported formats or versions, non-boolean flags, component-count mismatches,
blank or repeated key selections, invalid amount names, incomplete/repeated
secondary selections, same-side amount/secondary overlap, and invalid or negative
tolerance are rejected with a concise message. Key/secondary overlap is allowed.

Package version **0.9.0** and profile schema version **5** are separate versions.

## Supported inputs

- Each input may independently be comma-delimited UTF-8 CSV (optional BOM) or
  `.xlsx`: CSV ↔ CSV, CSV ↔ XLSX, XLSX ↔ CSV, and XLSX ↔ XLSX are supported.
  Header names and selections are exact. Header-only inputs are valid.
- One or more explicitly paired key columns in the same logical order, and one
  amount column per file, with zero or more ordered secondary pairs. By default,
  matching trims surrounding key whitespace
  only; optional per-component rules are described under [key normalization](#key-normalization).
- U.S.-style amounts such as `1200.00`, `1,200.00`, `$1,200.00`, `-1200.00`, and
  `(1,200.00)`. Quote CSV fields containing commas. All decimal places are retained.
- Invalid encoding, malformed CSV, missing fields, blank keys, invalid headers,
  or invalid amounts block the run with file/record/column context where available.
  The app's discovery pass profiles every data row and reports invalid candidate
  values as advisory evidence. Structurally malformed sources fail before mapping;
  reconciliation validates every selected field. The header-inspection Python
  APIs remain header-only and do not replace either validation pass.

See the [monetary grammar](#monetary-text-grammar) for the full accepted syntax.

## XLSX worksheet and cell policies

Upload an ordinary, unencrypted **.xlsx** workbook with text column names in
**worksheet row 1** and structured data underneath. A workbook with one ordinary
worksheet selects it automatically. With multiple worksheets, select one explicitly;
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
changes the bytes required to [resume an earlier review](docs/compatibility.md).
These checks cannot predict how much memory a run or report will need.

Use unique worksheet names and a clean Excel export. Duplicate ZIP entries,
repeated or out-of-order rows or cells, and cell references pointing to a
different row block the read. TallyDiff uses the physical rows even if the
declared worksheet dimensions are wrong.

Headers must be nonblank, unique text, matched exactly. Numeric/date/formula
headers, merged-header interpretation, multiple header rows, and arbitrary layouts
are unsupported. Empty cells after the last header name are unused columns;
any populated data beyond the named columns blocks ingestion. Trailing wholly
empty rows, including format-only rows, are ignored. A wholly blank row inside
the populated data region blocks ingestion with its row number. Partially populated
rows remain subject to required-key and amount validation; they are never dropped.

**Amounts:** numeric cells exposed by openpyxl as int/float must be finite and
convert through Python's shortest deterministic decimal text, using
`Decimal(str(value))`: numeric `100` → `100`, `100.01` → `100.01`, and
`-42.5` → `-42.5`. TallyDiff preserves the decimal value represented by that
openpyxl value. It does not reconstruct Excel's underlying binary representation
or recover precision already lost in the workbook. No `Decimal(float)` conversion
occurs. Text amounts use the same strict monetary grammar as CSV, including
`$1,200.00` and `(42.50)`. Blank, boolean, error, date/time, and non-finite amounts
block ingestion.

**Keys:** ingestion retains leading zeroes, case, internal whitespace, and punctuation
in text keys, trimming surrounding whitespace. Optional engine normalization acts
on matching keys afterward and never rewrites this source evidence. Finite numeric keys become
canonical decimal text without locale formatting, exponent notation, or insignificant
fractional zeroes. Numeric `123` remains `"123"`, even with a `000000` number format;
text `"000123"` remains a different key by default. Store identifiers as **text** in Excel
when leading zeroes matter. Date/datetime/time keys use stable ISO text as exposed
by openpyxl; a date-formatted serial can appear as a datetime ending in
`T00:00:00`. Keep source types consistent when matching dates across exports.
Blank, boolean, Excel error, formula, and duration keys are rejected.

**Formulas:** workbooks load read-only with `data_only=False`. A formula in any
selected key, amount, or secondary cell blocks ingestion with File A/B, worksheet,
row, and column context. Export or paste those reconciliation fields **as values** first.
TallyDiff never evaluates formulas or uses cached results. Selected secondary
Excel error cells are also rejected. Formula-looking CSV strings remain ordinary
exact evidence; XLSX formula cells must first be exported/pasted as values.
Ordinary formulas in unselected evidence columns are retained as formula text.

**Evidence:** XLSX evidence shows deterministic **source cell values**, not Excel's
visual formatting: original text, numeric decimal text, ISO date/time text,
`TRUE`/`FALSE`, formula/error text, and empty strings for blank cells. Duration
values in unrelated evidence columns use their textual duration representation.
Number formats never infer currency, add commas/currency signs, restore leading
zeroes, invent trailing zeroes, round, or quantize amounts. For example, a cell
with underlying `1234.5` and display format `$#,##0.00` retains `1234.5`.
Styles, colors, comments, and calculated formula values are not preserved.

XLSX source references use **actual worksheet row numbers**: header row 1, first
data row 2. CSV references count logical CSV records, so multiline fields do not
advance the source number. Keep the original workbook and selected sheet with
any exception report to locate its evidence.

Processing is local and in memory using openpyxl; Excel/LibreOffice are not
required. Legacy `.xls`, macro-enabled `.xlsm`, templates, encrypted workbooks,
formula calculation, table/pivot interpretation, named ranges, and reconciling
multiple sheets at once are unsupported. The exception download remains CSV.
Use **Prepare XLSX** on **Results** for a complete workbook.
Schema version 5 profiles store mappings, tolerance, mode, per-component
normalization, ordered secondary pairs and the bounded policy ID independently
of input format, filename or sheet;
valid versions 1–3 load with zero comparisons and version 4 retains comparisons.
Versions 1/2 also load with normalization off.

## Correctness and traceability

| Category | Unique records | Group by matching key | Bounded one-to-many |
| --- | --- | --- | --- |
| Exact match | One row on each side with equal amounts. | Both sides present with equal key totals. | Ordinary exact pair, or unique full subset requiring review. |
| Within tolerance | One row on each side with a nonzero absolute delta at or below tolerance. | Both sides present with a nonzero absolute key-total delta at or below tolerance. | Ordinary one-versus-one only. |
| Amount mismatch | One row on each side with an absolute delta above tolerance. | Both sides present with an absolute key-total delta above tolerance. | Ordinary mismatch, or accepted subset with any residual rows. |
| File A only | One File A row and no File B row. | One or more File A rows and no File B rows, even with a zero net amount. | One File A row and no File B row. |
| File B only | One File B row and no File A row. | One or more File B rows and no File A rows, even with a zero net amount. | One File B row and no File A row. |
| Duplicate / ambiguous | More than one row on either side; all rows need review. | Not emitted: every key group is compared by presence and totals after preflight. | Any unresolved analyzed group, including ineligible, singleton-only, no-exact and bounded searches. |

In Unique records mode, duplicates take precedence over other categories, even
when amounts agree or offset to zero. Grouped mode checks presence before totals.
No mode silently discards source rows. Bounded inference is explicit and review-required.
Primary categories describe amount/presence/ambiguity independently of secondary
status. Exact and within-tolerance groups may still require secondary review.
Counts represent key groups, while the evidence panels retain every source row.
A missing side shows an em dash in the table and a blank amount in the export;
a present zero-dollar record shows its actual Decimal amount, such as `0.00`.

The engine checks both row accounting and this invariant on every run:

```text
File A control total - File B control total = sum of all finding deltas
```

The review partition also obeys this identity, checked by independent validation:

```text
Control difference = sum of exception deltas + net accepted variance
```

Monetary text is parsed directly to `Decimal`. XLSX numeric cells first convert
from openpyxl's int/float value through decimal text, as described above. All
subsequent arithmetic uses exact `Decimal`, without rounding or quantization.
Tolerance changes classification only. Findings are sorted by key, and evidence
by source record number. Cell-value evidence is preserved in immutable snapshots.
XLSX source numbers are actual worksheet rows. The CSV header is record **1**, and the first data record is **2**; a quoted multiline
field is still part of one record, so these are not necessarily physical line numbers.

## Exception review controls

The exception table supports these display-only controls:

- **Search matching keys** finds a case-insensitive substring within any key
  component of the completed matching key, which may already be normalized.
  Surrounding search whitespace is ignored; search adds no key transformations,
  fuzzy matching, or regular-expression interpretation.
- **Exception categories** always offers amount mismatch, File A only, File B only,
  and duplicate / ambiguous groups. Exact match and Within tolerance are added
  when such review-required groups exist, including accepted inference. All options start selected;
  selecting none shows no exceptions.
- **Has secondary field mismatch** appears for configured comparisons and defaults
  to off. When enabled it hides primary-only and NOT_COMPARABLE-only exceptions.
- **Minimum absolute delta** defaults to `0` and includes the boundary. Blank
  means zero. Invalid or negative input shows an error without clearing the
  completed reconciliation. Zero includes exact-amount secondary exceptions; any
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
Each item starts **Unreviewed**; an analyst can mark it **Needs follow-up** or
**Review complete** and attach an optional plain-text note.

Disposition and notes never change category, delta, source evidence,
correspondence analysis, exception membership, tolerance treatment, or control
totals. **Review complete** means workflow completion, not accounting authority
or approval. Notes do not determine reconciliation truth. Progress covers the
complete exception population; the disposition filter is separate from financial
category filters.

Edits are held in local session state. The **Analyst note** uses a note-only
form: **Save note** commits the current valid note, and **Prepare review downloads**
commits that note before capturing the complete review state. Leaving the field
does not save it; submit the note before changing rows. Disposition changes save
independently and retain the committed note. Each note permits up to **16,384
UTF-8 bytes**. Invalid submitted notes show
an error, remain editable, and leave the committed annotation unchanged; Prepare
refuses to create a new snapshot from an invalid note. Existing current downloads
remain the prior prepared committed state. Both downloads include all exceptions,
independently of current filters. A later committed edit clears prepared downloads;
prepare again to refresh them.

The original **Download exception report** remains the deterministic
reconciliation artifact. **Download reviewed exception report** saves
`tallydiff_reviewed_exceptions.csv`, preserving the original columns and appending
**Review disposition** and **Review note**. Every nonempty note receives the
literal `Note: ` prefix in CSV; JSON retains the exact note. Existing
source-evidence cells are **not spreadsheet-sanitized**, and reviewed CSV is not
a universal spreadsheet-safety guarantee. Follow the [CSV import guidance](#exception-report).

**Download review session** saves `tallydiff_review_session.json`, format
`tallydiff-review-session`, **version 1**, with the full exception population.
To resume, rerun the equivalent reconciliation, upload that JSON, then explicitly
click **Apply review session**. Upload alone applies nothing. Apply validates the
whole document before replacing all annotations; it does not merge partial
reviews. The deterministic binding covers exact source bytes, input formats and
worksheets, configuration, and completed result evidence. Byte-identical renamed
inputs can restore after the equivalent rerun; changed source bytes,
configuration, or result evidence are rejected. Review-session documents are
limited to **64 MiB**. If a valid session exceeds that limit on export, the
app offers only the reviewed CSV and explains how to retry. This fallback
does not apply to invalid notes, failed validation or mismatched inputs.

There is no automatic database, cloud, browser, or disk persistence: uploaded
files and review state are not automatically written to disk or external
services. Explicit downloads go where you choose. Saved sessions contain matching
keys and analyst notes and may contain sensitive business information. The
workflow provides no timestamps, history, authentication, or multi-user approvals.

## Exception report

**Download exception report** saves `tallydiff_exceptions.csv` for the complete
reconciliation result, including exceptions hidden by review controls. There
is one row per exception key group, including zero-delta ambiguous and one-sided
groups, exact-amount secondary mismatches and every accepted inference.
Exact/within-tolerance groups are excluded only when they have no secondary
mismatch or accepted inference; the UI offers no exception
download when there are no exceptions.
When accepted variance exists, exception-report deltas alone need not equal the
control difference: add the net accepted variance shown in the UI.

The unchanged seven base columns, in order, are:
`Category`, `Matching key`, `File A amount`, `File B amount`,
`Delta (A - B)`, `File A records`, `File B records`. Matching key components use
` / `, as in the table. With normalization active, these are normalized matching
keys; the original inputs and evidence retain original keys. Amounts and signed
deltas retain the application's exact
Decimal text. Missing-side amounts are blank; a present `0.00` remains `0.00`.

Configured comparisons append `Secondary differences`, then three columns per
ordered pair: `Comparison N File A values — <A field>`,
`Comparison N File B values — <B field>`, and `Comparison N status`.
Values are exact UTF-8 JSON arrays of sorted distinct evidence strings, including
observed values for NOT_COMPARABLE findings. Status is `match`, `mismatch`, or
`not_comparable`. The secondary summary identifies only mismatching pair numbers
and names. Primary category labels and true financial deltas remain unchanged.

When any exported exception contains stored analysis, append **Correspondence
status** and **Correspondence evidence** after all secondary columns (or after
the seven base columns with zero comparisons). Ordinary rows have blank cells;
an export with no analyzed exceptions omits both columns. The status uses the
machine value, such as `unique_exact` or `bound_exceeded`. Evidence is compact,
versioned UTF-8 JSON: `schema_version: 1`, all eight policy fields, matching-key
array, status, nullable reason and sole-parent anchor, nullable accepted solution,
unassigned rows on each side, ordered ambiguity witnesses, planned/examined/reserved
counters and `search_complete`. Each physical reference has source, original
source-row ordinal, exact amount string and original key array; each solution
has its amount and rows on both sides. Two witnesses prove ambiguity; a
singleton-only witness records the sole one-row candidate. Neither is accepted
correspondence. JSON object order and complete CSV bytes are deterministic.

Each side lists **all** participating source record numbers, separated by `; `,
including every duplicate. Keep the original input files, selected worksheet
names, and the configuration shown in the UI: those references provide traceability without duplicating every
raw field in the report. The joined key is a display label, not a serialization
for reconstructing composite keys that themselves contain ` / `.

Output is comma-delimited UTF-8 CSV without a BOM, with CRLF record endings and
standard quoting for commas, quotes, and embedded newlines. The UI-independent
`export_exceptions_csv(result)` API returns bytes; a result with no exceptions
produces a header-only CSV.

**Spreadsheet safety:** matching-key text is exported as displayed, without
adding an apostrophe or tab prefix. Such prefixes would change identifiers for
downstream CSV consumers. This preserves traceability but means the report is
**not sanitized for spreadsheet formula execution**. Formula-like keys, including
values starting with `=`, `+`, `-`, or `@`, can be interpreted as formulas by a
spreadsheet; CSV quoting alone does not prevent this. Control characters and
locale-specific variants can also matter. See [OWASP's CSV injection guidance](https://community.owasp.org/attacks/CSV_Injection).

Do not open untrusted reports by double-clicking them in a spreadsheet. Use a CSV
reader, or import every column as text with formula evaluation disabled. Text
import also avoids losing leading zeroes or rounding long monetary values in the
spreadsheet. Numeric amount/delta cells are never prefixed or otherwise rewritten.

## Architecture

| Module | Responsibility |
| --- | --- |
| `_decimal.py` | Exact addition isolated from the caller's Decimal context. |
| `_json_limits.py` | UTF-8 size and nesting checks for profiles and saved reviews. |
| `amounts.py` | Strict monetary text parsing directly to Decimal. |
| `models.py` | Validated source records, immutable evidence, findings and totals. |
| `engine.py` | Normalization/collision preflight, grouping, classification, ordering and integrity checks. |
| `subset_matching.py` | Fixed bounded exact physical-row subset search and stored correspondence evidence. |
| `normalization_config.py` | Immutable, stdlib-only per-component normalization configuration. |
| `normalization.py` | Deterministic transformations and structured original-key collision evidence. |
| `ingest.py` | Header discovery and atomic CSV validation with explicit mappings. |
| `xlsx.py` | Worksheet/header discovery and atomic XLSX validation into the same source records. |
| `discovery.py` | Immutable source profiles, deterministic mapping suggestions, selected baseline comparisons, and bounded possible-key-difference evidence. |
| `configuration.py` | Shared ordered column mappings and manual mapping validation. |
| `profiles.py` | Validated JSON profile import/export and directional column compatibility. |
| `presentation.py` | UTF-8 decoding, configuration identity, review filtering/sorting and display strings. |
| `review.py` | Immutable analyst annotations, deterministic result binding, and validated review-session JSON. |
| `export.py` | Complete original/reviewed exception CSV and structured stored correspondence evidence. |
| `reporting.py` | Complete immutable snapshot of a run and optional saved annotations. |
| `html_report.py`, `report_xlsx.py` | Offline HTML and bounded XLSX rendering of the same snapshot. |
| `__main__.py` | Local launcher for the console command and Python module. |
| `app.py` | Streamlit controls, session-local discovery caches and explicit adoption, review lifecycle, errors, results, downloads and source evidence. |

Established public Python APIs are exposed through `tallydiff`; discovery interfaces
are imported separately from `tallydiff.discovery`, with no new root exports.
The engine remains unaware of discovery. The engine and export layer
have no Streamlit dependency. The UI performs no financial calculations.
Results carry a SHA-256 identity covering file contents, filenames, ordered key
pairs, amount selections, selected worksheets, mode, effective Decimal tolerance,
ordered per-component normalization flags, and ordered secondary selections;
each rerun checks it before showing results or a download. Exact/all-false settings keep the existing exact
identity. The bounded policy ID enters bounded configuration identity; existing
legacy identities remain unchanged. Completed-result disclosure uses stored
configuration and policy evidence. Review
search, categories, minimum delta, sort order, secondary-mismatch filter, evidence
selection, profile filenames, and JSON formatting do not enter this identity. Equivalent tolerance values share
an identity while profile serialization preserves their fractional trailing zeroes.
Expected validation failures are shown explicitly; unexpected errors are not
broadly swallowed.

Review persistence uses a separate deterministic binding that excludes filenames
and includes exact input bytes, configuration, and completed result evidence.
Annotations and review-view controls do not enter that binding; the financial
result remains immutable.

## Development and verification

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build
uv run python -m scripts.check_release_artifacts
git diff --check
```

`uv.lock` pins runtime and development dependencies; `--locked` rejects a stale
lockfile. Streamlit and openpyxl are runtime dependencies; pytest and Ruff are development
dependencies. Normal `uv build` uses an isolated Hatchling build to create a source
distribution and wheel in the ignored `dist/` directory. Explicit build selection
lists the wheel's runtime modules individually, including both normalization
modules, plus metadata. The sdist also explicitly lists each runtime module,
excluding arbitrary package-local files even if they have a `.py` extension. The source distribution
retains source, tests, developer scripts, project metadata, README, synthetic
samples, the [historical screenshot](docs/tallydiff-demo.png), guides, CI workflow
and local Streamlit configuration. Only individually named synthetic samples
and saved-file fixtures are included from their data directories.

Build exclusions also reject `%SystemDrive%/`, `benchmark_output/`, caches, build
output, virtual environments, review patches, and IDE files, even when present in
the local tree. `.gitignore` provides additional workspace hygiene. The stdlib
artifact guard checks both archives without extraction: exact intended file sets,
metadata versions, and source bytes must match the current checkout. The documented
launcher works from both the checkout and the installed wheel.

After `uv build`, run `uv run --locked python -m scripts.build_windows_preview`
to create `dist/TallyDiff-Windows-preview.zip` and its SHA-256 checksum.
Use `--check` to verify both files against the same build and checkout.
The ZIP includes the launcher, a plain-text guide, the six synthetic CSVs
and the application source with its lockfile. The first launch needs
internet access to fetch dependencies.

On Windows, `uv run --locked python -m scripts.windows_preview_smoke` checks
the actual ZIP. The test uses the current Python installation, uv on PATH,
an empty package cache and a temporary folder outside the checkout. It
captures the browser request, checks server health twice (including an
offline restart) and runs the built-in reconciliation. It leaves WinGet
and the system browser alone.

On pushes to `v1.0-dev`, the disposable Windows runner also runs
`--clean-install`. This check hides the build tools, answers the launcher's
WinGet prompt, downloads a separate Python runtime and looks for a connection
from the system browser. Check the job log for the browser result. This mode
is restricted to GitHub-hosted Windows runners.

[CI](.github/workflows/ci.yml) checks the Windows launcher and preview on
Python **3.12**. The Linux jobs run the full suite on Python **3.12** (the
minimum) and **3.14** on every push and pull request. Each starts from a clean checkout,
installs locked dependencies without restoring an environment cache, and normally
builds both package formats with isolation. Deliberately seeded local-artifact
canaries exercise packaging exclusions before the artifact guard inspects both
archives. Actions are pinned to commits; uv is pinned to **0.12.23**.
After artifact checks, CI exports hashed locked runtime requirements, creates a
fresh virtual environment outside the checkout, installs those exact dependencies
and that run's wheel with `--no-deps`, then executes a copied
`scripts/review_smoke.py` with Python's `-I` isolation flag from outside the
checkout. The smoke checks installed-package provenance and version, review
round trips/exports, bounded correspondence, and mapping-profile v5 using only
public APIs. CI also invokes both launcher help commands and replays the
[saved-file upgrade tests](tests/test_release_compatibility.py) against the
installed wheel.
There is no deployment or publishing step.

Tests cover all three modes, grouped cardinalities and evidence, row accounting and
control-total invariants, duplicate ambiguity in Unique records mode,
Decimal precision and context isolation, invalid monetary text, CSV validation,
encoding, mappings, missing versus zero amounts, evidence and export read-back.
Streamlit [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest)
exercises uploads, mappings, the sample workflow, source evidence, error states,
download visibility, and stale-result invalidation. Tolerance tests cover inclusive
boundaries, high precision, invalid types and values, duplicate and one-sided
precedence, accepted variance totals, separate review, and export exclusion.
Review tests cover filtering/sorting, correct filtered-row evidence, dispositions,
notes and invalid drafts, atomic session restore, prepared-download lifecycle,
renamed inputs, and complete original/reviewed exports. Artifact tests cover
archive contamination, omissions, metadata, and source mismatches. Normalization tests cover Unicode rules and
fixed order, collision blocking in all modes, blank outputs, immutable evidence,
configuration identity, and app/profile state. Secondary tests cover exact original
evidence, independent grouped sets, review partition, structured export/details,
normalization interactions, ordered mappings, and atomic reset/profile state.
Profile tests cover strict version
1/2/3/4/5 schema validation, backward compatibility, mode/tolerance/normalization/secondary/policy
round trips, exact Decimal values, key order,
directional compatibility, atomic application, editable controls, download
validity, configuration privacy, and stale-result clearing. XLSX tests cover
worksheet selection, cell conversion, formula/error rejection, row references,
corrupt inputs, resource closure, mixed-format results, and stale worksheet changes.

### File workflow benchmark

Run `uv run --locked python -m scripts.workflow_benchmark` to exercise tall,
wide and sparse synthetic inputs. Add `--small` for three data rows per file.
The command prints JSON with input sizes, timings, peak Python allocations
and financial controls. It checks HTML keys and reopens the workbook to
verify totals and every source field. A separate invalid case must fail in
both discovery and ingestion. See the [Windows results](docs/v1-readiness.md#stage-3-reliability-checks).

### Discovery verification and benchmark

Discovery tests cover immutable CSV/XLSX observations, exact comparison facts,
deterministic suggestions and leading ties, strict warning thresholds, explicit
adoption, signature-budget early exits, ambiguity suppression, display truncation,
and session cache reuse/invalidation. AppTests also verify malformed replacement
inputs, worksheet/filename changes, manual/profile precedence, and isolation of
completed reconciliation, annotations, and prepared review downloads.

Run the completed discovery benchmark from the repository root:

```powershell
uv run python -m scripts.discovery_benchmark --rows 1000 5000 20000
```

Sizes are data rows **per file**, with deterministic synthetic 12-column CSV
workloads by default (`--columns` permits 10–12). Existing broad comparison phases
remain in the JSON output. Its additional `v08_workflows` cases measure File A and
File B discovery separately and together, key/amount suggestions, selected
two-component `compare_key_mapping()` and `compare_amount_columns()` evidence,
and `find_possible_key_differences()`. One scenario contains genuine one-component
differences; another suppresses ambiguous signature groups.

Input generation is outside measured operations. Wall-clock timings come from an
untraced `time.perf_counter` pass; allocations come from a separate `tracemalloc`
pass over the same inputs. Output records evaluation/candidate counts, evaluated
versus skipped searches, display truncation, and deterministic content checksums;
the timing and allocation passes must agree on result observations. Completed
workflow checksums include exact Decimal text and returned candidate values.

Memory observations cover **Python allocations, not process RSS or native
allocations**. Absolute phase peaks include retained snapshots and small report
allocations; incremental peaks subtract allocations present at phase start.
Combined discovery time sums A/B timings; its peak is the maximum sequential
tracked peak with A retained during B, not the sum of the two peaks. The JSON
includes the full methodology. Results are observational, with no CI performance
threshold or machine-independent capacity/speed guarantee. Keep optional captured
JSON under ignored, unpackaged `benchmark_output/`; do not commit benchmark output
or uploaded financial records.

### Manual browser release acceptance

#### v0.9 workflow checks

Use a fresh browser session and synthetic data. Check these interactions in
the browser as well as with Streamlit AppTest.

1. Turn on **Try sample files**. Confirm that the mapping starts empty and
   that selecting a suggestion does nothing until you apply it. Follow the
   [sample workflow](#sample-workflow) and verify **+245** and three exceptions.
2. Prepare HTML and XLSX. Prepare both review downloads. Return to Mapping
   and add a blank comparison. Check that Run is disabled and Results no
   longer offers the previous downloads.
3. Pair a multi-sheet XLSX with a CSV. Select a nondefault worksheet, apply
   a compatible mapping profile and check the worksheet and columns on Run.
   Revisit Files and Mapping to confirm the choices survive navigation.
4. Select an exception and prepare an HTML report with annotations enabled.
   Save a changed note. The annotated report must need preparation again.
   Repeat the same run. Check that report inclusion is off, the row has no
   checkmark, and selecting it once reopens the saved note.
5. Pick a different worksheet. Check that the mapping and results clear.
   Use the [two zero-difference demos](docs/demo.md) to check complete
   matches, secondary exceptions, split payments and review restoration.

#### Historical v0.7.0 browser evidence

The two v0.7.0 checks below passed in a manual real-browser test. They are
historical release evidence, not v0.8.0 browser acceptance. AppTest coverage
does not substitute for these observations. To repeat the checks, run the app
locally and use the CSV uploads and mappings in the
[sample workflow](#sample-workflow).

**Focused note -> Prepare review downloads: PASS**

For **V001 / 1042**, clicking the note form's Prepare button directly while the
textarea remained focused, without clicking Save note first, exported the exact
two-line note `=1+2\nFollow-up café` in JSON. The reviewed CSV preserved every
original reconciliation cell and appended the review fields; its note was
`Note: ` followed by that exact multiline text in one logical CSV cell. The
previously discovered focused-textarea/Prepare defect is fixed.

1. Run reconciliation, select **V001 / 1042**, enter a baseline Analyst note,
   click **Save note**, and prepare downloads.
2. Replace the note with exactly two lines, `=1+2` and `Follow-up café`. While the
   textarea retains focus, click the **Prepare review downloads** submit control
   in its note form directly. Do not click Save note or deliberately blur first.
3. Download and parse both artifacts. For matching key `['V001', '1042']`, JSON
   must contain `=1+2\nFollow-up café` exactly; the reviewed CSV must contain one
   logical note cell with `Note: ` followed by that same multiline text. Exporting
   the baseline value is a failure.
4. Confirm the caption explains that Save note or Prepare commits the note and
   that disposition saves independently. Enter a note over 16,384 UTF-8 bytes and
   submit Prepare: it must show a concise error, retain editable text and the
   committed valid note, and avoid preparing a new snapshot. Prior current
   downloads, if present, must still contain the previously prepared valid note.
   Record the browser result; automated tests alone do not mark this check PASS.

**Native dataframe sorting/editor alignment: PASS**

Native frontend sorting on **Delta (A - B)** displayed **V004 / 1045 (-300)**,
**V001 / 1042 (+45)**, then **V003 / 1044 (+500)**. Selecting V004 / 1045 showed
the correct key, **File B only** category, no File A records, and File B evidence
with Supplier **V004**, Invoice Ref **1045**, and Gross Amount **300**. After
setting **Review complete**, saving `native-sort-test-V004`, and excluding
Review complete in the disposition filter, V004 disappeared. Only V001 and V003
remained; neither became selected, and the Analyst review editor did not transfer
to another row.

1. Sort the exception dataframe using its frontend column header, including
   descending **Matching key** order. Select a visually identified row after the
   sort, and record its canonical key.
2. Confirm that its editor and original evidence belong to that exact key. For
   example, **V004 / 1045** must show the File B-only evidence and delta **-300**,
   not another row's values.
3. Change that row's disposition and note, then submit **Prepare review downloads**
   to commit the note and prepare the files. Inspect the session JSON. Only the
   recorded key's annotation may change.
4. Set the disposition filter to exclude the edited row's new disposition.
   Confirm the row disappears and its selection/editor does not transfer to a
   different row. Correct alignment and isolation throughout are required to
   pass; any mismatch is a release blocker.

#### v0.8.0 discovery browser acceptance

Stage 10a remediation acceptance on **2026-10-19** passed **39/39 grouped
assertions** using **Playwright 1.64.0** and **Chrome 155.0.8059.82**, running
headless on Windows with isolated browser contexts and synthetic inputs.

| Executed scenario | Result | Grouped assertions | Verified scope |
| --- | --- | --- | --- |
| A — Discovery and explicit adoption | PASS | 7 | Profiles, candidate evidence, empty initial mappings, explicit adoption, normalization OFF, no automatic Run |
| B — XLSX worksheet state, both file roles | PASS following remediation | 14 | Explicit worksheet choice, cleared composite/amount/secondary mappings and results after switching, identical renamed bytes retaining the worksheet and discovery facts, changed bytes requiring a fresh choice without stale evidence |
| C — Reconciliation and review isolation | PASS | 10 | Standard totals 2550/2305/+245, expected exceptions, key-bound notes, advisory/filter isolation, byte-identical prepared downloads, plus a separate exact-row visibility supplement |

Six additional native-chooser assertions passed across both file roles, including
retained tolerance/mode and deliberate reconfiguration. Two mapping-profile
roundtrip assertions passed with schema v5 and identical exported profile bytes.
These eight assertions bring the total above to **39**. Scenario C's exact-row
supplement deliberately added a secondary comparison in a fresh context; its
primary Exact match remained 800/800/0, separate from the main isolation run.

The local report is
`benchmark_output/stage10a-real-browser/acceptance-report.html`, with per-assertion
screenshots, traces, and downloads in the same ignored directory. Original Stage
10 failure evidence is preserved separately. These results establish the recorded
Chrome observations, not cross-browser coverage or completion of every broader
procedure below.

The Stage 10 checklist below is retained for repeat testing. Checked items are
supported by recorded browser observations; unchecked procedures were not
independently executed in full as written. Recorded XLSX runs used **North** and
**South** with different schemas in both file roles. Changed-byte replacements
used different filenames, so the same-filename variant remains unchecked.
Scenario C expanded candidate evidence; the full source-profile expansion
sequence below was not separately executed after completing reconciliation.
Use only local synthetic fixtures and fresh uploads where appropriate.

For workbook checks, create a two-sheet XLSX with sheets **One** and **Two**, each
containing the File A sample headers and rows. Make a byte-identical copy with a
different filename **without resaving the workbook**, plus a separate copy whose
cell value has changed. For warning/key-difference checks, use these tiny CSVs:

File A:

```csv
vendor,invoice,amount
Vendor-17,INV-002,10
```

File B:

```csv
supplier,ref,gross
Vendor-17,INV-003,9
```

- [x] **CSV discovery and explicit adoption:** upload the standard sample pair;
  verify three rows/columns per side under **Discovery — advisory**. Select the
  vendor/invoice composite and amount candidates named in the sample walkthrough.
  Selection alone must leave manual mappings empty. Click **Use selected key
  mapping** and **Use selected amount mapping**: only their documented settings
  may change, without running reconciliation.
- [x] **Multi-sheet XLSX:** upload the two-sheet workbook. No sheet, source profile,
  or mapping may be guessed before an explicit choice. Choose a worksheet and verify
  that its columns/profile appear; changing worksheets must reset mappings/results.
- [x] **Filename-only XLSX rename:** with a worksheet selected, upload the byte-identical
  renamed copy in the same source role. That worksheet and its discovery facts must remain
  selected/current. Existing upload-triggered mapping/result resets still apply.
- [ ] **Changed workbook bytes:** upload the changed two-sheet copy, even under the
  same filename. The previous worksheet choice and dependent diagnostics must be
  hidden until a worksheet is explicitly selected again.
- [ ] **Selected-configuration warnings:** upload the tiny CSVs and manually map
  vendor ↔ supplier, invoice ↔ ref, amount ↔ gross. Verify zero baseline overlap
  under **Configuration diagnostics — advisory**, regardless of the suggestion
  leader, with Run still enabled. Enable a key normalization rule and verify the
  baseline limitation is disclosed; turn it off before the next check.
- [ ] **Explicit key-difference inspection:** with that valid composite mapping,
  verify no candidate table appears until **Inspect possible key differences** is
  clicked. Expect one candidate showing both full keys, the invoice difference,
  shared vendor evidence, and the not-verified-matches disclaimer. Change the key
  mapping: stale output must disappear without a fresh automatic search.
- [ ] **Manual/profile precedence:** use **Apply profile** for a compatible saved
  profile, then edit a mapping manually. Browsing or selecting discovery candidates
  must not overwrite either configuration. Enable a normalization rule, then adopt
  a key candidate explicitly: its rules must reset OFF. Re-enable a rule and adopt
  an amount candidate: keys and normalization must remain unchanged.
- [ ] **Reconciliation/review isolation:** run the standard sample, save a note and
  disposition on V001 / 1042, and prepare review downloads. Expand profiles, select
  advisory candidates without adoption, inspect possible differences, and change
  review filters. Completed totals, selected mappings, committed annotations, and
  prepared download contents must remain unchanged. If a filter hides the selected
  key, its editor must disappear rather than transfer to another key.
- [x] **Run the selected configuration:** restore the sample's exact mappings,
  Unique records mode, tolerance `0`, normalization OFF, and zero secondary fields.
  Click **Run reconciliation** and confirm **2550**, **2305**, **+245**, all four
  documented categories, and the three-group exception export. Discovery must not
  substitute the suggestion leader or alter calculations.

## Realistic-data validation (developer tooling)

The seeded generator in `scripts/synthetic_data.py` creates entirely synthetic,
reproducible CSV pairs with different headers and a two-column key. In the retained
legacy workload, every 100 key groups include 70 equal pairs, 10 small variances,
8 larger variances, 4 A-only, 4 B-only, and 4 ambiguous groups. Credits, zeros, sub-cent values, leading-zero
identifiers, shuffled records, quoted commas/newlines, and Unicode are included.
Expected counts and totals come from construction plans and integer
ten-thousandths; the generator does not import TallyDiff.

Run the normal CI-sized integration validation or the developer benchmark:

```bash
uv run pytest tests/test_realistic_data.py
uv run python -m scripts.benchmark --memory
uv run python -m scripts.benchmark --groups 50000 --tolerances 0.01 --profile
```

The benchmark defaults to the grouped-detail workload at 1,000, 10,000, and
50,000 **key groups**, comparing both `unique` and `grouped_by_key` with exact
and `0.01` tolerance on the same seeded exports. Every 100 groups include
40 one-to-one exact, 10 small variances, 10 mismatches, 10 one-sided keys,
and 30 multi-row keys: split totals, credits, zeros, offsets, large sub-cent
amounts, and zero-net one-sided groups. Use `--workload legacy --modes unique`
for the earlier workload, or `--groups 10000 50000 100000 --tolerances 0.01`
for a larger comparison. It separately times CSV generation, header
inspection/mapping/ingestion, reconciliation, exception serialization, and
independent verification, plus
total elapsed time. Verification checks every key/category, group amounts and
signed deltas, counts, control and tolerated totals, exact source-row accounting,
and exported exception keys against the independent integer construction plans.
This benchmark exercises CSV ingestion; its timings do not measure XLSX parsing.
No product behavior is changed by these scripts.

`--memory` adds a separate, slower `tracemalloc` pass so instrumentation does
not distort the reported timing pass. Its peak is an estimate of Python
allocations across the fixture and pipeline, including expected results; it is
not whole-process RSS or native Arrow/browser memory. `--profile` prints
standard-library cProfile cumulative costs from another instrumented pass.

For manual testing in Streamlit, explicitly write a larger pair:

```bash
uv run python -m scripts.synthetic_data --groups 10000 --seed 42 --write
```

This writes CSVs and an expected-results summary only under the ignored
`benchmark_output/` directory. Map `Vendor ID` ↔ `Supplier` and
`Invoice Number` ↔ `Invoice Ref`, with `Invoice Amount` ↔ `Gross Amount`.
The summary defaults to tolerance `0.01`; use `--tolerance 0` for exact mode.
Add `--workload grouped --mode grouped_by_key` to generate the grouped-detail
workload and its grouped expected-results summary. Without `--write`, generation
stays in memory. Do not commit generated files.

The normalization workload has independently constructed canonical keys and
original source keys, with case, Unicode whitespace, punctuation, ASCII zero
prefixes, and composed-rule variations. Its successful fixtures keep original keys
injective within each source; separate tests deliberately introduce collisions.
The oracle uses integer construction plans rather than importing TallyDiff's
normalization or reconciliation implementation. Legacy and grouped workloads
remain available unchanged.

Run the normalization workload in both modes:

```bash
uv run python -m scripts.benchmark --workload normalization --groups 100000 --tolerances 0.01
uv run python -m scripts.synthetic_data --workload normalization --groups 10000 --mode grouped_by_key --write
```

The benchmark prints the normalization flags to use, and its reconciliation
measurement includes normalization and collision preflight. Generated files and
summaries stay under ignored, unpackaged `benchmark_output/`; do not commit them.

Deterministic v0.4 synthetic validation covers up to **100,000 canonical key
groups**, with **181,258 File A rows** and **182,138 File B rows**, in both Unique
and Grouped modes at tolerance **0.01**. This large stress run uses CSV. Moderate
integration fixtures separately exercise CSV ↔ CSV, CSV ↔ XLSX, XLSX ↔ CSV, and
XLSX ↔ XLSX, profile-v3 round trips, exports/review, and collision blocking.
The validation checks every expected key/category, exact amounts and deltas,
control totals, row accounting, original evidence, and complete exception export.
These checks use synthetic data only; 100,000 is a validation scale, not a product
limit.

Timings depend on hardware, Python version, and workload composition. They are
developer observations, not CI performance thresholds or capacity guarantees.

### Secondary-comparison acceptance

The dedicated `comparison` workload preserves the earlier `legacy`, `grouped`,
and `normalization` workloads. Frozen checks captured from the committed baseline
compare historical CSV bytes, every expected group, and financial/category
summaries across nine seed/scale/shuffle configurations and both modes.

File A has `Vendor ID`, `Invoice Number`, `Department`, `Currency`, `Posting Date`,
and `Amount`; File B has `Supplier`, `Invoice Ref`, `Cost Center`, `Currency Code`,
`Document Date`, and `Gross Amount`. The three ordered comparisons are Department
↔ Cost Center, Currency ↔ Currency Code, and Posting Date ↔ Document Date.
The generator uses only the standard library. Expected money is constructed from
integer ten-thousandths, and expected categories, review partitions, exact sets,
statuses, and source evidence come from construction plans. No TallyDiff engine,
normalization, comparison model, presentation, or export helper supplies expected
answers. AST/import checks and adversarial verifier tests guard that separation.

Normal pytest validation uses **20,000 canonical groups**, **34,600 File A rows**,
and **43,600 File B rows**, with all three secondary fields and tolerance
**0.0100**, in both modes. A 300-group representative workload separately covers
CSV/CSV, CSV/XLSX, XLSX/CSV, and XLSX/XLSX in both modes with equivalent text
evidence. Focused typed-cell cases retain exact numeric/date representation
differences; formula-looking CSV or literal XLSX text is distinct from a formula
cell. A high-cardinality grouped case checks 1,256 versus 1,257 distinct evidence
values without truncation and accounts for all 2,514 source rows.

Verification checks every ordered finding/category/amount/delta, comparison
mapping/value/status, exception/accepted-tolerance partition, original key/raw
evidence/source row, both financial identities, complete export column/cell order,
JSON arrays, and repeat bytes against the oracle. It also covers physical
shuffle determinism, normalized-key/original-secondary differences, collisions,
v4 configuration round trips, v1–3 migration, filter-independent export, and
unchanged seven-column zero-comparison CSV bytes.

```bash
uv run pytest tests/test_comparison_oracle.py tests/test_comparison_benchmark.py tests/test_realistic_comparisons.py
uv run python -m scripts.benchmark --workload comparison --groups 10000 50000 100000 --tolerances 0.01 --memory
uv run python -m scripts.synthetic_data --workload comparison --groups 10000 --mode grouped_by_key --write
```

The comparison workload's amount mapping is `Amount` ↔ `Gross Amount`.
Its optional generated files stay under ignored `benchmark_output/`. Timings
measure CSV and include independent verification; they do not measure XLSX
parsing, Streamlit/browser rendering, process RSS, or native allocations.
The separate `tracemalloc` pass measures Python allocations across generation,
ingestion, reconciliation, export, and the oracle/verifier. It is deliberately
excluded from the untraced timing pass.


Measured on **CPython 3.14.7, 64-bit AMD64, Windows 10 build 19045**, seed **42**,
tolerance **0.01**, with all **three comparisons** active. All six runs verified
every finding, comparison, source row, financial identity, and complete export
against independent construction. Validation exercised up to **100,000 generated
canonical key groups**, with **173,000 File A rows** and **218,000 File B rows**,
in both modes. These are untraced single-run observations in this environment,
not capacity guarantees, SLAs, production promises, or CI timing thresholds.
Times below are seconds; peak is MiB of Python allocations in a separate
full-pipeline `tracemalloc` pass, including the oracle/verifier.

| Groups | Mode | A / B rows | Generate | Ingest | Reconcile | Export | Verify | Total | Peak MiB |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | Unique | 17,300 / 21,800 | 0.468 | 0.803 | 1.130 | 0.485 | 3.082 | 5.968 | 134.6 |
| 10,000 | Grouped | 17,300 / 21,800 | 0.508 | 0.767 | 1.261 | 0.378 | 3.139 | 6.054 | 122.5 |
| 50,000 | Unique | 86,500 / 109,000 | 3.162 | 4.120 | 6.712 | 2.845 | 15.101 | 31.941 | 684.9 |
| 50,000 | Grouped | 86,500 / 109,000 | 3.754 | 5.258 | 7.004 | 1.746 | 13.511 | 31.274 | 624.0 |
| 100,000 | Unique | 173,000 / 218,000 | 6.508 | 10.843 | 15.131 | 5.820 | 35.164 | 73.466 | 1372.7 |
| 100,000 | Grouped | 173,000 / 218,000 | 6.515 | 9.458 | 11.890 | 3.389 | 29.075 | 60.327 | 1249.8 |

The optional same-data comparison-disabled overhead measurement was not added;
the table measures the complete configured comparison workload. Raw benchmark
output stays under ignored `benchmark_output/`, without entering release artifacts.

### Bounded-correspondence acceptance

The dedicated `scripts/subset_oracle.py` workload leaves all four historical
`scripts/synthetic_data.py` recipes and their frozen hashes unchanged. It uses
the asymmetric Amount/Gross Amount schema and the three directional secondary
mappings above. A 32-scenario cycle covers ordinary pairs and missing singletons,
full and residual subsets in both directions, signed credits, zero anchors,
physical duplicates, singleton rivals, offsets, singleton-only and no-exact
solutions, both-multiple and missing duplicated groups, secondary case/whitespace/
blank/Unicode differences, subcent values, and large-value cancellation. Positions
98 and 99 in each 257-group block replace their normal recipe with 12-candidate
and 13-candidate boundary cases. Seeds change exact integer amounts; optional
physical shuffling assigns source ordinals from the final construction plan.

Expected truth uses only the standard library: integer ten-thousandths, signed
dynamic-programming sum states with physical-row bitmasks and multiplicity
saturated at two. It retains the first two witnesses in cardinality then source-row
order; independent `math.comb` ranks determine examined counts. It never calls
the product's subset enumeration, Decimal summation, classification, normalization,
models or serializers. Known raw/canonical keys support normalization without
using the product normalizer. AST/import/no-float guards enforce this separation.
Four new frozen scale/seed/shuffle configurations preserve CSV SHA-256, full
summaries and complete ordered-truth hashes alongside the historical checks.

`scripts/subset_benchmark.py` runs the product and checks every parent finding,
original source object, row ordinal/key/raw evidence, policy field, status/reason,
selected subset, residual, ordered witness, counter, completeness flag and
secondary comparison. Construction-derived CSV/JSON checks compare the entire
byte sequence, including key order, exact amounts and every nested reference.
Corruption tests attack financial and evidence changes, missing or reordered
witnesses/residuals, incorrect counters, false completeness, omitted inference
review, secondary status, and CSV/JSON fields and ordering.

Normal pytest uses **20,000 groups**, **23,101 File A rows**, **35,428 File B rows**,
seed **42**, shuffle seed **77**, tolerance **0.01**, and all three comparisons.
It verifies **13,795 analyzed groups**, **7,516 inferences**, **377,034 planned and
reserved combinations**, and **370,624 examined combinations**. Separate 257-group
tests cover all four CSV/XLSX combinations with equivalent text evidence, with
normalization both disabled and enabled. Existing numeric/date XLSX conversion,
collision-before-search, profile/UI and package-artifact checks remain active;
selected formulas and Excel errors still block ingestion. Feature-disabled Unique
and Grouped runs have no analysis, no policy and no subset-search calls.

```bash
uv run pytest tests/test_subset_oracle.py tests/test_subset_benchmark.py tests/test_realistic_one_to_many.py
uv run python -m scripts.subset_oracle --groups 1000 --seed 42 --shuffle-seed 77 --normalized --write
uv run python -m scripts.benchmark --workload subset --groups 10000 50000 100000 --seed 42 --tolerances 0.01 --modes bounded_one_to_many --memory
uv run python -m scripts.benchmark --workload subset_exhaustive --groups 354 --seed 42 --tolerances 0.01 --modes bounded_one_to_many --memory
uv run python -m scripts.benchmark --workload subset_early_ambiguity --groups 354 --seed 42 --tolerances 0.01 --modes bounded_one_to_many --memory
```

The benchmark reports generation, ingestion, reconciliation, export and full
independent verification separately. Each bounded run also measures and verifies
Unique records on the **same ingested objects**; those baseline times are separate
from the bounded total and share its generation/ingestion. Peak Python allocations
come from a separate full-pipeline `tracemalloc` pass, including verification and
the subsequent same-input baseline; they do not measure process RSS, native
allocations, XLSX ingestion or browser rendering. Calibration workloads have
354 fixed construction groups regardless of the `--groups` argument. They reserve
exactly `244 × 4095 + 511 + 103 × 3 = 1,000,000` combinations, then verify first
failure, sticky exhaustion, candidate-cap/structural precedence and ordinary pairs.
The exhaustive workload completes every reserved examination; the zero-candidate
ambiguity variant reserves the same amount and examines only **696** combinations.

Measured on **CPython 3.14.7, 64-bit AMD64, Windows 10 build 19045**, seed **42**,
tolerance **0.01**, normalization disabled, with all **three comparisons** active.
Every run passed the complete independent verifier and byte-exact export check.
These are untraced single-run observations, not capacity guarantees, SLAs or CI
timing thresholds. All times are seconds; peak is MiB in the separate Python
allocation pass described above.

| Groups | A / B rows | Generate | Ingest | Reconcile | Export | Verify | Total | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 11,548 / 17,725 | 0.236 | 0.452 | 3.571 | 0.887 | 3.801 | 8.947 | 165.9 |
| 50,000 | 57,754 / 88,599 | 1.245 | 2.435 | 18.614 | 4.526 | 19.743 | 46.563 | 830.6 |
| 100,000 | 115,505 / 177,167 | 2.666 | 4.990 | 26.411 | 8.722 | 33.962 | 76.751 | 1,603.9 |

| Groups | Analyzed | Inferred | Planned | Reserved | Examined |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 6,900 | 3,757 | 188,553 | 188,553 | 186,065 |
| 50,000 | 34,500 | 18,801 | 942,733 | 942,733 | 930,325 |
| 100,000 | 68,995 | 19,939 | 1,881,329 | 996,487 | 983,335 |

| Analysis status | 10,000 groups | 50,000 groups | 100,000 groups |
| --- | ---: | ---: | ---: |
| unique_exact | 3,757 | 18,801 | 19,939 |
| ambiguous | 1,554 | 7,754 | 8,220 |
| no_exact_subset | 310 | 1,550 | 1,645 |
| singleton_only | 310 | 1,550 | 1,645 |
| bound_exceeded | 39 | 195 | 28,243 |
| not_eligible | 930 | 4,650 | 9,303 |

The 100,000-group workload reaches the fixed budget. Its remaining 3,513
combinations cannot reserve the next 4,095-cost search, so exhaustion becomes
sticky even for later cheaper groups. Unsearched groups retain explicit bounds
and every physical row; the lower inference count is expected policy behavior.

Same-ingested-data **Unique records** baseline, with identical tolerance and
secondary mappings, no policy, no analysis and zero planned/reserved/examined work:

| Groups | Reconcile | Export | Independent verify |
| ---: | ---: | ---: | ---: |
| 10,000 | 0.812 | 0.454 | 1.969 |
| 50,000 | 4.490 | 2.254 | 9.551 |
| 100,000 | 8.987 | 4.392 | 18.503 |

Raw developer output is retained under ignored `benchmark_output/v06-task6-subset-*.txt`;
it is excluded from package artifacts. These timings include configured secondary
comparisons and all source retention, and do not isolate subset arithmetic alone.

Isolated calibration, on the same platform/Python with seed **42**, tolerance
**0.01**, three comparisons, **354 groups**, **356 A rows** and **3,163 B rows**:

| Workload | Generate | Ingest | Reconcile | Export | Independent verify | Total | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Completed exhaustive searches | 0.021 | 0.052 | 12.215 | 0.048 | 4.057 | 16.393 | 12.3 |
| Early ambiguity | 0.018 | 0.048 | 0.079 | 0.058 | 0.231 | 0.434 | 13.9 |

Both plan **1,000,006** combinations, reserve **1,000,000**, analyze **353** groups,
and retain three bounded and two structurally ineligible groups. Exhaustive
search examines **1,000,000** combinations: 174 unique inferences and 174 completed
no-exact searches. Early ambiguity examines **696** combinations and retains
348 ambiguous groups, with no accepted inference. Their same-input Unique
baselines respectively measured reconcile/export/verify **0.034/0.017/0.092** and
**0.037/0.019/0.089** seconds, with zero subset work. These observations demonstrate
why reserved work and examined work must be reported separately.

The validation recommendation is to **keep the current 12-candidate /
1,000,000-planned policy**. These measurements establish deterministic bounded
behavior and expose the cost of completed searches; they do not guarantee latency
or large-file capacity. No constants, runtime behavior, package version or release
artifacts were changed for this validation.

### Analyst review scale acceptance

The independent review oracle validates **20,000 deterministic exceptions in
Unique records mode**, one amount-mismatch row per side, with different physical row
orders, all three dispositions, and Unicode/multiline/formula-looking notes.
It checks complete JSON round trips and reviewed CSV against independently
computed keys, annotations, counts, financial cells, and source ordinals; original
reconciliation evidence and exception CSV bytes remain unchanged.

```bash
uv run --locked pytest tests/test_review_scale.py
uv run --locked python -m scripts.review_benchmark --groups 1000 5000 20000
```

Recorded on **CPython 3.14.7 / Windows 10.0.19045**, each size in a fresh process
with separate untraced timing and `tracemalloc` passes. The 20,000-exception
observations were:

| Phase or artifact | Observation |
| --- | ---: |
| Total measured workflow | 16.209 s |
| Result binding | 4.837 s |
| Review-session JSON export | 0.293 s |
| Review-session JSON load | 0.566 s |
| Reviewed CSV export | 0.368 s |
| Independent verification | 7.079 s |
| Review-session JSON | 1,783,807 bytes |
| Reviewed CSV | 1,929,001 bytes |
| Python allocations observed by tracemalloc, peak | 133.38 MiB |

Timings are observations, not guarantees. Independent verification, including
repeated binding/export and integrity checks, contributes substantially to the
total; process startup and the separate memory pass are excluded. Memory measures
**Python allocations observed by tracemalloc**, not RSS, native allocations, or
general machine capacity. No performance threshold is part of CI. Optional raw
output under ignored `benchmark_output/review_v07.json` is excluded from package
artifacts.

## Python API contracts

Existing root-level `tallydiff` reconciliation, ingestion, configuration/profile,
normalization, export, and review interfaces retain their contracts below.
Discovery adds **no root-level exports or compatibility aliases**.

### Reporting foundation

`build_report` and `export_report_html` produce the HTML summary available
on **Results**. The HTML report has its own format version 1.

```python
from tallydiff import build_report, export_report_html

# These are the completed result, exact source bytes, and directional mapping
# from the same successful run, not subsequently edited UI controls.
snapshot = build_report(
    result,
    data_a=data_a,
    data_b=data_b,
    mapping=mapping,
    label_a="ledger.csv",
    label_b="export.xlsx",
    format_a="csv",
    format_b="xlsx",
    worksheet_b="Ledger",
    # review_session=saved_session,  # Optional committed annotation snapshot.
)
html_bytes = export_report_html(snapshot)
```

`build_report(result, *, data_a, data_b, mapping, label_a, label_b, format_a,
format_b, worksheet_a=None, worksheet_b=None, review_session=None)` uses the
existing review-binding validation over stored evidence; it never ingests,
normalizes, searches subsets, or reconciles again. The caller must supply inputs
from that same completed run. This responsibility cannot be proved by hashing
without re-ingestion, and digests are not authenticity or accounting approval.
Labels are presentation only. Uploaded bytes are hashed, not retained.

The frozen, slotted `ReportSnapshot` retains the complete original result and
source-record identities, two `ReportSource` manifests, ordered key and amount
mappings, and `CategoryTotals` for every financial category, including zero-count
categories. Counts, source totals and exact category deltas conserve the stored
result. Accepted tolerance variance is separate; opposing deltas can cancel.
Optional `review_session` must reference that exact result object, match its
same-run binding fingerprint, and cover all exceptions in order. Dispositions
and notes remain separate from financial findings. Invalid domain information
raises `ReportError`; argument type checks may also raise `TypeError`. Use the builder
to validate same-run manifests; direct snapshot construction checks structure
and conservation but cannot authenticate metadata against an opaque digest.
Construction performs full stored-evidence validation on demand; it is not a
constant-time operation or a global cache.

HTML bytes are UTF-8, deterministic, script-free, offline and print-friendly,
with no generated timestamp or external resources. They include every finding,
controls, configuration, category totals, source references, stored secondary
and correspondence evidence, and optional saved analyst annotations. Exact
amounts are never converted to floats or rounded. Arbitrary included strings
use HTML-escaped JSON notation: decode the JSON to recover Unicode, control
characters and original line endings exactly. Composite keys remain ordered
arrays. Full raw source-field collections stay on the snapshot rather than
being duplicated into the HTML summary. Retain the original inputs.
There is no automatic persistence or dedicated PDF exporter.

### XLSX reporting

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
[compatibility policy](docs/compatibility.md#reports).

The fixed worksheet order and row-1 schemas are:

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
header-only results still produce all four mandatory sheets; an attached session
with no review-required findings produces a header-only fifth sheet.

Configuration retains source roles, JSON presentation labels, formats, selected
worksheets, digests, record counts, ordered directional key and secondary
mappings, amount mappings, exact tolerance, mode, normalization rules, the stored
bounded-correspondence policy and binding fingerprint. Labels do not establish
binding identity or source authenticity. Findings follow stored result order.
Source evidence follows that order, then A before B, then stored record order;
CSV ordinals remain logical records and XLSX ordinals remain worksheet rows.
The source role, ordinal and structured matching key join evidence to findings.
An absent financial side is a blank amount with row count zero.

All authoritative financial values are **fixed-point Decimal text** with no
float conversion, rounding, quantization or approximate numeric columns. Stored
scale and negative zero survive; positive deltas have an explicit `+` sign.
Excel arithmetic and numeric sorting on these cells require explicit conversion
outside this API. Counts and ordinals are exact numeric cells; flags are Boolean.

Authoritative arbitrary strings use compact canonical ASCII JSON:
`ensure_ascii=True`, `allow_nan=False`, sorted object keys, separators `(',', ':')`.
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
search completeness. Witnesses are alternatives; residuals remain in their
parent finding. No export-time inference is performed.

Every text cell is explicitly a string with text number format, including signed
amounts, formula-like inputs, error tokens and URLs. Fixed sheet names, a strict
ZIP-part allowlist and serialized XML checks prohibit formulas, inferred
hyperlinks, external links, macros, scripts, connections and embedded objects.
There are no charts or spreadsheet financial calculations. Headings, wrapping,
column widths, freeze panes and table filters are restrained; no status colors
imply approval. Calculation can remain disabled.

The renderer rejects the entire export using `WorkbookExportError`, a subclass
of `ReportError`, when any value or complete population exceeds these limits:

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

These conservative application budgets keep worksheet/cell object counts and
serialization buffers bounded for an in-memory reporting API. They are not an
engine capacity or process-memory guarantee: the input snapshot, preflight plan,
openpyxl cells and XML/ZIP buffers coexist. The renderer charges rows, cells and
text while constructing its plan, before workbook allocation. Decimal tuple and
encoded-JSON length checks precede expansion; numeric limits avoid spreadsheet
precision loss. XML and ZIP budgets also apply during serialization. The narrow
openpyxl worksheet-writer adapter is tested against the locked runtime and keeps
worksheet XML in memory rather than using openpyxl's default scratch files.

No value is truncated, split, silently omitted or converted to approximate text.
Invalid snapshots, excessive evidence and serialization failures return no
partial bytes and create no output or worksheet scratch files. Error messages
identify the failed policy where available. Retain existing CSV reports, HTML
summaries and original source inputs when export is rejected; the exception CSV
does not contain every original raw field. ZIP/core metadata may vary across
time; logical sheet content, ordering and decoded evidence are deterministic.

### Discovery module boundary (v0.8.0)

Import discovery interfaces explicitly from `tallydiff.discovery`:

| Operation | Functions | Result models |
| --- | --- | --- |
| Source observations/profiles | `discover_csv`, `discover_xlsx`; `profile_csv`, `profile_xlsx` | `DiscoverySnapshot`, `TableProfile`, `ColumnProfile` |
| Baseline comparisons | `compare_key_mapping`, `compare_amount_columns`, `compare_headers` | `KeyCompatibility`, `AmountCompatibility`, `HeaderCompatibility` |
| Mapping suggestions | `suggest_key_mappings`, `suggest_amount_mappings` | `KeyMappingSuggestion`, `KeySuggestionResult`, `AmountMappingSuggestion`, `AmountSuggestionResult` |
| Possible key differences | `find_possible_key_differences` | `PossibleKeyDifference`, `PossibleKeyDifferenceResult` |

`discover_csv`/`profile_csv` accept decoded CSV text or a text stream and an
explicit `Source`; XLSX discovery/profile calls accept workbook bytes, `source`,
and the exact `worksheet`. `compare_key_mapping()`, `compare_amount_columns()`,
`suggest_key_mappings()`, and `suggest_amount_mappings()` take Source A's discovery
snapshot first and Source B's second. `compare_headers()` accepts two column-name
strings. Selected `key_pairs` preserve component order and exact column names.
Discovery results are immutable advisory facts, not `ReconciliationFinding`
objects or engine configuration changes.

Use the module interfaces deliberately; this pre-1.0 release does not promise
permanent stability for every discovery-layer detail. Leading-underscore helpers
and snapshot `_key_rows` storage are implementation details, not compatibility
contracts. The Streamlit cache holders are private UI implementation details.
The engine receives only explicitly configured, normally ingested records;
discovery does not change its existing API behavior.

### Analyst review

The additive root exports are `ReviewDisposition`, `FindingReview`,
`ReviewBinding`, `ReviewSession`, `ReviewSessionError`, `bind_review_result`,
`export_review_session`, `load_review_session`, and
`export_reviewed_exceptions_csv`. Existing reconciliation exports remain available.

`bind_review_result(result, *, data_a, data_b, mapping, format_a, format_b,
worksheet_a=None, worksheet_b=None)` binds the already completed result to the
same run's input bytes and configuration without rerunning reconciliation.
Formats are `"csv"` or `"xlsx"`; XLSX requires the selected worksheet. Filenames
are deliberately absent. `ReviewSession.unreviewed(binding)` creates a complete
immutable snapshot; `session.with_review(FindingReview(key, disposition, note))`
returns its replacement with other annotations retained.

`export_review_session(session)` returns deterministic UTF-8 JSON bytes.
`load_review_session(data, *, binding)` validates a complete matching document
and raises `ReviewSessionError` for expected admission failures.
`export_reviewed_exceptions_csv(binding, session)` appends annotations to the
complete original exception evidence. These APIs do not access the filesystem
or alter reconciliation results.

### Reconciliation kernel

`reconcile(records_a, records_b, *, amount_tolerance=Decimal("0"),
mode=ReconciliationMode.UNIQUE, key_normalization=None, comparison_fields=())` defaults to Unique
records, exact key matching, and exact amount equality.
`mode` must be a `ReconciliationMode` enum member (`UNIQUE`, `GROUPED_BY_KEY`,
or `BOUNDED_ONE_TO_MANY`);
strings and other types raise `TypeError` before inputs are consumed. Tolerance must be a
finite, nonnegative `Decimal`; other types raise `TypeError`, and non-finite or
negative Decimals raise `ValueError`. No numeric coercion is performed.

`ReconciliationResult.mode`, `.amount_tolerance`, `.key_normalization`, and
`.comparison_fields` record the configured values.
`result.tolerated_findings` contains accepted nonzero differences without a
secondary mismatch, and `result.tolerated_delta_total` is their exact signed net delta.
`finding.is_exception` and `result.exceptions` include primary exceptions, any
secondary mismatch, or accepted inference; exact/within-tolerance groups are accepted only without a
mismatch or accepted correspondence. `result.secondary_mismatch_findings` is the ordered mismatch subset.
Bounded results carry `.one_to_many_policy`; legacy results carry `None`.
`.correspondence_analysis_findings` and `.inferred_correspondence_findings`
are ordered subsets. Each analyzed finding has `.correspondence_analysis`,
`.correspondence_status`, `.inferred_solution`, and `.has_inferred_correspondence`.
The public `reconcile` API has no custom-policy or custom-limit parameter.
`result.findings`, control totals, and the integrity invariant include
every group, including accepted variances.

- Inputs are already-parsed `SourceRecord` objects. Amounts must be finite `Decimal`
  values; floats, other numeric types, NaN, and infinity are rejected.
- Each row has a `Source` enum member, a positive integer source row number, and a
  nonempty tuple of nonblank strings as its key. Row numbers must be unique within
  each file; the same row number may appear in both files. Use the same key
  width across both sources. Without normalization, direct Python calls compare
  different-width tuples as distinct keys, but reports require a shared mapping.
- With `key_normalization=None`, engine keys are compared exactly, without trimming
  or case conversion. Optional normalization changes finding matching keys only;
  original record keys and raw fields remain immutable evidence.
- Every input row appears in exactly one finding. In Unique records mode, multiple
  rows on either side produce one ambiguous group containing all rows, even with
  equal totals. In grouped mode, all rows under the matching key contribute to their side total;
  a missing side remains one-sided regardless of its opposite net amount.
- Findings are sorted by key, and rows within each finding by source row number.
  Inputs are snapshotted once, including one-pass iterables.
- Totals and deltas use exact Decimal arithmetic isolated from the caller's Decimal
  context. No rounding or quantization is applied; tolerance affects classification only.

### Secondary comparison contracts

`ColumnMapping(key_pairs, amount_a, amount_b, *, comparison_fields=())` holds an
ordered tuple of immutable `ComparisonFieldMapping(file_a, file_b)` objects.
`mapping.comparisons_a` and `mapping.comparisons_b` provide directional columns;
`mapping.problem(columns_a, columns_b)` validates complete, unique secondary
selections that do not overlap their side's amount. Keys may overlap comparisons.

Pass the same ordered tuple to `reconcile(..., comparison_fields=...)`, after
selecting the corresponding `comparison_columns` during ingestion. Every source
record must contain those exact raw evidence fields; the engine rejects missing
evidence rather than silently treating it as blank. The result and each finding
retain comparison order. `finding.field_comparisons` contains immutable
`FieldComparison` objects with `mapping`, sorted distinct `values_a`/`values_b`,
and a `FieldComparisonStatus` enum: `MATCH`, `MISMATCH`, or `NOT_COMPARABLE`.
`finding.has_secondary_mismatch` and `finding.secondary_mismatches` summarize
review differences. Zero comparisons preserve the prior reconciliation/export path.

### Key normalization

`KeyNormalizationRules` is an immutable four-boolean rule set:
`casefold`, `collapse_whitespace`, `remove_punctuation`, and
`strip_leading_zeros`. `KeyNormalizationConfig(component_rules=(...))` holds
one rule set per ordered key component, shared by both sources. Include default
rule sets for exact components. Types and component counts are validated;
`None` preserves exact engine matching.

`reconcile(..., key_normalization=config)` performs normalization and same-source
collision preflight before classification or search in all modes. `KeyNormalizationError`
reports a blank normalized component with source/row/component/original context.
`NormalizationCollisionError.collisions_a` and `.collisions_b` provide structured
`NormalizationCollision` objects with the normalized key and
`OriginalKeyEvidence` entries containing full original keys and original records.
The original `SourceRecord` objects are retained in findings and collision evidence.

### Mapping profiles

`ColumnMapping` now lives in `tallydiff.configuration` because both profiles and
the UI use it. The existing `tallydiff.presentation.ColumnMapping` import remains
available for compatibility, and public profile APIs are exposed via `tallydiff`:

- `export_mapping_profile(mapping, *, amount_tolerance=Decimal("0"),
  reconciliation_mode=ReconciliationMode.UNIQUE, key_normalization=None) -> bytes`
  validates a complete configuration and returns UTF-8 JSON without writing files.
- `load_mapping_profile(data: bytes | str) -> MappingProfile` returns immutable,
  validated `mapping`, `amount_tolerance`, `reconciliation_mode`, and
  `key_normalization` fields. Version 1 loads as Unique with no normalization;
  version 2 preserves its mode with no normalization. Version 3 preserves all four
  settings with zero comparisons. Version 4 also restores ordered comparison
  mappings; all-false rules canonicalize to `None`. Version 5 validates the fixed
  bounded policy ID, exposed as `profile.one_to_many_policy`; legacy profiles have
  no policy. Current exports use version 5.
  It accepts a UTF-8 BOM on byte input and raises `ProfileError` for invalid contents.
- `profile.validate_columns(columns_a, columns_b)` raises `ProfileError` listing
  missing directional key, amount, or secondary columns; extra columns are allowed.
  Call it before applying settings to currently uploaded files.

These APIs do not ingest financial records, run reconciliation, or access the
filesystem. Profiles configure the existing reconciliation path.

### CSV ingestion

`inspect_csv_columns(data, source=...)` returns validated column names in their
original order, without requiring mappings or validating data records. It shares
header validation with `ingest_csv`. For text streams, inspection consumes the
header; rewind the stream or provide the original text before ingestion.

`ingest_csv` accepts decoded CSV text or an open text file-like object, plus an
explicit `Source`, ordered key column names, an amount column name, and optional
keyword-only `comparison_columns=()`. Selected comparison names must be present,
unique, and separate from the amount column; key overlap is allowed. It returns
an immutable tuple of validated `SourceRecord` objects only after the entire input
passes validation. No rows are returned on failure.

```python
from tallydiff import Source, ingest_csv, reconcile

records_a = ingest_csv(
    "vendor,invoice,amount\nV001,001042,1250.00\n",
    source=Source.A,
    key_columns=["vendor", "invoice"],
    amount_column="amount",
)
records_b = ingest_csv(
    "vendor,invoice,amount\nV001,001042,1205.00\n",
    source=Source.B,
    key_columns=["vendor", "invoice"],
    amount_column="amount",
)
result = reconcile(records_a, records_b)  # control difference: Decimal("45.00")
```

- CSV uses commas, double-quoted fields, and doubled double quotes for escaping.
  Fields containing commas or newlines must be quoted.
- The header is source record **1**; the first data record is **2**. A quoted field
  spanning physical lines is still part of one CSV record. `source_row` is a
  record ordinal, not necessarily a physical line number.
- Header names and column selections are exact, including case and surrounding
  whitespace. Missing headers, blank names, duplicate names (including unselected
  columns), and missing selected columns block ingestion. No mappings are guessed.
- Key values are strings, with only surrounding whitespace trimmed for matching.
  Leading zeroes, case, punctuation, and internal whitespace are preserved.
  Blank required key components block ingestion.
- `raw_fields` preserves every original field value as parsed by `csv`, including
  whitespace and embedded line endings. CSV quoting is decoded; stored evidence
  is never trimmed or transformed to match the finding key. Optional normalization
  occurs in the engine after ingestion.
- Blank records, extra or missing fields, malformed quoting, invalid amounts,
  and text read/decoding errors block ingestion. A valid header with no data
  produces an empty tuple. Duplicate **data keys** are retained for the engine
  to classify according to the selected reconciliation mode.
- Caller-owned streams are consumed from their current position and never closed.
  Open files with `newline=""` and an explicit encoding. For UTF-8 files with an
  optional byte-order mark, use `encoding="utf-8-sig"`; ingestion does not infer
  encodings or remove a byte-order mark from already-decoded text.

`IngestionError` exposes `source`, `source_row`, `column`, `value`, and `reason`
when applicable. Display `str(error)` for a concise diagnostic instead of a
traceback. Ingestion stops at the first error; it does not return partial results.

### XLSX ingestion

`inspect_xlsx_sheets(data: bytes, *, source=...)` lists ordinary worksheets in
stored order, including hidden worksheets. `inspect_xlsx_columns(data, *, source=...,
worksheet=...)` validates the selected sheet's row-1 text headers.

`ingest_xlsx(data, *, source=..., worksheet=..., key_columns=..., amount_column=...,
comparison_columns=())`
validates one worksheet and returns the same immutable `SourceRecord` tuple as CSV
ingestion. `source_row` is the actual worksheet row. Workbooks load read-only and
close on success or failure. See the [XLSX policies](#xlsx-worksheet-and-cell-policies)
for cell conversion, formulas, evidence, and blank-row behavior.

Expected workbook/input failures raise contextual `IngestionError`; unexpected
downstream programming errors propagate. `IngestionError` also exposes `worksheet`
for XLSX diagnostics. The engine and mapping-profile APIs remain format-agnostic.

### Monetary text grammar

`parse_amount` constructs `Decimal` directly from validated source text. There is
no float conversion, quantization, tolerance, currency conversion, or automatic
sign inversion. All fractional digits and trailing fractional zeroes are retained.

Supported forms include:

- plain amounts: `1200`, `1200.00`, `0`, `0.00`, `.125`, `1200.`;
- groups of three thousands digits: `1,200.00`, `1,234,567.8901`;
- an optional dollar prefix: `$1,200.00`;
- a leading sign before any dollar prefix: `-1200.00`, `-$1,200.00`, `+$1,200.00`;
- accounting negatives: `(1,200.00)`, `($1,200.00)`.

Only whitespace surrounding the entire value is ignored. The grammar uses ASCII
digits, comma thousands separators, and a period decimal separator. Parentheses
cannot be combined with an explicit sign. Blank amounts, malformed commas,
non-finite values, internal whitespace, other currency symbols, decimal-comma
locales, trailing signs, underscores, and scientific notation are rejected with
`AmountParseError` (wrapped in `IngestionError` with CSV record and column context
when ingesting CSV). No malformed amount is converted to zero.

## Known limitations

- Each run compares **two files** with **one primary amount column per side**.
  CSV must be comma-delimited UTF-8 (optional BOM); monetary text uses U.S.-style
  syntax. There is no locale inference, currency conversion, automatic sign
  correction or exchange-rate lookup.
- Discovery suggests bounded, deterministic mappings but never adopts them
  automatically or establishes accounting meaning. The UI skips automatic
  ranking above 1,024 column pairs. When ranking runs, top-eight seeds and
  at most 64 composite evaluations do not exhaust
  arbitrary key mappings. Evidence ranks and ties are not confidence estimates;
  numeric identifiers can be amount candidates. Manual mapping/profile adoption
  remains explicit. Normalization is opt-in per
  component, with only the four documented deterministic rules. There is no fuzzy
  matching, typo correction, accent stripping, transliteration, phonetic matching,
  arbitrary regex transformation, date-normalization system beyond existing input
  semantics, manual equivalence/alias table, or normalization-collision override.
- Possible-key-difference inspection uses complete, unmatched, occurrence-one
  baseline composite keys and suppresses ambiguity; it does not establish record
  correspondence. Its 25,000 rows/file, 100,000 combined signatures, and 20 displayed
  pairs are diagnostic-specific bounds, not engine capacity limits. Skipped,
  truncated, or empty searches are disclosed; warnings and their absence do not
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
  disclose unsearched work; limits are fixed and inference always needs review.
- Ordinary `.xlsx` is supported; legacy `.xls`, macro-enabled `.xlsm`, templates,
  and encrypted workbooks are not. XLSX uses one ordinary worksheet with text
  headers in row 1. Selected key/amount/secondary formulas are rejected; formulas are never
  recalculated and cached results are never used. Arbitrary layouts, merged
  headers, table/pivot interpretation, named ranges, and reconciling several
  worksheets at once are unsupported.
- XLSX evidence represents source cell values. Excel visual formatting, styles,
  comments, and calculated formula values are not reconstructed. Numeric Excel
  identifiers may already have lost leading zeroes before TallyDiff sees them;
  store meaningful leading zeroes as text. Date/time keys use openpyxl's ISO
  representation and may differ from a text date export.
- Secondary comparisons use exact original evidence only. There is no secondary
  normalization, fuzzy/date-smart equivalence, occurrence-count checking, row
  pairing, cross-field association check, or secondary subtotal/allocation validation.
- Configuration reuse uses explicit schema-version-5 JSON profile downloads,
  with valid versions 1–4 supported; versions 1–3 restore zero comparisons. Profiles require
  compatible columns and contain configuration only. There is no managed profile library, database,
  reconciliation history, accounting-system integration, authentication, or cloud
  collaboration/service. Run locally using the [launcher](docs/launcher.md).
- Inputs, evidence, and reports are held in memory. There is no streaming
  reconciliation or large-file capacity guarantee. The documented 100,000-group
  validation is a synthetic test scale, not a product limit or production
  performance guarantee. Large benchmark runs use CSV; moderate integration
  fixtures exercise XLSX and mixed formats.
- CSV reports retain matching-key text and exact numeric strings. Import untrusted
  reports as text with formula evaluation disabled; CSV quoting does not prevent
  spreadsheet formula execution. Composite-key labels joined with ` / ` are display
  text, not a reversible key serialization; use original inputs and source references.

No real or confidential financial data should be committed to this repository.
The repository intentionally has no software license; that decision remains with the owner.
