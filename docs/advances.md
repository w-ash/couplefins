# Advances and repayments

What happens when a person pays for something the joint account should pay for, and the joint account pays them back. This is the one definition; other docs link here.

**Status: live since v1.21.0 (2026-12-29).** Before it, the app read neither the `joint` tag nor the `repays:` label.

## Terms

- **Monarch**: the money app each person exports their transactions from. couplefins imports those exports.
- **Tag and label**: both are Monarch tags on a row. A label has a colon, such as `share:repair` or `repays:alice`.
- **`share:<kind>`**: marks a row as a contribution to the home. It gives ownership credit only when the home's settings count that kind, and a repair counts only from the repair threshold up.
- **Owner shares**: how a joint account's row splits between the two owners. 50/50 unless someone sets another split on that row.
- **Unspent deposits**: what is left of the money each owner put into the joint account: their deposits, less their owner share of what the account paid for. A deposit counts for an owner only when the row names them as its depositor.

## The three kinds of row

| Row | How it is marked | Spending | Who owes whom (Settle Up) | The joint account owes the person | Ownership credit |
|---|---|---|---|---|---|
| Joint purchase | A joint account's row | Once, by owner shares | No change | No change | By owner shares, if it has a `share:` label |
| **Advance** | A personal row tagged `joint` | Once, on its own date, half each | No change | Up | Half each, if it has a `share:` label |
| **Repayment** | A joint row labelled `repays:<name>` | Never, whatever its category | No change | Down | Never |

An advance is always half each: it has a payer, so it has no owner shares to set.

**Undecided:** half each for ownership credit is an assumption, even when the person is never repaid. The owners have not decided how that money counts.

So the purchase is the spending, and the repayment is money moving. The debt runs between the joint account and the person, never between the partners. A `loan:` label works like `share:`: it counts on the advance, never on the repayment. A repayment also uses up joint money, so it lowers both owners' unspent deposits by owner shares.

## How a repayment is linked

**By person, not by purchase.** For each person, the joint account owes their advances, less refunds, less their repayments. It is computed on each read (`owner_advances` in `src/domain/advances.py`) and never stored. No foreign key, match table, or settlement ties a repayment to the purchases it covers, so one repayment can cover many purchases or part of one. To say what a repayment was for, write it in the row's notes.

Ownership shows Paid, Paid back, and Still owed for each person under "The joint account owes", with the rows behind each figure and their notes. Above zero, the person is still owed. Below zero, the joint account paid back more than the purchases loaded, or a purchase is missing or not tagged.

It also flags joint payments that may repay someone but don't say whom: a transfer out with no label of any kind, unless the same amount lands in another joint account within three days, and a `repays:` label that names nobody or both people. A transfer with another label, such as `pot:bills`, is not flagged, even when it repays someone. To clear the flag on a transfer that repays no one, give it a label that says what it is for.

## Example

Each home purchase here also has a `share:` label for a kind the home counts.

| Step | Household spending | Settle Up | Owes Alice | Owes Bob | Credit, Alice / Bob |
|---|---|---|---|---|---|
| Alice buys a fridge on her card, 900, tagged `joint` | 900 | 0 | 900 | 0 | 450 / 450 |
| The joint account pays her card 900, labelled `repays:alice` | 900 | 0 | 0 | 0 | 450 / 450 |
| Bob pays a contractor 1,500, tagged `joint` | 2,400 | 0 | 0 | 1,500 | 1,200 / 1,200 |
| The joint account sends Bob 1,550, labelled `repays:bob` | 2,400 | 0 | 0 | -50 | 1,200 / 1,200 |
| The shop refunds Alice 100, tagged `joint` with the same `share:` label | 2,300 | 0 | -100 | -50 | 1,150 / 1,150 |

## Record a new one

1. **The purchase.** In Monarch, tag it `joint` and give it a spending category. `joint` wins over `shared`, `household`, `sXX`, and names; only `settlement` wins over it. Tag it whether or not it has been paid back.
2. **The repayment.** On the joint account's row, add `repays:<name>` and say in the notes what it was for. The name is the person's name in the app, in lowercase, without accents and with a hyphen for each space (`repays:alice`). One row repays one person.
3. **A refund.** Tag it like its purchase, with the same `share:` label.
4. **Cash, or any purchase with no bank row.** Add a manual transaction in the person's Monarch, tagged `joint`. Don't use the app's hand entry for this: it records a contribution to the home, with no spending and nothing owed.
5. **Money that is one owner's own contribution** and should not be paid back: tag it `household` with its `share:` label, not `joint`. That credits the payer in full.

Money sent back to the joint account after an overpayment takes the same `repays:` label.

## House cost lines

Cost lines come from the house plan, pushed by a separate system, with their own `paid` figures. They have no link to transactions, and the app never adds the two together, so a purchase that has both is not counted twice. Nothing checks that they agree.

## Known gaps

| Gap | What you see | What to do |
|---|---|---|
| A repayment has no `repays:` label | The person still looks owed; Ownership flags the transfer, unless it is in a spending category or has another label | Label it |
| One figure can hide two errors, such as an overpayment and a missing purchase | The total alone looks plausible | Read the rows behind it on Ownership |
| A purchase is filed as a transfer or card payment | Not counted, not owed; the upload preview warns | Give it a spending category |
| A purchase is missing, or dated before the export starts | The figure is below zero | Load or tag the purchase |
| A purchase is loaded twice in a way the app can't match (see "Double imports") | It counts and is owed twice, with no warning | Fix the duplicate account in Monarch before exporting |
| The tag is added in the app, not in Monarch | The next import offers to remove it, already ticked | Tag it in Monarch too, or untick that change |
| One repayment covers both people | Only one can be named | Split the payment at the bank, or accept that both figures are off |
| An imported `repays:` label names nobody, or both people | It counts for nobody, and Ownership flags it; an edit in the app is refused | Correct the label |
| The `joint` tag is removed in the app | The split from before the tag is not restored | Set the split again |
| An advance is excluded | It leaves spending and what is owed, but a `share:` label still gives credit | Remove the label too |

## Double imports

An import matches rows on date, amount, account, original bank statement text, and position among identical rows (`natural_key` in `src/domain/dedup.py`). A personal account's identity includes its owner; a joint account's does not.

| Double import | Caught? |
|---|---|
| The same file again, or an overlapping export of the same account | Yes: the row is unchanged |
| The merchant name, category, notes, or tags changed | Yes: offered as a change to the same row |
| The amount, date, or statement text changed, or the account was renamed | Yes, when the new file covers the old date: the old row is removed and the new one added. Edits made in the app are lost |
| A joint account's row in both partners' exports | Yes: stored once |
| Two copies of one card, under two account names | **No** |
| The same purchase in both partners' exports, from accounts that aren't joint | **No** |
| A cash purchase added by hand in Monarch that also came in from a bank account | **No** |

Identical charges on the same day in one account are kept as separate purchases, not treated as copies.

## For developers

- `with_advance_split` stores `household=true` and `payer_percentage=100` wherever a row can become an advance: an import, an edit, an unmarked account, and an unlinked settlement. A payer split on an advance is refused.
- `is_advance_row` and `is_repayment_row` in `src/domain/filters.py` are the only places that classify these rows.
- An advance in a transfer or income category is neither spending nor owed, but a `share:` or `loan:` label on it still applies, as those ignore the category.
- The agent tool `explain_joint_paybacks` answers with this file, which ships in the image, so keep it free of anyone's real amounts or names.
- Story: US-HOUSE-14 in [user-flows.md](user-flows.md).
