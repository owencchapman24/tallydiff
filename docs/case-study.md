# Should we close the review of invoice INV-4101?

At month-end, an accounts receivable analyst has two invoices and three
receipts to reconcile. Both files total **415.50**. The net difference is
**0.00**. The analyst keeps the review of **INV-4101** open until Treasury
confirms the customer's payment instructions.

This case uses synthetic records. To reproduce it, [start TallyDiff](launcher.md)
and follow the [split-payment walkthrough](demo.md#2-did-two-receipts-pay-one-invoice).

## Why one invoice needs a closer look

The analyst pairs **Invoice** in [invoices.csv](../sample_data/invoices.csv)
with **Invoice ref** in [payments.csv](../sample_data/payments.csv) and compares
**Amount due** with **Amount paid**. Amount tolerance is **0**, with key
normalization off and no secondary comparisons.

In **Unique records**, receipt PM-72 matches INV-4102 for 90.50. Two receipts
quote INV-4101, so TallyDiff flags it as **Duplicate / ambiguous**. Neither
receipt alone covers the 325.00 due.

## Which receipts explain the balance?

The analyst changes only the mode to **Bounded one-to-many**. TallyDiff
checks each receipt for INV-4101 separately and then the pair together.
Only the pair reaches the invoice amount, giving **Unique exact subset**.

| Source | Record | Reference | Amount |
| --- | ---: | --- | ---: |
| Invoices | 2 | INV-4101 | 325.00 |
| Payments | 2 | PM-71 | 125.00 |
| Payments | 4 | PM-73 | 200.00 |

![TallyDiff shows invoice INV-4101 for 325.00 and the two matching receipts PM-71 for 125.00 and PM-73 for 200.00.](split-payment.png)

Both invoices now show **Exact match**. INV-4101 remains the only exception.
The payment file gives an invoice reference for each receipt. Treasury can
check those references against the customer's remittance advice.

## What the next analyst receives

> Confirm receipts PM-71 and PM-73 with Treasury.

The analyst saves the note against INV-4101 and sets **Needs follow-up**.
The reviewed CSV lists the open item and its note. With **Include saved
notes and dispositions** enabled, the HTML report summarizes the findings
and the Excel workbook includes the original receipt details in **Source
evidence**. The **Analyst review** sheet records the disposition and note.

For the handoff, the analyst keeps both original CSVs and downloads the
review session JSON. In a fresh tab, the next analyst repeats the bounded
run with the same files and settings, then applies the JSON under **Resume
a saved review**. The note and disposition return. The net difference stays
at **0.00**, with one item awaiting Treasury's reply.
