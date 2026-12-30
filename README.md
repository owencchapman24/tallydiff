# TallyDiff

**Find the records behind a difference between two financial exports.**
Match CSV and Excel files by the columns you choose, trace each exception
to the original rows, and save your review for the next person.

TallyDiff runs on your computer. The built-in example takes you from two
invoice lists to a **+245** difference in three steps. You can try it
without sharing any financial data.

[Quick start](#quick-start) · [See the figures](#sample-workflow) ·
[Split-payment case study](docs/case-study.md) · [User guide](docs/reference.md)

**Want to see the output first?** [Download a sample review](docs/split-payment-example.zip).
Extract the ZIP and open `report.html` in your browser or `report.xlsx` in
Excel. The example includes the original synthetic records and one open question.

![Invoice walkthrough from column mapping to a +245 difference, source records, a saved review and annotated reports](docs/tallydiff-walkthrough.gif)

[View a still screenshot](docs/tallydiff-demo.png) or
[follow the written walkthrough](docs/launcher.md#try-the-example-and-save-your-work).

## Quick start

This branch is testing the **1.0.0 release candidate**.
See [what changed and how to upgrade](docs/release-notes.md).
The latest tagged version is
[v0.9.0](https://github.com/owencchapman24/tallydiff/tree/v0.9.0).
For that version, use the [release instructions](docs/launcher.md#first-installation-from-the-v090-release).

**Windows preview** — [Download the development ZIP](https://github.com/owencchapman24/tallydiff/archive/refs/heads/v1.0-dev.zip),
choose **Extract All** into a new, empty folder, then open the extracted folder
and double-click **Start TallyDiff.cmd**. The first start needs internet access.
If asked, press **Y** to install [uv](https://docs.astral.sh/uv/) with WinGet
or **N** to stop. Keep the window open while you work.

**From a terminal** — With uv installed, run this command in the project folder.

```sh
uv run --locked --python 3.14 tallydiff
```

Open the printed local address, normally <http://127.0.0.1:8501>.
The launcher binds to this computer and disables Streamlit usage telemetry.
Download your review before refreshing or closing the tab.
Press **Ctrl+C** in the launch window to stop the server.
See [other launch options and troubleshooting](docs/launcher.md).

## Sample workflow

1. On **Files**, turn on **Try sample files** and choose **Continue to mapping**.
2. Select **Use sample columns**. Check the [three column pairs](docs/reference.md#sample-workflow)
   for supplier, invoice number and amount, then choose **Continue to run**.
3. Keep **Unique records** and zero tolerance. Choose **Run reconciliation**
   and **Inspect exceptions**.

File A totals **2,550** and File B totals **2,305**. Each row below contributes
to the difference in the direction **A minus B**.

| Supplier / invoice | File A | File B | Difference | Finding |
| --- | ---: | ---: | ---: | --- |
| V001 / 1042 | 1,250 | 1,205 | +45 | Amount mismatch |
| V002 / 1043 | 800 | 800 | 0 | Exact match |
| V003 / 1044 | 500 | — | +500 | File A only |
| V004 / 1045 | — | 300 | −300 | File B only |
| **Total** | **2,550** | **2,305** | **+245** | **Three exceptions** |

Select **V001 / 1042** to see both source records. Which amount is correct?
The exports alone cannot tell you. Mark **Needs follow-up** and leave a note
to check the original invoice.

**Save note** keeps the text in this tab. To continue later, choose
**Prepare review downloads**, then **Download review session**. Keep the
JSON and both unchanged inputs. Rerun with the same worksheets, mapping and
settings, then open **Resume a saved review** and apply the JSON.

## When the totals agree

In the [split-payment case study](docs/case-study.md), invoices and receipts
both total **415.50**. Two receipts add up to one invoice. See why the
analyst keeps the item open and what Treasury needs to confirm.
[Try another example](docs/demo.md#1-which-department-should-get-the-charge)
where two systems assign the same charge to different departments.

For your own data, upload two UTF-8 CSVs, two `.xlsx` workbooks or one of
each. Pick one worksheet per workbook. Use **Unique records** to flag
duplicate keys, **Group by matching key** to compare totals per key, or
**Bounded one-to-many** to investigate split payments. You can also compare
fields such as cost center and reuse a saved column mapping.
[How matching works](docs/reconciliation.md) · [Input limits](docs/reference.md#supported-inputs)

## Reports and downloads

| What you want to do | Choose |
| --- | --- |
| Print a summary or read it offline | HTML |
| Trace findings to the original fields | Excel workbook (XLSX) |
| List every item requiring review, even those hidden by filters | Exception CSV |
| Share notes and dispositions on those items | Reviewed exception CSV |
| Resume the same review | Review session JSON |
| Reuse settings on the next pair of exports | Mapping profile JSON |

To include annotations in HTML or Excel, save your note and turn on
**Include saved notes and dispositions** before preparing the report.
Keep downloads private when they contain sensitive records. For
[spreadsheet safety](docs/reference.md#exception-report), import untrusted
CSV data as text with formula evaluation disabled.

## Documentation

- [Column mapping, matching options and review](docs/reference.md) · [Known limitations](docs/reference.md#known-limitations)
- [Saved-file compatibility](docs/compatibility.md) · [Release readiness](docs/v1-readiness.md)
- [Development and testing](docs/development.md) · [Validation and benchmarks](docs/validation.md) · [Python API](docs/python-api.md)

The repository contains synthetic examples. Keep real financial records out
of version control. The repository currently has no software license.
