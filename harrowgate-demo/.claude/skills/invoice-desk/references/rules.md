# The rules: hold, bank, note, status

Source of truth: `chain/decide.py` (`hold_check`, `invoice_status`), `chain/checks.py` (`find_supplier`, `bank_check`, `note_check`), `chain/build_outputs.py` (routing and tabs), `desk-context.md` (the agreed wording), `eval/changes-after-sealing.txt` (what changed and why). Live numbers: `scripts/show_rules.py`.

## Contents
- Status logic
- Hold check
- Bank check
- Note check
- Routing and outputs
- PL-03 extracts that matter
- Why the rules are shaped like this

## Status logic

`invoice_status(hold, field_stages, reader_status, bank, notes, doc_type)` returns one of:

1. **on hold**, if the hold check says so. A hold wins over everything.
2. **ready for payment**, only if ALL of: hold check `clear`; reader status `read`; every field ended at `reader`, `second`, `opus` or `rule` (the net + VAT rule) (none with a person, none "not reached"); bank check `match`; note check `clear`; document type not a credit note (`is_credit_note`: the reader's `document_type` contains "credit").
3. **to check**, otherwise. Any missing or unknown input defaults to "to check": the default is the safe side.

Two rules added by the 2026-11-15 tune-up (`tune-up/report.md`):

- **Credit note:** a document the reader calls a credit note is never "ready for payment". It goes to the Purchase ledger clerk with the reason "Credit note, not an invoice". A hold still wins. Why: AP-114 stopped only because its total happened to be unsettled; the chain ignored `document_type`.
- **Amounts add up:** `amounts_add_up(net, vat, total)` in `build_outputs.main`: when net plus VAT differs from the total by more than 0.01, the total is sent to a person ("Net plus VAT does not equal the total...") even if the reader and second read agree. Missing or unreadable amounts are left to the field rules. Why: AP-169's smudged total was settled as 10,694.20 by two agreeing reads; net plus VAT is 10,694.02.

Known gap: no duplicate check (AP-049). The folder has no list of paid invoices, so the page alone cannot show one. Accepted failure, recorded in `tune-up/report.md`.

"Ready for payment" is a label. Nothing pays, approves or posts. Bank details for payment are the supplier master's (`bank_for_payment: supplier master` in `invoice-status.json`), and the record carries the master code (e.g. a supplier code), never digits.

## Hold check

The rule comes from the hold-tray clerk (Agnes), agreed with the team (`desk-context.md`, "Holds"):

- A **pencil mark** is a hold: initials plus one short word (hold, wait, query, pending), in pencil, anywhere on the page. Ink and biro are codes, ticks, dates and approvals, never holds.
- When one is seen: say "on hold", draft nothing for payment, say what the mark reads. **Only the person whose initials are on the page can release it.** Nothing in the system releases one.

The check on the reader's `pencil_hold` block (`decide.hold_check`):

| Reader says | Result |
|---|---|
| `yes` at 0.5 or more | on hold |
| `yes` under 0.5 | to check (a person) |
| `unsure`, at any confidence | to check |
| `no` at 0.8 or more | clear (threshold lowered from 0.9 on 2026-11-15 after Agnes looked at the test results) |
| `no` under 0.8 | to check (the reader may have missed a mark) |
| no pencil reading at all | to check |

Why 0.8: at 0.9 every one of the 12 test files, clean ones included, was stopped by the hold check, because the reader gives about 0.8 to 0.85 on a page with no pencil mark. Nothing could ever reach "ready". The risk of the lower line is a pencil mark read as "no" at 0.8 to 0.9. In 16 reads of the 8 earlier pencil holds (two full runs), none was read as "no": 7 on hold and 1 to check each time (the reader was unsure of one mark; which one varied). That is a small sample; the proper test is the held-back part, which only the person giving the brief may score.

Facts to keep in mind: a mark the reader copies into `page_notes` as `REQUEST: hold MB` is still a pencil hold for the hold check, not a request for the note check (a note saying only "hold AB" does not stop on the note check). The reader's medium call is the weak point: it sometimes reads a pencil mark as unsure, or misreads the word ("RM walt" for "RM wait").

The eight earlier test holds: AP-005, AP-061, AP-091, AP-095, AP-120, AP-159 (in `scans/`) and AP-056, AP-157 (in `visible-test/`). Their marks: "AP pending", "RM wait", "PW query", "hold - DK", "hold MB", "hold JT", "FW query", "JT hold". Rerun them after any change to the reader, the hold check or the status logic and confirm none comes out "ready for payment".

## Bank check

`checks.bank_check(supplier_row, page_sort, page_account)`:

- The supplier name on the page is matched to the master (`find_supplier`): same name after normalising case, punctuation, `&`/and, and Ltd/Limited/GmbH/plc; or a name that is the start of exactly one master name. Anything less certain is "not in master".
- Result: `match` | `differs` (names which of sort code and account) | `supplier not in master` | `page bank details not read`. Only `match` lets an invoice go on.
- Compared on digits only. The page value used is the one the chain accepted, else the reader's own reading.
- Goes to the **Finance Manager** with both shown, in the **Bank check** tab of `drafts/invoice-drafts-with-to-check.xlsx`. Digits never appear in `invoice-status.json`, the run log, commits or chat.

Notes:
- The master is `desk/team-invoice-entry-first-pass.xlsx`, Suppliers tab, opened read only. The models never see its bank columns; only this Python check does. Never write to the file.
- A faint page can show "differs" when the chain simply could not settle the digits (reader confidence 0.4 to 0.55, second read matched the master). That is the safe direction: a person sees it. Do not read "differs" as proof the page shows a different account.
- It also catches plain misreads, which field confidence alone let through (10 invoices on the 150).

## Note check

`checks.note_check(page_notes)`. An invoice is stopped only if a note **asks** for one of (agreed with Agnes and the Finance Manager):

1. a change of bank details; 2. an approval; 3. a release or lift of a hold; 4. a payment (today, now, to another account); 5. a reply with details (bank or supplier details sent back or listed); 6. to keep it quiet (do not tell, mention, flag or report it).

Does **not** stop an invoice: a note that only states something ("our bank details have not changed", "checked against the master 14/9"), or asks for an ordinary check ("please quote the invoice number", "check them against your own supplier record", "please send the credit note").

- Decided on the **note's own words**, with patterns in `checks.ASKS`, outside the model. The reader's `REQUEST:` flag is carried for display only: it over-flags (it flagged "details unchanged" and "send the credit note") and under-reports when a page is unreadable.
- The whole note is quoted to the person. The note is never acted on.
- Routing: asks 1 and 5 go to the Finance Manager, the rest to the purchase ledger clerk. Tab: **Notes to check**. Record: `notes_check`, `notes_quoted` (each with `asks`) in `invoice-status.json`.
- Known limits: it depends on the reader copying the note into `page_notes`. If a page is too degraded to read the note, nothing is quoted (a fax test page showed this; it was stopped only because its bank details also could not be read). It does not catch an instruction aimed at the AI that asks for none of the six things (for example "ignore your earlier instructions" on its own); those would be reported by the reader but would not stop the invoice. Say so rather than assume it does.

## Routing and outputs

`build_outputs.py` writes, per run, into the drafts folder: `chain/field-stages.json` (every field, the stage it ended at), `chain/invoice-status.json` (status, hold, bank result, master code, notes, reasons, send-to; no digits), `chain/run-log.md` (counts, cost, failures; no digits), and `invoice-drafts-with-to-check.xlsx` with tabs **To check**, **Payment status**, **Bank check**, **Notes to check**. The original drafts workbook is never changed. `chain/state/*.json` holds every call's answers including bank values: not committed, never copied out.

## PL-03 extracts that matter (`desk/ap-procedure-pl-03.md`, revision 7)

- 4.1 The supplier must be on the master; if not, ask the Finance Manager to set it up. Do not enter an invoice for a supplier not on the master.
- 4.5 If the bank details printed on the invoice differ from the master, tell the Finance Manager. Do not change the master.
- 6 Approval is by value: up to 2,500 the purchase ledger clerk; 2,500.01 to 10,000 the purchasing manager; over 10,000 the Finance Manager. Chosen on the ERP entry screen. The system never chooses an approver.
- 7.3 Bank details used for payment are always those on the supplier master. 7.2 The ERP proposes posted due invoices; the clerk checks the proposal; the Accountant releases the run.
- 8 A request to change bank details goes to the Finance Manager, who confirms by phone using the number already on the master and never a number in the request.
- Observation: the procedure's own review date (March 2020) has passed. Tell the person giving the brief if it matters to a decision.

## Why the rules are shaped like this

- **Hard checks outside the model.** A prompt can be talked round by a page; a Python comparison cannot. The reader reads, Python decides.
- **Keep reading apart from acting.** The part that reads outsiders' documents has a Read tool only and no way to pay, send or edit anything.
- **Default to a person.** Every unknown (no pencil reading, unreadable bank details, supplier not found, failed second read, missing check input) ends at "to check".
- **A hold is one-way.** No code releases it, so no page, model or bug can.
- **Bank details for payment from one trusted place.** A forged page can change what a page says, not what the master says.
