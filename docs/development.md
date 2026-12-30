# Developing TallyDiff

Run the [verification commands](#development-and-verification) from the
repository root. To test a release in the UI, use the
[browser checklist](#manual-browser-release-acceptance). See the
[Python API contracts](python-api.md) for library behavior and the
[validation workloads](validation.md) for larger synthetic runs.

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

Import the public [Python APIs](python-api.md) from `tallydiff` and the
discovery interfaces from `tallydiff.discovery`. The engine operates
independently of discovery. The engine and export layer have no Streamlit
dependency. The UI performs no financial calculations. It displays
expected validation failures and lets unexpected errors propagate.

### Result and review identity

On every rerun the app checks the current configuration against a SHA-256
identifier before displaying results or downloads. The identifier covers
file contents and filenames, worksheets, ordered key pairs, amount columns,
mode, effective Decimal tolerance, ordered per-component normalization
flags and ordered secondary selections. Exact matching and all-false
normalization rules share the original exact identity. Only bounded mode
adds the bounded policy ID. Existing legacy identities stay unchanged.

Review search, categories, minimum delta, sorting, secondary-mismatch
filtering, evidence selection, profile filenames and JSON formatting
do not affect this identifier. Equivalent tolerances share an identity
even though profiles preserve fractional trailing zeroes. The completed
result displays its stored configuration and policy evidence.

[Review persistence](compatibility.md#review-sessions) uses a separate
binding that covers exact input bytes, configuration and completed result
evidence. It excludes filenames, annotations and review controls. The
financial result remains immutable.

## Development and verification

Run these commands from the checkout with [uv](https://docs.astral.sh/uv/).
Select Python 3.14 when creating the environment so Windows can use a
prebuilt wheel for the locked PyArrow version. Subsequent commands reuse
the project environment.

```bash
uv sync --locked --python 3.14
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv build
uv run --locked python -m scripts.check_release_artifacts
git diff --check
```

### Build the release archives

`uv.lock` pins runtime and development dependencies. `--locked` rejects a
stale lockfile. Streamlit and openpyxl are runtime dependencies. Tests and
linting use pytest and Ruff.

`uv build` uses an isolated Hatchling build to create a source distribution
and wheel under the ignored `dist/` directory. The [build configuration](../pyproject.toml)
lists each runtime module individually in both targets, including both
normalization modules. This keeps arbitrary package-local files out of
both archives, even if they have a `.py` extension. The wheel contains the
runtime modules and package metadata.

The source distribution also contains tests, developer scripts, project
metadata, the README, synthetic samples, guides, the CI workflow and local
Streamlit configuration. It includes the [walkthrough](tallydiff-walkthrough.gif)
and screenshots of the [sample](tallydiff-demo.png) and
[split payment](split-payment.png). Only individually named synthetic
samples and saved-file fixtures ship from their data directories. Build
exclusions cover `%SystemDrive%/`, `benchmark_output/`, caches, build output,
virtual environments, review patches and IDE files. `.gitignore` provides
additional workspace hygiene.

The [artifact checker](../scripts/check_release_artifacts.py) uses only
the standard library. It checks the exact intended files, metadata versions
and source bytes against the current checkout without extracting either
archive. When adding a guide or runtime module, update the source distribution
list in `pyproject.toml` and the checker's corresponding file list together.
For runtime modules, also update the wheel list and the
[release tests](../tests/test_release_artifacts.py).

### Refresh the split-payment example

The [case study](case-study.md) links to a small [review ZIP](split-payment-example.zip)
in the source distribution. The wheel and Windows preview omit that ZIP.
The [builder](../scripts/build_case_study.py) uses fixed synthetic records
and TallyDiff's public exports. It reads no local financial files. The two CSVs
keep the same line endings on every platform so the saved review reopens.

When the application version or export format changes, run
`uv run --locked python -m scripts.build_case_study`. Inspect the new
`dist/split-payment-example.zip` and repeat the [handoff](case-study.md#try-the-handoff)
before replacing the copy in `docs/`. Run `uv run --locked pytest tests/test_documentation.py`
to check the packaged example and the API walkthrough. Excel creation
timestamps may vary, so the tests compare sheet contents.

### Windows preview

After `uv build`, create and verify the preview from the same checkout.

```bash
uv run --locked python -m scripts.build_windows_preview
uv run --locked python -m scripts.build_windows_preview --check
```

The [preview builder](../scripts/build_windows_preview.py) verifies both
release archives before writing `dist/TallyDiff-Windows-preview.zip` and
its SHA-256 checksum. The ZIP includes the launcher, six synthetic CSVs
and application source with its lockfile. It uses the
[plain-text guide](windows-quick-start.txt) for both `Read me first.txt`
and `app/README.md`, keeping the instructions self-contained.

The [Windows launcher](launcher.md#windows-development-preview) selects
Python 3.12–3.14 for compatibility with the locked PyArrow wheels. The
first launch needs internet access to fetch dependencies.

On Windows, run `uv run --locked python -m scripts.windows_preview_smoke`.
The [smoke test](../scripts/windows_preview_smoke.py) verifies and extracts
the actual ZIP to a temporary directory. It uses an available Python
installation, uv on PATH and an empty package cache. It keeps port 8501
unavailable, checks the alternate loopback address against a captured
browser request and verifies server health on a first launch and an
offline restart. Streamlit AppTest runs the built-in sample from the
extracted application and checks for **+245** and **three exceptions**.
This default check leaves WinGet and the system browser alone.

### Prepare release downloads

Use a clean checkout of the commit being released. Build and test the
wheel, source archive and Windows preview together. Keep that checkout
and its `dist/` directory available for verification.

```sh
uv run --locked python -m scripts.prepare_release --output-dir dist/release
uv run --locked python -m scripts.prepare_release --output-dir dist/release --check
```

The [release script](../scripts/prepare_release.py) creates a new folder
with the wheel, source archive, Windows preview, split-payment example and
`SHA256SUMS`. It checks the named builds and takes the example from the
verified source archive. Other files in `dist/` stay out of the release.
It refuses to overwrite a folder. Use `--check` to detect extra, missing
or changed files without modifying the downloads.

Keep these exact downloads together. Different line endings in a checkout
or a different compressor can change archive checksums. Verify downloaded
copies with `sha256sum --check SHA256SUMS` from their folder, or compare
`Get-FileHash -Algorithm SHA256` for each file with its entry on Windows.
The script does not upload files, create a Git tag or publish a release.

### Continuous integration

[CI](../.github/workflows/ci.yml) runs on pushes and pull requests. Actions
are pinned to commits. The setup action installs uv **0.12.23**. The
workflow has no deployment or publishing step.

- The Windows job uses Python **3.12** for launcher tests and preview
  tooling. It builds and checks the distribution archives, then exercises
  the extracted ZIP and offline restart.
- On pushes to `v1.0-dev`, a disposable GitHub-hosted Windows runner also
  runs `--clean-install`. This check hides existing build tools, answers
  the launcher's WinGet prompt, installs uv for that user and downloads a
  separate managed Python runtime. It can reopen the launcher after
  installation. Check the log for a browser connection. An unobserved
  default browser connection produces a warning, so a passing job alone
  cannot confirm that a browser window opened.
- Linux jobs use Python **3.12** (the minimum) and **3.14**. Each starts
  from a clean checkout, installs locked dependencies without restoring
  an environment cache and runs the full suite, lint and formatting checks.
  Windows-specific tests skip on Linux. The jobs seed local files as
  exclusion checks before building both package formats in isolation and
  inspecting the archives.

Each Linux job exports hashed, locked runtime requirements. It creates a
fresh virtual environment outside the checkout, installs those exact
dependencies and that run's wheel with `--no-deps`, then runs a copy of
[`scripts/review_smoke.py`](../scripts/review_smoke.py) with Python's
`-I` isolation flag from outside the checkout. The test uses public APIs to
verify package provenance and version, review round trips and exports,
bounded correspondence and mapping-profile v5. CI also checks both
launcher help commands and replays the
[saved-file upgrade tests](../tests/test_release_compatibility.py) against
the installed wheel.

### Test coverage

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
both discovery and ingestion. See the [Windows results](v1-readiness.md#stage-3-reliability-checks).

### Discovery verification and benchmark

Discovery tests cover immutable CSV/XLSX observations, exact comparison facts,
deterministic suggestions and leading ties, strict warning thresholds, explicit
adoption, signature-budget early exits, ambiguity suppression, display truncation,
and session cache reuse/invalidation. AppTests also verify malformed replacement
inputs, worksheet/filename changes, manual/profile precedence, and isolation of
completed reconciliation, annotations, and prepared review downloads.

Run the discovery benchmark from the repository root.

```powershell
uv run python -m scripts.discovery_benchmark --rows 1000 5000 20000
```

Sizes are data rows **per file**, with deterministic synthetic 12-column CSV
workloads by default (`--columns` permits 10–12). Existing broad comparison phases
remain in the JSON output. Its additional `v08_workflows` cases measure File A and
File B discovery separately and together, key/amount suggestions, selected
two-component `compare_key_mapping()` and `compare_amount_columns()` evidence,
and `find_possible_key_differences()`. One scenario contains genuine one-component
differences. Another suppresses ambiguous signature groups.

Input generation is outside measured operations. Wall-clock timings come from an
untraced `time.perf_counter` pass. Allocations come from a separate `tracemalloc`
pass over the same inputs. Output records evaluation/candidate counts, evaluated
versus skipped searches, display truncation, and deterministic content checksums.
The timing and allocation passes must agree on result observations. Completed
workflow checksums include exact Decimal text and returned candidate values.

Memory readings cover **Python allocations**. They exclude process RSS
and native allocations. Absolute phase peaks include retained snapshots
and small report allocations. Incremental peaks subtract allocations
present at phase start. Combined discovery time sums A and B timings.
The combined peak is the maximum sequential measurement, with A retained
during B. The JSON includes the full methodology. These observations
set no CI performance threshold or machine-independent capacity or speed
guarantee. Keep optional captured JSON in the ignored, unpackaged
`benchmark_output/` directory. Do not commit benchmark output or uploaded
financial records.

### Manual browser release acceptance

#### Windows preview checks

Follow the [first-run guide](launcher.md#try-the-example-and-save-your-work).
Use the explicit sample shortcut once and then repeat with manual mappings.
Check the results links, the reminder before changing settings and the
saved note after restoring the JSON in a fresh tab. Include the
[Chrome panel retention check](v1-readiness.md#chrome-panel-retention)
after Streamlit upgrades.

#### v0.9 workflow checks

Use a fresh browser session and synthetic data. Check these interactions
in the browser as well as with Streamlit AppTest. For the manual mapping
steps, pair Vendor ID with Supplier and Invoice Number with Invoice Ref,
then pair Invoice Amount with Gross Amount.

1. Turn on **Try sample files**. Confirm that the mapping starts empty and
   that selecting a suggestion does nothing until you apply it. Follow the
   [manual sample workflow](reference.md#sample-workflow) and verify
   **+245** and three exceptions.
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
   Use the [two zero-difference demos](demo.md) to check complete
   matches, secondary exceptions, split payments and review restoration.

#### Historical v0.7.0 browser evidence

These two v0.7.0 checks passed in a manual browser test. Their scope is
limited to that release. To repeat them, run the app locally with
`sample_data/file_a.csv` and `sample_data/file_b.csv`, use the three
pairs above and verify the [sample workflow](../README.md#sample-workflow).
Record observations in a real browser alongside automated test results.

**Passed — preparing downloads while editing a note**

For **V001 / 1042**, clicking the note form's Prepare button directly while the
textarea remained focused, without clicking Save note first, exported the exact
two-line note `=1+2\nFollow-up café` in JSON. The reviewed CSV preserved every
original reconciliation cell and appended the review fields. Its note was
`Note: ` followed by that exact multiline text in one logical CSV cell. The
previously discovered focused-textarea/Prepare defect is fixed.

1. Run reconciliation, select **V001 / 1042**, enter a baseline Analyst note,
   click **Save note**, and prepare downloads.
2. Replace the note with exactly two lines, `=1+2` and `Follow-up café`. While the
   textarea retains focus, click the **Prepare review downloads** submit control
   in its note form directly. Do not click Save note or deliberately blur first.
3. Download and parse both artifacts. For matching key `['V001', '1042']`, JSON
   must contain `=1+2\nFollow-up café` exactly. The reviewed CSV must contain one
   logical note cell with `Note: ` followed by that same multiline text. Exporting
   the baseline value is a failure.
4. Confirm the caption explains that Save note or Prepare commits the note and
   that disposition saves independently. Enter a note over 16,384 UTF-8 bytes and
   submit Prepare. It must show a concise error, retain editable text and the
   committed valid note, and avoid preparing a new snapshot. Prior current
   downloads, if present, must still contain the previously prepared valid note.
   Record the browser result. Automated tests alone do not mark this check PASS.

**Passed — native dataframe sorting and editor alignment**

Native frontend sorting on **Delta (A - B)** displayed **V004 / 1045 (-300)**,
**V001 / 1042 (+45)**, then **V003 / 1044 (+500)**. Selecting V004 / 1045 showed
the correct key, **File B only** category, no File A records, and File B evidence
with Supplier **V004**, Invoice Ref **1045**, and Gross Amount **300**. After
setting **Review complete**, saving `native-sort-test-V004`, and excluding
Review complete in the disposition filter, V004 disappeared. Only V001 and V003
remained. Neither became selected, and the Analyst review editor did not transfer
to another row.

1. Sort the exception dataframe using its frontend column header, including
   descending **Matching key** order. Select a visually identified row after the
   sort, and record its canonical key.
2. Confirm that the editor and original evidence belong to that exact key.
   For **V004 / 1045**, check the File B-only evidence and delta **-300**.
3. Change that row's disposition and note, then submit **Prepare review downloads**
   to commit the note and prepare the files. Inspect the session JSON. Only the
   recorded key's annotation may change.
4. Set the disposition filter to exclude the edited row's new disposition.
   Confirm the row disappears and its selection/editor does not transfer to a
   different row. Correct alignment and isolation throughout are required to
   pass. Any mismatch is a release blocker.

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
supplement deliberately added a secondary comparison in a fresh context. Its
primary Exact match remained 800/800/0, separate from the main isolation run.

That run wrote `benchmark_output/stage10a-real-browser/acceptance-report.html`
and per-assertion screenshots, traces and downloads to an ignored local
directory. The repository excludes those artifacts. These results cover the
recorded Chrome observations. Other browsers and the additional procedures
below require separate verification.

The Stage 10 checklist below is retained for repeat testing. Checked items are
supported by recorded browser observations. Unchecked procedures were not
independently executed in full as written. Recorded XLSX runs used **North** and
**South** with different schemas in both file roles. Changed-byte replacements
used different filenames, so the same-filename variant remains unchecked.
Scenario C expanded candidate evidence. The full source-profile expansion
sequence below was not separately executed after completing reconciliation.
Use only local synthetic fixtures and fresh uploads where appropriate.

For workbook checks, create a two-sheet XLSX with sheets **One** and **Two**, each
containing the File A sample headers and rows. Make a byte-identical copy with a
different filename **without resaving the workbook**, plus a separate copy whose
cell value has changed. Use the following pair to check warnings and key
differences.

**File A**

```csv
vendor,invoice,amount
Vendor-17,INV-002,10
```

**File B**

```csv
supplier,ref,gross
Vendor-17,INV-003,9
```

- [x] **CSV discovery and explicit adoption.** Upload the standard sample pair.
  Verify three rows/columns per side under **Discovery — advisory**. Select the
  vendor/invoice composite and amount candidates named in the
  [sample walkthrough](reference.md#sample-workflow).
  Selection alone must leave manual mappings empty. Click **Use selected key
  mapping** and **Use selected amount mapping**. Only their documented settings
  may change, without running reconciliation.
- [x] **Multi-sheet XLSX.** Upload the two-sheet workbook. No sheet, source profile,
  or mapping may be guessed before an explicit choice. Choose a worksheet and verify
  that its columns/profile appear. Changing worksheets must reset mappings/results.
- [x] **Filename-only XLSX rename.** With a worksheet selected, upload the byte-identical
  renamed copy in the same source role. That worksheet and its discovery facts must remain
  selected/current. Existing upload-triggered mapping/result resets still apply.
- [ ] **Changed workbook bytes.** Upload the changed two-sheet copy, even under the
  same filename. The previous worksheet choice and dependent diagnostics must be
  hidden until a worksheet is explicitly selected again.
- [ ] **Selected-configuration warnings.** Upload the tiny CSVs and manually map
  vendor ↔ supplier, invoice ↔ ref, amount ↔ gross. Verify zero baseline overlap
  under **Configuration diagnostics — advisory**, regardless of the suggestion
  leader, with Run still enabled. Enable a key normalization rule and verify the
  baseline limitation is disclosed. Turn it off before the next check.
- [ ] **Explicit key-difference inspection.** With that valid composite mapping,
  verify no candidate table appears until **Inspect possible key differences** is
  clicked. Expect one candidate showing both full keys, the invoice difference,
  shared vendor evidence, and the not-verified-matches disclaimer. Change the key
  mapping. Stale output must disappear without a fresh automatic search.
- [ ] **Manual/profile precedence.** Use **Apply profile** for a compatible saved
  profile, then edit a mapping manually. Browsing or selecting discovery candidates
  must not overwrite either configuration. Enable a normalization rule, then adopt
  a key candidate explicitly. Its rules must reset OFF. Re-enable a rule and adopt
  an amount candidate. Keys and normalization must remain unchanged.
- [ ] **Reconciliation/review isolation.** Run the standard sample, save a note and
  disposition on V001 / 1042, and prepare review downloads. Expand profiles, select
  advisory candidates without adoption, inspect possible differences, and change
  review filters. Completed totals, selected mappings, committed annotations, and
  prepared download contents must remain unchanged. If a filter hides the selected
  key, its editor must disappear. Confirm no other key inherits it.
- [x] **Run the selected configuration.** Restore the sample's exact mappings,
  Unique records mode, tolerance `0`, normalization OFF, and zero secondary fields.
  Click **Run reconciliation** and confirm **2550**, **2305**, **+245**, all four
  documented categories, and the three-group exception export. Discovery must not
  substitute the suggestion leader or alter calculations.
