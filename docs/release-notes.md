# TallyDiff 1.0.0

**Release candidate · unpublished**

TallyDiff compares two CSV or Excel exports on your computer. Choose the
columns to match, trace each difference to its source rows and save a review
you can reopen. This build uses version `1.0.0` in the package and reports.

## Changes since v0.9.0

- **An easier first run on Windows.** Extract the Windows preview into a new
  folder and double-click **Start TallyDiff.cmd**. Allow internet access
  for setup. The launcher asks before installing uv. Choose **Try sample files**, then
  **Use sample columns** on Mapping. The example should give **+245** and
  **three exceptions**. See the [installation guide](launcher.md) for the
  Windows, source and Python wheel options.
- **More ways to keep your work.** Save the note, choose **Prepare review
  downloads**, then click **Download review session** and keep the JSON
  before changing the run or closing the tab. If the JSON exceeds 64 MiB,
  you can still download a reviewed CSV when that export succeeds.
  Only the JSON can restore annotations.
- **Stricter workbook checks.** TallyDiff rejects ambiguous Excel evidence
  such as two cells at the same address. Check the original ledger and get a
  corrected export before starting a new review. See the
  [workbook limits](reference.md#xlsx-worksheet-and-cell-policies).
- **Wide files stay usable.** Above 1,024 possible column pairs, choose the
  columns yourself or apply a saved mapping. For example, two 64-column files
  would otherwise require ranking 4,096 pairs.
- **A review you can try offline.** In the [split-payment example](case-study.md),
  both files total 415.50. Open the reports or restore the saved note to see
  why two receipts still need confirmation.

## Bring a review forward

1. Keep your previous installation, both original files, mapping profile and
   review JSON. Download the reviewed CSV as a readable backup.
2. Open the unchanged files in the same order. Select the same worksheets,
   apply the mapping and check the mode, tolerance and other settings.
3. Rerun, choose **Resume a saved review** and apply the JSON. Compare
   the exceptions, notes and dispositions before retiring the old copy.
   Even changing CSV line endings can prevent a restore.

The candidate reads mapping profiles v1–v5 and writes v5. If an old
profile exceeds the new 8 MiB limit, enter the same columns and settings
manually before rerunning. Review sessions remain at v1.
See [saved files and upgrades](compatibility.md) for the proposed 1.x
support policy.

## Known limits

The Windows preview may download Python and dependencies on first use.
The app is for one local user. Files and reports must fit in available
memory. Long sequences of replacements can increase Chrome memory use.
Save and download your review before reopening a busy tab.

Matching uses the columns you select. Bounded one-to-many matches still
require review. See [how the three modes work](reconciliation.md).
