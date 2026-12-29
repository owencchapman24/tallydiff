# TallyDiff v1.0 release audit

The baseline is [v0.9.0](https://github.com/owencchapman24/tallydiff/tree/v0.9.0)
at `8dcf0cb`. The [tag checks](https://github.com/owencchapman24/tallydiff/actions/runs/52424244057)
passed 5,270 tests on Python 3.12 and 3.14. The changes on `v1.0-dev` still
need review. This audit does not designate a release candidate.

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

## Before a release candidate

1. **Approve the compatibility boundary.** Review the proposed rules and
   migration policy. Keep the documented shared key width prerequisite for
   Python callers or explicitly decide whether mixed widths should fail
   earlier. The app always pairs columns. Without normalization the Python
   engine can accept unequal tuple widths that cannot share a report mapping.
2. **Complete reliability checks.** Exercise wide, long and sparse synthetic
   worksheets and CSVs through upload, discovery, reconciliation and export.
   Record peak memory and failure behavior on a named target machine. Review
   workbook expansion, extreme worksheet dimensions, oversized profiles and
   interrupted exports. Define rejection limits from observations. Existing
   synthetic engine benchmarks alone do not establish end-to-end capacity.
3. **Exercise actual upgrade and install paths.** Use the candidate in a clean
   environment, including Windows. Run the [browser checklist](../README.md#manual-browser-release-acceptance)
   and the mixed-file restore. Check the wide-file notice, download contents,
   report reuse after edits and a failed restore without loss of current notes.
   Test the wheel with the dependency versions users will obtain or distribute
   tested constraints. The locked environment covers only one set of versions.
4. **Finish the demonstration.** Replace the historical screenshot. Show the
   built-in +245 case and one [balanced example](demo.md) through evidence,
   saved review, reopening and export. Put the user workflow first in the README
   and move detailed developer reference material into linked guides.
5. **Resolve distribution choices.** The repository currently omits a license
   deliberately. Retain that choice unless the owner authorizes a change.
   Make the release contents and support scope explicit. A native installer
   is optional.

## Release verification

Run the complete suite, lint, formatting, archive checks and installed-wheel
tests against the proposed version. Record an independent review of the final
diff. Check that only synthetic data goes into the release. Verify the candidate
and PR jobs on Python 3.12 and 3.14. After approval, verify the merge on
`main`, create the annotated tag on that exact commit and check the tag jobs.
The first GitHub Release should include the installation steps, known limits,
upgrade instructions, tested artifacts and checksums. Keep release publication
separate from the development branch.
