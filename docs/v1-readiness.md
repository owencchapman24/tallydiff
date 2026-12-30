# TallyDiff v1.0 release audit

The baseline is [v0.9.0](https://github.com/owencchapman24/tallydiff/tree/v0.9.0)
at `8dcf0cb`. The [tag checks](https://github.com/owencchapman24/tallydiff/actions/runs/52424244057)
passed 5,270 tests on Python 3.12 and 3.14. The first audited development
commit, [565f334](https://github.com/owencchapman24/tallydiff/commit/565f33419a9d1bc2f4372a64e74ea81fb1114391),
passed [CI run 97](https://github.com/owencchapman24/tallydiff/actions/runs/52432934040)
with 5,290 tests and seven subtests on each interpreter. The [first Windows
preview](https://github.com/owencchapman24/tallydiff/commit/89f7318b1387260a8e23c779dceaa02e22a2b68e)
passed [CI run 99](https://github.com/owencchapman24/tallydiff/actions/runs/52456263857).
Each Linux job passed 5,360 tests and seven subtests. The Windows launcher
job passed 27 tests, including the nine skipped on Linux. Development continues.

The goal is a first formal release of the local two-file workflow. Preserve
the three existing modes, explicit mapping choices, exact financial evidence
and separate analyst annotations. Bounded one-to-many remains the limit of
inference. Automatic fuzzy matching, many-to-many allocation, accounts and
hosted storage are outside this release.

## Findings and actions

| Priority | Evidence from v0.9.0 | Action on this branch |
| --- | --- | --- |
| Preserve analyst work | Review preparation stopped at the JSON size check before it could produce a reviewed CSV. Reproduced by lowering the limit in AppTest. | A size-only failure offers the complete reviewed CSV and a warning. Other validation failures still block export. Test edits, filters, reset and retry at the exact boundary. |
| Keep wide files usable | Two 64-column synthetic inputs produced 4,096 tied key candidates and 4,096 tied amount candidates. The expander could be closed. | Skip both automatic rankings above 1,024 column pairs. Preserve explicit mapping, saved profiles and selected diagnostics. Test both sides of the boundary. |
| Protect saved files | Earlier tests covered generated schemas and fixed JSON. A full upgrade from tagged writers through an installed wheel was missing. | Replay exported versions 1–5 and a mixed XLSX/CSV review. Reject a changed worksheet or line endings even when totals agree. |
| Keep local inputs private | The build selected every CSV in the sample folder. The archive check could only catch an extra file after packaging. | Name all six samples and each synthetic test fixture individually. Seed extra files during CI and verify both archives. |
| Make results predictable | A balanced settlement can still have six review items. Workbook guidance referred to a pre-release format. | Check [a worked example](reconciliation.md) in all three modes. Separate application and file format versions in the [upgrade policy](compatibility.md). |
| Make a first run reproducible | Installation instructions assumed a checkout or an installed wheel. | Give a [source and wheel walkthrough](launcher.md), test both command entry points and check the built-in sample. |

The automatic suggestion budget is a UI policy. It bounds column combinations,
not input size or memory use. The Python discovery API still evaluates every
single-column pair. The size fallback preserves the CSV only when that export
also succeeds. It cannot re-create a resumable session.

## Stage 3 reliability checks

Run `uv run --locked python -m scripts.workflow_benchmark` from the checkout.
These synthetic results come from Windows 11 build 26300, CPython 3.12.16
and openpyxl 3.1.5. Each row describes two files with the same dimensions.
The command times one pass and uses `tracemalloc` on another. It starts
with in-memory file bytes and an explicit mapping. It measures discovery,
ingestion, unique reconciliation, the report snapshot, HTML and XLSX.
Fixture generation, automatic suggestions, browser interaction and export
read-back are outside those measurements. Peaks cover Python allocations
during the pass. Native memory and process working set can be higher.

| Formats | Rows × columns per file | Seconds | Peak MiB | Result |
| --- | ---: | ---: | ---: | --- |
| CSV / CSV | 1,000 × 4 | 1.053 | 13.45 | +1, one exception |
| XLSX / XLSX | 1,000 × 4 | 1.318 | 13.44 | +1, one exception |
| CSV / XLSX | 24 × 64 | 0.088 | 1.86 | +1, one exception |
| Sparse XLSX / XLSX | 60 × 128 | 0.171 | 2.53 | +1, one exception |
| CSV / XLSX with a blank interior row | 3 × 4 | 0.003 | 0.26 | Both readers stopped at File B, Ledger row 3 |

Each valid case verifies totals, the exact exception key, all HTML finding
keys, workbook summary counts and every ordered source field after reopening
the workbook. File B is reversed to distinguish worksheet position from key
order. A rejected input must stop before reconciliation.

Separate Streamlit AppTest runs exercised those five pairs through upload.
The four valid pairs also completed mapping, Run, report verification, note
saving and review restoration. The invalid upload offered no downloads.

One Windows AppTest process then replaced both uploads three times. It ran
4,000 × 4 CSVs, 4,000 × 4 workbooks, 250 × 128 sparse workbooks and the
first CSV pair again. Each run verified both reports and restored a saved
note. Old results and downloads disappeared on replacement. The process
started at 74.74 MiB after imports and reached a peak working set of
202.77 MiB, including fixture generation and report read-back. This
measurement excludes a browser. For both report formats, an explicit
Streamlit rerun during export preserved the review and the other report,
published no partial download and allowed a manual retry.

### Chrome panel retention

On Windows with Streamlit 1.65.0 and Chrome 159, interrupted transitions
on expandable sections could leave earlier panels reachable through the
page's transition tracker. TallyDiff disables the border and header
transitions on these panels. Their controls stay mounted when collapsed.

Recheck this after Streamlit upgrades because the workaround depends on
the rendered markup. Start `uv run --locked tallydiff` and, with Chrome
installed, run the following in a second terminal from the checkout.

```sh
uv run --locked --with playwright python -m scripts.browser_panels
```

Use the same `--port` for both commands if the default is busy. This
optional check uses a fresh headless browser and the built-in sample.
It opens the mapping profile with Enter, closes it with Space and removes
the sample 20 times. It checks for detached panels after garbage collection.
Measure whole-browser memory separately during sustained reconciliations,
without forcing collection during the workload.

### Chrome endurance and measurement overhead

The Windows test replaced a 1,000-row CSV under the same filename 120 times
in one Chrome 159 tab. Each cycle required a fresh mapping, checked both
totals and the difference, downloaded the review JSON and verified every
ordered exception key and the result fingerprint. The server stayed below
144 MiB at the sampled checkpoints.

The Playwright run showed rising renderer memory. A separate headless Chrome
profile used an in-page test driver and external process sampling with no
debugger attached. The two runs produced identical result fingerprints for
all 120 cycles. The app renderer's median private bytes were 271.5 MiB in
cycles 61–90 and 271.2 MiB in cycles 91–120 in the second run. The entire
browser's median working set was 907 and 910 MiB over those intervals.

In a third profile, enabling network logging only during cycles 41–80
increased four renderer buffer size classes from 0.38 to 7.27 MiB combined.
By cycle 90, after stopping logging, they were back at 0.38 MiB. Logging
accounts for part of the growth. Use a separate run without a debugger to
evaluate sustained memory use. These observations cover one synthetic
workload and machine.

Two faster runs without a debugger completed 240 cycles each with matching
results. Over cycles 121–240 the app renderer's private memory still rose
by an estimated 0.35 MiB per cycle. A diagnostic run that cleared the page's
performance marks and measures after each cycle still grew by 0.21 MiB per
cycle. Clearing those entries would discard useful diagnostics. A separate
120-cycle trial deferring CSV downloads showed no consistent benefit either.
Neither experiment changed the shipped app. The longer runs leave the
upper bound on memory in a busy tab unresolved.

### Stage 4 first run

The [Windows launcher](launcher.md) uses the source lockfile and asks before
installing uv. A standalone executable would need a bundled Python runtime,
Streamlit's web assets, an update path and a review of redistribution terms.
This preview keeps the existing package and requires first-run setup.
The built-in example offers a single explicit mapping choice. Uploaded
records still require manual choices or a deliberately applied suggestion
or profile.

In [CI run 103](https://github.com/owencchapman24/tallydiff/actions/runs/52522406878/job/162494898068),
the launcher installed uv through WinGet on a disposable Windows Server 2025
runner. The test hid the build tools from the launcher, used empty package
and Python directories, and observed the default browser (Edge) connect to
the app. Python 3.14.11 ran the built-in example with **+245** and **three
exceptions**. A separate test verified an offline restart with port 8501 busy.
The launcher requests Python 3.12–3.14 because the locked PyArrow version
lacks a Windows wheel for Python 3.15.

On Windows 11, a fresh extraction of the same ZIP (verified by SHA-256)
used an isolated copy of uv, downloaded Python 3.14.11 and installed 40
packages. Headless Chrome and Edge opened the captured local address.
Both restored byte-identical review JSON in a fresh session and exported
the note to CSV, HTML and XLSX. Chrome also rejected a mismatched session
without altering the current review. These checks cover the build at
`2061a82`. Repeat the interactive first run on a clean Windows 11 desktop
for the release candidate, including Explorer extraction and any OS prompts.

During setup, the Mapping tab could appear several seconds before its
controls. Files now displays a progress message until those controls are
ready. To check the rest of the workflow, follow the
[save and reopen example](launcher.md#try-the-example-and-save-your-work).
Check that the results links scroll within the current tab, a saved edit
triggers a reminder on Files, Mapping and Run, and the restored review
downloads as identical JSON. Repeat with the [split payment](demo.md#2-did-two-receipts-pay-one-invoice).
Check the signed difference, receipt references and saved note in the
reviewed CSV and annotated reports.

### Stage 5 demonstration

[CI run 104](https://github.com/owencchapman24/tallydiff/actions/runs/52635770206)
passed on `524bcf3`. The Windows preview from that commit reproduced the
built-in example and restored identical review JSON in Chrome and Edge.

The [split-payment download](split-payment-example.zip) was checked
separately against that preview. Chrome loaded the bundled mapping and
restored the Treasury follow-up. The four exports for the mapping, review,
reviewed CSV and HTML matched byte for byte. All five Excel sheets matched.
Chrome and Edge also opened the HTML report with networking and JavaScript
disabled.

[CI run 105](https://github.com/owencchapman24/tallydiff/actions/runs/52639884615)
passed on the Stage 5 handoff at `abf1aa7`. Python 3.12 and 3.14 each passed
5,373 tests and seven subtests, with 16 skips. Windows passed 34 launcher
tests, including checks specific to Windows. Edge connected after setup
through WinGet. These results cover the last build with version `0.9.0`.

### Input and export limits

- **Workbooks.** One 1,000 × 128 dense sheet occupied 623,517 bytes on disk
  and 7,392,132 bytes uncompressed. A 2,000 × 128 sheet with just three
  populated fields per row occupied 44,457 bytes and 338,507 bytes respectively.
  Holding discovery and ingestion for two such sparse files peaked at 19.56 MiB.
  Limit the width times populated data rows to **2,097,152** per sheet,
  enough for two columns across Excel's full height. At the dense example's
  average size, this many cells would take about 116 MiB of XML. Allow
  **256 MiB** of declared uncompressed data across the workbook for other
  parts and variation in field length. An accepted pair can still exceed memory or report limits.
- **Physical rows.** Inspect coordinates before openpyxl can collapse duplicate
  cells or skip repeated rows. The read-only parser adapter depends on
  openpyxl internals. Rerun the XLSX and historical upgrade suites on each
  dependency update. The tests include a format-only cell at XFD1048576,
  an invalid shared-string index and a repeated amount at B3.
- **Profiles.** Tagged examples used 244–596 bytes. A synthetic 16,384-column
  v5 profile with two keys and 32-character multilingual headings took
  6,160,918 bytes. The **8 MiB** budget permits that case. A valid mapping
  can still run when its canonical download would exceed the budget.
- **Review JSON.** For 1,024 reviews with the same 8,192-byte note, peak
  traced allocations during export fell from 64.78 to 8.24 MiB in separate
  processes. The 8,459,475 output bytes matched exactly. With the limit
  temporarily reduced to 1 MiB, rejection peaked at 1.14 MiB. The normal
  limit remains **64 MiB**.

## Stage 6 release candidate

The [candidate notes](release-notes.md) describe the proposed 1.0.0 build.
The application version changed independently of the file formats. The
[regenerated example](development.md#refresh-the-split-payment-example)
keeps both CSV inputs, the mapping, the saved review and the reviewed CSV
byte for byte. The reports now identify TallyDiff 1.0.0.

### Local verification

These results cover the candidate built on `abf1aa7` with the local version
and documentation changes. CI run 105 predates those changes.

- **Package checks.** On Windows 11, Python 3.12.16 passed 5,389 tests
  and seven subtests across 70 modules. The lock, lint, formatting and
  archive checks passed. Independent review checked the version changes,
  the synthetic example and the file lists for the wheel, source archive
  and Windows preview. The upgrade notes now distinguish preparing a
  download from saving it, and explain the 8 MiB profile limit.
- **Installed wheel.** Two clean environments outside the checkout ran
  both command entry points, verified all 22 runtime files against the
  wheel and passed the report, review and historical upgrade checks.
  Python 3.12.16 used the lockfile with Streamlit 1.65.0 and PyArrow 25.0.1.
  Python 3.14.8 resolved Streamlit 1.69.0 and PyArrow 26.0.1 from the wheel
  requirements. Both used openpyxl 3.1.5.
- **Windows preview.** A temporary extraction with uv available downloaded
  Python 3.14.11. Headless Chrome 159 and Edge 159 reproduced **+245** and
  three exceptions, reopened the saved review and completed the
  [split-payment handoff](case-study.md#try-the-handoff). The mapping,
  review JSON, reviewed CSV and HTML matched byte for byte. All five
  workbook sheets matched. Both browsers opened the HTML offline with
  JavaScript disabled. A separate first launch and offline restart passed
  with port 8501 occupied.
- **Historical review.** Both browsers restored the v0.9.0 XLSX/CSV review
  on **Current**, including the **+0.01** difference, both dispositions
  and the multiline note. The saved JSON matched the original bytes.
  Switching to **Archive** or converting the CSV to CRLF made the old
  review ineligible. Each failed restore preserved the existing note,
  disposition, JSON, both CSVs and both annotated reports.
- **Mapping and editing.** Chrome exercised manual and suggested mappings
  with both dependency sets. Sorting by delta and editing V004 / 1045
  changed only that key. A 16,385-byte draft left the last valid downloads
  intact. Filtering the row out cleared the editor. A saved edit invalidated
  the annotated HTML. A repeat run retained the note. A 64-column CSV
  and workbook pair skipped automatic rankings and accepted an explicit
  profile. The HTML listed all 24 findings and the workbook preserved
  all 48 source records.
- **Interrupted reports.** In Chrome with the locked wheel, switching to
  Files while each annotated report was being prepared left no partial
  download. The note, disposition, JSON, both CSVs and the other report
  survived. Retrying each format reproduced all 7,800 findings, including
  a single **+1** exception. HTML referenced all 15,600 source records
  and XLSX preserved their original fields.

### Candidate CI and endurance

[CI run 107](https://github.com/owencchapman24/tallydiff/actions/runs/52646061341)
passed on [b12e6a7](https://github.com/owencchapman24/tallydiff/commit/b12e6a77fde1d341e7f581b09df1b1d92e6a2913).
Python 3.12 and 3.14 each passed 5,373 tests and seven subtests, skipped
25 Windows cases and verified the installed wheel. Windows passed all
43 launcher tests. Edge connected after WinGet setup on Windows Server
2025, and the sample passed with a fresh Python 3.14.11.

The preceding run reached a healthy server but failed during process
cleanup. The test now waits for the launcher to exit and checks that the
server port refuses connections. Only after both checks and an observed
browser connection can a child cleanup status of 255 become a warning.

The locked wheel completed 240 same-name replacements of a 1,000-row
CSV in a fresh Chrome profile. A temporary copy of Streamlit's frontend
ran the test actions without a debugger. All 240 fingerprints matched the
earlier run, and all 239,999 review entries had the expected keys and
order. The sampled server working set peaked at 144.05 MiB.

| Memory in MiB | Cycles 121–150, median | Cycles 211–240, median | After 60 seconds idle |
| --- | ---: | ---: | ---: |
| Chrome app renderer, private bytes | 291.17 | 322.98 | 185.64 |
| Chrome processes, summed working sets | 954.73 | 996.05 | 820.56 |
| Server working set | 142.72 | 143.50 | 144.01 |

Renderer memory grew by an estimated 0.334 MiB per cycle over cycles
121–240, close to the [earlier measurement](#chrome-endurance-and-measurement-overhead).
Memory fell during idle time. The run did not establish a plateau under
continuous use. Keep the long-session warning in the release notes.

## Before release

1. **Approve the compatibility boundary.** Review the [upgrade policy](compatibility.md)
   and [reconciliation rules](reconciliation.md). The candidate preserves
   v0.9.0 key-width behavior in all three modes. Python callers should use a common
   key width to support review and reporting.
2. **Review the operating limits.** Confirm the input limits for representative
   workloads and assess the [long-session memory results](#chrome-endurance-and-measurement-overhead).
   The synthetic browser checks do not establish a maximum for a busy tab.
3. **Check the Windows desktop experience.** Repeat the first run on a clean
   Windows 11 desktop. Include Explorer extraction, prompts, installation of
   uv and the default browser. Follow the
   [browser checklist](development.md#manual-browser-release-acceptance).
   Repeat the handoff and upgrade checks if the candidate changes.
4. **Confirm distribution scope.** The owner deferred the licensing decision.
   Leave the repository and package metadata without a license until the
   owner chooses one. Check the release contents and support scope against
   the [installation guide](launcher.md). A native installer is optional.

## Release verification

Run the complete suite, lint, formatting, archive checks and installed-wheel
tests against the proposed version. Record an independent review of the final
diff. Check that only synthetic data goes into the release. Verify the candidate
and PR jobs on Python 3.12 and 3.14. After approval, verify the merge on
`main`, create the annotated tag on that exact commit and check the tag jobs.
The first GitHub Release should include the installation steps, known limits,
upgrade instructions and [verified downloads and checksums](development.md#prepare-release-downloads).
Keep release publication separate from the development branch.
