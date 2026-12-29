# Saved files and upgrades

This is the proposed support policy for TallyDiff 1.x. The tables below
describe formats already read by v0.9.0. An application release, a mapping
profile, a review session and a workbook each have their own version number.

## Before upgrading

Keep the original files **byte for byte**, the mapping profile and the
review-session JSON. Save any draft note before leaving its row. Keep a
copy of the earlier application or its tagged source until you have checked
your review in the new version. A reviewed CSV is a readable backup of
annotations. Only the JSON can reapply them in TallyDiff.

The development reader checks [workbook size and structure](reference.md#xlsx-worksheet-and-cell-policies)
before accepting the original inputs. An earlier version could skip a repeated
row or use the last of two cells at the same address. For example, two amounts
of 2 and 100 stored at B3 could be read as 100. Such a worksheet now fails
validation. Verify the source ledger and obtain a corrected export. Keep the
old reviewed CSV for reference and start a new review for the corrected data.

## Mapping profiles

The proposed 1.x reader accepts all five existing profile schemas. Loading
an older document is an in-memory operation. **Download mapping profile**
writes a new v5 document and leaves the original alone.

The development reader and writer each allow **8 MiB** of UTF-8 JSON, counting
an optional leading byte order mark on input and the final newline on output.
All five schemas fit within the parser's eight nesting levels and 32-character
limit on JSON number tokens. The tolerance remains a decimal string.
An oversized profile can be replaced by manually mapping the same columns and
settings. Check every option before attempting a review restore.

| Schema | First tagged writer | What is carried forward |
| --- | --- | --- |
| 1 | v0.2.0 | Ordered key pairs, amount columns and exact tolerance. Use unique mode. |
| 2 | v0.3.0 | Also preserve unique or grouped mode. |
| 3 | v0.4.0 | Also preserve each key component's normalization settings. |
| 4 | v0.5.0 | Also preserve the ordered secondary comparisons. |
| 5 | v0.6.0 | Also preserve the explicit bounded mode and its fixed policy identifier. |

Missing historical options remain off. Loading an older profile must never
enable inference. The mapping is directional. Check both sets of columns
before applying it. A profile contains neither a worksheet selection nor the
original records.

## Review sessions

The proposed 1.x reader accepts **session v1** from v0.7.0 onward. Rerun
the original reconciliation, choose **Resume a saved review**, and apply
the JSON. Check the exception count, dispositions and notes. Application
updates alone should not invalidate a review.

Session v1 retains its **64 MiB** limit and byte layout. The writer validates
the entire review before writing it in chunks. A size failure never produces a
partial session. Save the reviewed CSV if offered.

The restore must validate the complete session against the original input
bytes, source roles and formats, worksheets, configuration and result evidence.
Renaming an unchanged file is fine. Re-saving a workbook or converting line
endings can change its identity. Even identical rows on a different worksheet
must fail validation. Never attach notes by row position or by approximate
key matching. A failed import must leave the existing annotations intact.

If validation fails, check the originals and settings before retrying.
If a documented correctness fix changes the result, reopen the old review
with its original version, export the reviewed CSV and review the differences
manually in the new run. Keep both copies.

## Reports

| Output | Proposed compatibility boundary for 1.x |
| --- | --- |
| Exception CSV and reviewed CSV | Retain the documented field order and meaning for each mode and optional comparison configuration. The reviewed CSV adds disposition and note columns. |
| XLSX format 1 | Preserve [sheet names, order, headings and value encodings](python-api.md#xlsx-reporting), including decimal text, JSON fields and the optional review sheet. |
| HTML format 1 | Preserve an offline summary of the complete result. Presentation, wording and HTML structure may change. |

Use the workbook format version on **Summary** when reading a workbook
programmatically. Layout, styling, archive bytes and explanatory copy can
change without a schema change. Reports cannot restore a session.

## Changing a format

- Keep the [reconciliation rules](reconciliation.md) stable for 1.x. Publish
  any correctness fix that can change totals, categories, exception membership
  or restore eligibility, with an example and the upgrade steps.
- Give an incompatible representation a new format version. Keep readers
  for the historical profiles and sessions above throughout 1.x. Reject
  unsupported versions, unknown policies and invalid documents explicitly.
  Do not reinterpret an old policy ID or silently downgrade a new file.
- Before changing a writer, retain a synthetic example from the old writer.
  Run all existing examples through the candidate, test rejection of
  mismatched inputs and describe any required conversion in the release notes.
  Do not overwrite reference files to make a failing upgrade test pass.

## Reproduce the upgrade check

Run `uv run --locked --python 3.14 pytest tests/test_release_compatibility.py`. The same
test runs with the installed wheel in CI. For a manual check use the
[synthetic fixtures](../tests/fixtures/upgrade/) as follows.

1. Open `invoices.xlsx` as File A, choose **Current**, and open
   `payments.csv` as File B. Apply `profile-v0.9.0.json` and run.
2. Verify a **+0.01** difference. The split payment and department mismatch
   each need review despite zero deltas. The one-cent difference is within
   tolerance.
3. Apply `review-v0.9.0.json`. Verify the completed split, the follow-up
   disposition and the two-line note ending in `Contact Renée.` Check both
   annotated reports. Repeat using **Archive**. The rows are identical, but
   restoring the review must fail.

The fixture files came from the public export functions in isolated copies
of the tagged sources. For this case v0.6.0 through v0.9.0 wrote identical
v5 profiles. Versions v0.7.0 through v0.9.0 wrote identical session JSON.
Only one copy of each identical output is stored. The two input files use
synthetic records. Preserve the original XLSX bytes and the CSV's LF endings.
