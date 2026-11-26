# [Project Name: Short Plain Title]

> **Public Repo Safety Check (delete this callout before publishing):** Confirm this repository uses public or synthetic starter data only. Never commit secret keys, API tokens, real employer files, customer emails, or private spreadsheets to a public repository.

One-sentence summary: `[Fill in: What messy input this system handles, who uses the output, and the safety rule it enforces before anything reaches live records.]`

**Quick Links:** [Closing Report](./docs/closing-report.md) | [Pipeline Code](./pipeline) | [Public Starter Data](./starter-data)

---

## 1. Problem

`[Fill in: Two plain sentences naming (1) the messy real-world inputs and manual desk workflow, and (2) the business cost when a mistake slips through silently.]`

- **Who uses this day to day:** `[Fill in: User role, e.g., clinic coordinator / accounts clerk / operations dispatcher]`
- **Inputs handled:** `[Fill in: Format and source of public sample files, e.g., scanned intake forms, support tickets, CSV exports]`
- **What goes wrong without safety checks:** `[Fill in: Concrete silent failure, e.g., guessed totals, dropped line items, misrouted urgent requests]`

---

## 2. Architecture & Workflow

Each step runs in order so uncertain or malformed items stop for a person instead of silently passing downstream:

1. **Input & Upload Check:** `[Fill in: Local validation before any model call, e.g., file size, format, missing fields, duplicate detection]`
2. **Model Step:** `[Fill in: Which step uses an AI model, prompt structure such as reason-before-answer, and approved model/route]`
3. **Fixed Rule-Based Safety Checks:** `[Fill in: Deterministic rules that verify outputs, e.g., cross-foot totals, date bounds, required fields, confidence threshold]`
4. **Human Review Step:** `[Fill in: How flagged items reach the user with source context side by side so staff actually open and verify them]`
5. **Release Gate & Monitoring:** `[Fill in: Unit tests, regression checks, silent-failure alerts, and sign-off before shipping rule or model changes]`

### Human Review View (Zero Private Data)

`[Replace with a clean screenshot showing one flagged field beside its cropped public/synthetic sample input. Confirm zero private names, IDs, or real client data appear anywhere on screen.]`

![Human review screen showing a flagged item beside its sample input](./assets/review-page-screenshot.png)

### Repository Layout

```text
.
├── README.md                         # 60-second executive view (this file)
├── starter-data/                     # Public or synthetic sample inputs only (zero private data)
├── pipeline/                         # Input checks, model step, deterministic rules, review view, release gate
├── docs/
│   └── closing-report.md             # Laid-out closing report with measured results and failures left in
└── assets/
    └── review-page-screenshot.png    # Clean screenshot of the human review step
```

---

## 3. Measured Result

All metrics below come from `[Fill in: sample size and date, e.g., 24 public sample items run across 3 repeats on YYYY-MM-DD]`. Read the full laid-out report with failures left in at [docs/closing-report.md](./docs/closing-report.md).

| Metric | Baseline (Manual / Prior Rule) | Current Pipeline | Notes & Scope |
|---|---|---|---|
| **Honest stops for human review** | `[e.g., manual only]` | `[e.g., 20 / 20 uncertain cases]` | `[Cases where missing or unclear inputs stopped cleanly]` |
| **Silent failures (confident wrong answers)** | `[e.g., baseline count]` | `[e.g., 0 / 20]` | `[Measured on non-sealed sample set]` |
| **Critical check drops** | `[e.g., baseline count]` | `[e.g., 0 / 3]` | `[Hardest edge cases from real work]` |
| **Average latency per item** | `[e.g., 90s manual]` | `[e.g., 12s + human check]` | `[Includes review step for flagged items]` |
| **Run cost** | `[e.g., $0.00 / manual hours]` | `[e.g., $0.08 per 20-item batch]` | `[State subscription vs metered API basis]` |

### Honest Limits (What This System Does Not Claim)

- `[Fill in: What still requires a person every time, e.g., illegible scans, policy exceptions, final approval]`
- `[Fill in: What your tests prove vs what they do not prove, e.g., tested on 20 synthetic cases, not unannounced layout changes]`
- `[Fill in: Any known remaining failure or open work item from the closing report]`

---

## 4. Safety & Failure Modes

| Failure mode caught | How the pipeline prevents silent damage | Test or check proving it |
|---|---|---|
| `[e.g., Cut-off digits or missing field]` | `[e.g., Model forced to state reason first and flag incomplete fields; rule check rejects missing values]` | `[e.g., test_cutoff_input_escalates]` |
| `[e.g., Planted error or bad write]` | `[e.g., Multi-layer write gate blocks invalid rows from reaching export]` | `[e.g., test_write_gate_blocks_seeded_error]` |
| `[e.g., Bad rule or model change]` | `[e.g., Release gate blocks deploy and prints rollback command]` | `[e.g., release_gate.py --check]` |

- **Human override & off switch:** `[Fill in: How the owner pauses automation or reverts to the previous manual path in one step.]`
- **Data boundary:** `[Fill in: Which files or providers are allowed, and confirmation that sealed evaluation sets are never touched during tuning.]`

---

## 5. How to Run / Verify

Keep credentials in local environment variables or a secret manager. Never hardcode keys in config or scripts.

### 1. Setup

```bash
# Clone the repo and install dependencies
git clone <your-public-repo-url>
cd <repo-folder>
[Fill in: e.g., python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt]
```

### 2. Run the Offline Tests First (Zero API Cost)

```bash
[Fill in: e.g., python3 -m unittest discover -s pipeline/tests -v]
```

Expected output: `[Fill in: e.g., All unit and gate tests pass with 0 failures at $0.00 spend.]`

### 3. Run Against Public Starter Data

```bash
[Fill in: e.g., python3 pipeline/run.py --input starter-data/sample_batch.json]
```

Expected output: `[Fill in: e.g., Generates review output and summary report; flags uncertain cases without writing unverified rows.]`
