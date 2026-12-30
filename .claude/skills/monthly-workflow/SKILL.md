---
name: monthly-workflow
description: Couplefins monthly reconciliation workflow and domain concepts. Use when implementing features related to uploads, settlements, reconciliation, shared expenses, or the monthly ritual.
user-invocable: false
---

# Monthly Reconciliation Workflow

## Solo Prep (each person, days before together session)
1. Export Monarch CSV for the month (Settings > Data > Download Transactions)
2. Upload to Couplefins — the preview shows each row as new, changed, unchanged, or removed (a stored row in the file's date window that the file no longer holds) before the upload is confirmed
3. Review shared transactions — fix miscategorized items, correct split percentages, bulk-edit tags
4. Check for unmapped categories → assign to groups in Settings

## Together Session (~15 minutes, side by side)
1. **Dashboard** — see this year's balance and upload readiness
2. **Settle Up** — link each transfer as a settlement and record the months it covers, or waive the year's balance; one catch-up payment can cover several months
3. **Budget** — monthly and YTD views, identify over-budget groups
4. **Finalize** — Lock Month (rejects further uploads and edits for that month)
5. (Optional) Export adjustment CSVs → import into Monarch for accurate personal spending

## Key Domain Concepts
- **`shared` tag**: marks a Monarch transaction as a shared expense
- **`sXX` tag** (e.g., `s70`): payer covers XX% of the expense (default 50/50 if absent)
- **`joint` tag**: a purchase on a personal account that the joint account should pay for. The joint account owes the payer; it never enters settlement (`docs/domain.md`, Advances and repayments)
- **Internal model**: `payer_person_id` + `payer_percentage` (0-100). Other person's share = `100 - payer_percentage`
- **Settlement math**: each split row's shares net into its month's charge; every settlement records (year, month, amount) portions summing to its amount, allocated at record time and never reallocated. A month's balance is its charge less its portions; a year is the sum of its months. A month's status is `settled`, `partially_settled`, or `unpaid` (`src/domain/ledger.py`); details in `docs/domain.md`
- **Amounts**: negative = expense, positive = income/refund (Monarch CSV convention, carried through entire stack)
- **Category groups**: groups roll up Monarch categories (seed: `src/application/use_cases/seed_data/category_groups.json`). Budgets are per group, not per category
- **Finalization**: locks a month's transactions — uploads and edits rejected; settlements covering the month stay possible, and a skipped month can be locked unsettled. Can un-finalize with confirmation
