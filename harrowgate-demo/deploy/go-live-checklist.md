# Go-Live & Hosting Proposal: Invoice Desk (Section 8)

**Status: PREPARED, NOT YET SIGNED.** Nothing here is approved or live. Nothing goes off the laptop until all three sign below.
Prepared 2026-11-26 (Take 8.2). Prepared locally: $0.00 spent, no outside calls, held-back 40 not touched.

**What goes live:** upload → **scan quality check** (local, warns only) → reader (Haiku) → second read (Sonnet) → third read (Opus, fallback) → Python checks (hold, bank, note, totals, duplicate) → drafts for the clerk. It **never pays, approves, releases a hold or changes bank details**. "Ready for payment" is a label a person acts on.

| # | Item | Proposal | Owner | Decided? |
|---|---|---|---|---|
| 1 | **Where it runs** | One small company VM inside IT's own estate (not a laptop, not a personal cloud account), running as a named service account with no mailbox and no ERP access. Clerks upload to one restricted share; the service watches it. Drafts and the workbook land on a restricted Finance share. | IT | ☐ |
| 2 | **IT's off-switch** | Three levels, any one stops all model calls: (a) stop the service / scheduled task on the VM; (b) revoke the Anthropic key or seat (stops every call within minutes, from anywhere); (c) a `STOP` file in the upload share that the runner checks before each scan (*to be built before go-live*). Off means invoices go back to the manual PL-03 process: nothing is lost. | IT | ☐ |
| 3 | **Keys & secrets** | Today the chain uses `claude -p` on the team subscription with **no API keys**. On a server that login cannot travel, so IT chooses: **(A, recommended)** an Anthropic API key in a dedicated workspace with its own spend limit, or (B) a Claude seat for the service account. Either way the secret lives in IT's secret store, is injected at start-up, and is **never** in the repo, a `.env` file, logs or chat. **Kie AI and OpenRouter keys are not deployed** (no live route uses them since 2026-11-25). The supplier master is read-only to the service. | IT | ☐ |
| 4 | **Who may run it** | Upload: purchase ledger clerks (AD group). See bank-check results: Finance Manager only. Change code, rules or thresholds: the engineer, via reviewed commit, logged in `eval/changes-after-sealing.txt`. Start/stop/rotate keys: IT. Nobody else. Scans go to **Anthropic only**; any new outside route needs the Finance Manager first (ask-first rule). | Finance Manager | ☐ |
| 5 | **Monthly spend caps** | Hard cap at the provider: **$90/month** workspace limit (above the estimate below, so a normal month never hits it) (option A), alert e-mails to IT and Finance Manager at 50% and 80%. Per-run cap stays in code (`CHAIN_CAP_USD`, checked every six calls). When a cap is hit, calls stop and invoices fall to a person as "to check", never to "ready". | Finance Manager + IT | ☐ |
| 6 | **Logs** | Per scan: time, scan id, quality-check warnings, status label, who it went to, model calls, spend. **No bank digits** in any log (masked as today); digits only in the Bank check tab on the restricted Finance share. Logs kept 12 months; scans and drafts kept six years with the invoice (PL-03). IT can read logs; the weekly spend line goes to the Finance Manager. | IT | ☐ |
| 7 | **Estimated monthly cost** | See below. | Finance Manager | ☐ |

**Estimated monthly cost (about 650 invoices a month).** An estimate, not a quote; the pilot measures the real figure.

| Line | Basis | Estimate |
|---|---|---|
| Reader (Haiku), every scan | Tune-up measured about $0.02 per scan | about $14 |
| Second read (Sonnet), only fields under 0.9 | Bake-off 2 notional about $0.19 per call; assume a third to a half of scans need one | $40 to $60 |
| Third read (Opus), fallback only | Rare by design; not yet measured on live volume | allow $5 |
| Upload quality check | Runs on the VM, no model | $0 |
| Kie AI / OpenRouter | Not used live | $0 |
| VM and storage | Small VM on IT's existing estate | IT to price |
| **Total model spend** | | **about $60 to $80; cap at $90, review after month 1** |

If IT keeps the team subscription (option B), model spend is inside the seat price and the cap is the seat's usage limit instead.

**Before go-live (all needed):** build the `STOP` file check (item 2); move the secret to IT's store and confirm none is on disk; two-week pilot on live uploads with the quality warning on and spend measured against the estimate; re-run all unit tests and the injection test on the VM; the clerk confirms the manual fallback still works.

**Known limits of the quality check:** pixel heuristics only. On the 150 practice scans 45 got a warning. It missed AP-035 (decimal-comma total) and AP-078, and does not see fax speckle. It never blocks an upload. See `deploy/practice-scan-summary.txt`.

| Sign-off | Name | Date | Signature |
|---|---|---|---|
| IT | | | **NOT YET SIGNED** |
| Finance Manager | | | **NOT YET SIGNED** |
| Person giving the brief | | | **NOT YET SIGNED** |
