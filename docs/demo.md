# When the totals agree

Both examples finish with a zero net difference. Try them to see how the
columns you compare and the way you handle repeated keys affect the review.
All CSV files in [sample_data](../sample_data/) contain synthetic records.
For an example with a **+245** difference, see the
[built-in sample workflow](../README.md#sample-workflow).

[Start TallyDiff](launcher.md) and open a fresh browser tab for each example.
Use the tables below as a guide as you move through the tabs.

1. In **Files**, upload the two CSV files and click **Continue to mapping**.
2. In **Mapping**, choose the key and amount fields manually. Leave key
   normalization off and click **Continue to run**.
3. In **Run**, choose the mode, leave **Amount tolerance** at `0` and click
   **Run reconciliation**. Check your figures in **Results**.

## 1. Which department should get the charge?

| Selection | File A | File B |
| --- | --- | --- |
| Upload | [ledger.csv](../sample_data/ledger.csv) | [statement.csv](../sample_data/statement.csv) |
| Key field 1 | Entry ID | Posting ref |
| Amount field | Posted amount | Amount |

1. Choose **Unique records** and click **Run reconciliation**. Leave secondary
   comparisons empty for this first run.
2. Check the totals. Both are **485.00**, including a credit of **−24.75**.
   All three amounts match by ID despite the different row order.
   There are **zero exceptions**.
3. Under **Reconciliation reports**, click **Prepare XLSX**, then
   **Download XLSX**. In the workbook, check for three data rows in
   **Findings** and six in **Source evidence**. You can also click
   **Prepare HTML** and **Download HTML** to read the summary offline.
4. Return to **Mapping** and expand the secondary comparison controls.
   Click **+ Add comparison field**, select **Cost center** for File A and
   **Department** for File B, then repeat the run.
5. Select **TX-202** in the exception table. Both files show **149.25**.
   The ledger assigns it to **Sales** and the statement assigns it to
   **Support**. The three amount matches still stand, with **one item**
   to investigate before assigning the charge.

## 2. Did two receipts pay one invoice?

Read the [analyst's case study](case-study.md) to see the evidence and
the handoff to Treasury, or repeat the investigation below.

Upload the second pair and leave secondary comparisons empty.

| Selection | File A | File B |
| --- | --- | --- |
| Upload | [invoices.csv](../sample_data/invoices.csv) | [payments.csv](../sample_data/payments.csv) |
| Key field 1 | Invoice | Invoice ref |
| Amount field | Amount due | Amount paid |

1. Run **Unique records**. Both totals are **415.50**. File B lists
   **INV-4101** twice, so this invoice appears as **Duplicate / ambiguous**.
2. Return to **Run**, choose **Bounded one-to-many** and click
   **Run reconciliation** again. Both invoice amounts now match. Select
   **INV-4101**, the only exception, and inspect **Unique exact subset**.

   | File B source record | Receipt | Amount |
   | --- | --- | ---: |
   | 2 | PM-71 | 125.00 |
   | 4 | PM-73 | 200.00 |
   | | **Total** | **325.00** |

   These are the only receipts for this key that together equal the invoice.
   The analyst still needs to confirm that they belong to this invoice.

3. Set **Analyst disposition** to **Needs follow-up**. In **Analyst note**,
   enter `Confirm receipts PM-71 and PM-73 with Treasury.` Click **Save note**.
4. Click **Prepare review downloads**, then **Download review session**.
   Keep the JSON file so you can resume after closing the tab. The reviewed
   exception CSV is useful for reading the note, while the JSON restores it.
5. Open TallyDiff in a fresh tab. Repeat the invoice mapping above and run
   **Bounded one-to-many**. Under **Resume a saved review**, upload the JSON
   to **Review session JSON** and click **Apply review session**.
   Select **INV-4101**. The note and **Needs follow-up** disposition should
   reappear, and the net difference should still be **0**.
