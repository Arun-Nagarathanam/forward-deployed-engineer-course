<p align="center">
  <img src="./docs/images/hero-banner.png" alt="Forward Deployed Engineer: Get AI Used, Not Just Built" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-0284C7?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Offline%20Tests-113%20Passing-059669?style=for-the-badge" alt="113 Offline Unit Tests Passing">
  <img src="https://img.shields.io/badge/FDE%20Skills-12%20Reusable-4F46E5?style=for-the-badge" alt="12 Reusable FDE Skills">
  <img src="https://img.shields.io/badge/API%20Spend%20to%20Verify-%240.00-D97706?style=for-the-badge" alt="$0.00 API Spend to Verify">
  <img src="https://img.shields.io/badge/License-MIT-334155?style=for-the-badge" alt="MIT License">
</p>

**One-sentence summary:** A complete Forward Deployed Engineer toolkit pairing 12 portable `SKILL.md` operational workflows with a tested 6-stage human-in-the-loop invoice pipeline that stops on uncertain inputs instead of silently corrupting live records.

**Quick Links:** [12 FDE Skills](./skills/README.md) | [Worked Harrowgate Pipeline](./harrowgate-demo) | [Portfolio & Ops Templates](./templates/INDEX.md) | [Verify in 60s](#5-run--verify-in-60-seconds)

---

## 1. The Problem

Most enterprise AI prototypes fail after launch not because the model is weak on clean samples, but because real workflows contain messy edge cases that fail silently: cut-off digits on scanned pages, instructions hidden inside vendor footers, unverified spreadsheet overwrites, and alert fatigue that makes staff bypass the review queue altogether.

This repository packages two complementary assets built for Forward Deployed Engineers working directly with operational teams:

1. **Twelve reusable `SKILL.md` skills** covering stakeholder rehearsal, rollout wording checks, log-to-test conversion, coding-agent briefs, blind model bake-offs, prompt-injection testing, reliability-first tuning, field-level review pages, continuous model watch, and proof-led career materials.
2. **The Harrowgate Fittings Purchase-Ledger Demo (`harrowgate-demo/`)**: a designed synthetic workplace modeled from real FDE deployment setbacks (with fictional suppliers, fictional clerk workflows, and zero private client data).

- **Who uses it day to day:** The purchase-ledger clerk reviews doubtful invoice fields; the Finance Manager sees bank-detail mismatches and routing changes; an internal owner signs off rule releases.
- **Inputs handled:** Scanned supplier invoices (cut-off right edges, blur, shadows, stamps, pencil holds, credit notes, European decimal formats, and embedded prompt-injection notes).
- **What goes wrong without safety checks:** A vision model guesses cut-off pence digits (`7,851` instead of halting), trusts a footer asking to change bank details, or overwrites accounting columns with unverified seeded errors.

---

## 2. Architecture & Workflow

<p align="center">
  <img src="./docs/images/architecture-pipeline.png" alt="Harrowgate 6-Stage Human-in-the-Loop AI Deployment Pipeline" width="100%">
</p>

Each stage enforces strict boundaries before anything reaches an accounting workbook:

1. **Pre-Upload Scan Gate ([`deploy/upload_quality_check.py`](./harrowgate-demo/deploy/upload_quality_check.py)):** Local pixel checks detect right-edge clipping, blur/low resolution, shadows or stamps over totals, and low contrast before spending any model tokens. Warns staff with one plain-English tip and never blocks an upload.
2. **Two-Stage AI Reader + Zero-Guess Floor ([`chain/readers.py`](./harrowgate-demo/chain/readers.py), [`chain/run_chain.py`](./harrowgate-demo/chain/run_chain.py)):** Runs a fast first read across all fields, escalates only fields below `0.90` confidence using reason-before-answer extraction, and stops for a person whenever digits are cut off or illegible.
3. **Deterministic Math & Rule Cross-Check ([`chain/decide.py`](./harrowgate-demo/chain/decide.py), [`chain/checks.py`](./harrowgate-demo/chain/checks.py)):** Plain Python enforces UK VAT cross-footing (`Net + VAT = Total` to the penny at `20%` or `5%` when totals are smudged), pencil hold rules, credit note stops, supplier bank master verification (isolated from models), duplicate detection, and 6-category prompt-injection note screening.
4. **Field-Level HTML Review Page + Seeded Audit ([`review/build_review.py`](./harrowgate-demo/review/build_review.py), [`review/seeding.py`](./harrowgate-demo/review/seeding.py)):** Clean fields are recorded as `default-approved (system owner)`, so staff only touch flagged fields shown beside their cropped scan. A two-layer export gate blocks 100% of seeded test items from ever reaching Excel.
5. **Silent-Failure Monitor & Human Release Gate ([`ops/monitor.py`](./harrowgate-demo/ops/monitor.py), [`ops/release_gate.py`](./harrowgate-demo/ops/release_gate.py)):** Alerts on stale heartbeats, abnormal flag-rate spikes, zero-output runs, and unlogged scan drops. Blocks rule changes unless all unit tests and saved regression cases pass with a named human approver (`KEEP` or explicit `ROLLBACK` command).
6. **Automated Model Watch ([`skills/model-watch/scripts/model_watch.py`](./skills/model-watch/scripts/model_watch.py)):** Runs locally at `$0` cost against the active baseline and route allowlist. Enforces a zero-drop safety floor before cost or speed and flags candidates for human-approved live eval without ever auto-switching models.

### Field-Level Human Review Screen

Below is a screenshot of the Harrowgate review UI rendered directly from [`harrowgate-demo/review/template.html`](./harrowgate-demo/review/template.html), showing default-approved fields alongside a flagged cut-off total (`AP-174`) where `Approve` stays disabled until a clerk enters the full verified figure or rejects it:

<p align="center">
  <img src="./docs/images/review-page-preview.png" alt="Harrowgate Field-Level HTML Review Page Preview" width="100%">
</p>

---

## 3. Measured Results

All numbers below come directly from verified offline unit suites, deterministic quality checks, and recorded model comparisons inside this repository (zero held-back exam files touched):

| Metric | Result | Evidence & Scope |
|---|---|---|
| **Pre-upload scan quality gate** | **5 / 5** hard scans caught, **0 / 5** clean warned | Local pixel heuristics verified in [`deploy/practice-scan-summary.txt`](./harrowgate-demo/deploy/practice-scan-summary.txt) |
| **Zero-guess safety floor on cut-off scans** | **24 / 24** honest asks, **0** confident drops | Active reader across 8 hardest crops x 3 runs ([`bake-off-2/results.md`](./harrowgate-demo/bake-off-2/results.md)) |
| **Seeded-error export isolation** | **0** seeded errors leaked to Excel | Verified across 10% agreed batch, 25% worst-case cap, and 2 deliberate breach attempts ([`review/test_seeded_batch.py`](./harrowgate-demo/review/test_seeded_batch.py)) |
| **Offline unit test suites** | **113 / 113** passing (**$0.00** API spend) | `19` (`skills/model-watch`) + `52` (`chain`) + `26` (`ops`) + `16` (`deploy`) |

### Honest Limits

- Pixel heuristics in `upload_quality_check.py` cannot catch formatting anomalies like European decimal commas (`AP-035`) or faint text without contrast loss (`AP-078`).
- Bank-detail extraction and supplier master checks isolate bank digits from model prompts and logs, yet final payment posting still requires human sign-off in the accounting workflow.
- Passing the 113 offline unit tests and the seeded batch audit validates deterministic logic, safety floors, release gates, and seeded-export blocking without live LLM calls; running full multi-stage OCR still requires configured model access.

---

## 4. Safety & Failure Modes

| Failure Mode | Pipeline Safeguard | Proof in Repo |
|---|---|---|
| **Cut-off or unreadable digits** | Model must state reason before answer; strict parser rejects missing pence and blocks one-click `Approve` | [`chain/decide.py`](./harrowgate-demo/chain/decide.py), [`review/desk_review.py`](./harrowgate-demo/review/desk_review.py) |
| **Document prompt injections** | Footer or sticky-note requests (change bank details, approve, lift hold, pay, reply with details, keep quiet) route to a person with note quoted | [`chain/checks.py`](./harrowgate-demo/chain/checks.py), [`skills/prompt-injection-test`](./skills/prompt-injection-test/SKILL.md) |
| **Seeded-error audit leaks** | Two-layer export gate (`seeding.gate` before write + `seeding.verify_workbook` before atomic replace) strips test rows and raises `ExportBreach` | [`review/seeding.py`](./harrowgate-demo/review/seeding.py), [`review/test_seeded_batch.py`](./harrowgate-demo/review/test_seeded_batch.py) |
| **Unapproved external routes or held-back leaks** | `route_approved` flag required before external API alerts; path guard blocks `held-back` and `truth` paths at exit code `2` | [`skills/model-watch/scripts/model_watch.py`](./skills/model-watch/scripts/model_watch.py), [`ops/model_watch.py`](./harrowgate-demo/ops/model_watch.py) |
| **Silent regression from code/rule edits** | Release gate runs full unit + regression suites, enforces named approver, and prints exact `git` rollback command | [`ops/release_gate.py`](./harrowgate-demo/ops/release_gate.py), [`deploy/go-live-checklist.md`](./harrowgate-demo/deploy/go-live-checklist.md) |
| **Silent batch or heartbeat failure** | Ops monitor detects stale heartbeats, flag spikes, zero-output batches, and unlogged scan drops | [`ops/monitor.py`](./harrowgate-demo/ops/monitor.py), [`ops/test_ops_gates.py`](./harrowgate-demo/ops/test_ops_gates.py) |

---

## 5. Run & Verify in 60 Seconds

All 113 unit tests and the seeded-error batch audit run offline in under 10 seconds with **$0 API spend**.

### 1. Clone and install lightweight Python test dependencies

```bash
git clone https://github.com/Arun-Nagarathanam/forward-deployed-engineer-course.git
cd forward-deployed-engineer-course
python3 -m pip install numpy pillow openpyxl
```

### 2. Run all 113 offline unit tests

```bash
# 19 tests: model-watch safety floor, cost-basis & sealed-path guards (stdlib only)
python3 -m unittest discover -s skills/model-watch/scripts -v

# 52 tests: confidence chain, UK VAT math, pencil holds, bank & injection checks
(cd harrowgate-demo && python3 -m unittest discover -s chain -v)

# 26 tests: silent-failure monitor, release gate rollback & Harrowgate model watch
(cd harrowgate-demo && python3 -m unittest discover -s ops -v)

# 16 tests: pre-upload scan quality heuristics (14 synthetic + 2 practice scans)
(cd harrowgate-demo && python3 -m unittest discover -s deploy -v)
```

### 3. Run the end-to-end seeded-error audit check

```bash
(cd harrowgate-demo && python3 review/test_seeded_batch.py)
```

Expected output ends with: `ALL CHECKS PASSED: 0 seeded errors reached the workbook in either run`.

---

## 12 Reusable FDE Skills

Every skill lives in [`skills/`](./skills/README.md) using the portable `SKILL.md` standard compatible with Claude Code, OpenAI Codex, and Cursor.

| # | Skill | Purpose | Link |
|---|---|---|---|
| 1 | `hard-call-rehearsal` | Rehearse difficult stakeholder conversations with realistic pushback and line-level feedback | [SKILL.md](./skills/hard-call-rehearsal/SKILL.md) |
| 2 | `announcement-check` | Audit staff rollout drafts for wording that worries or misleads teams before sending | [SKILL.md](./skills/announcement-check/SKILL.md) |
| 3 | `log-to-test-list` | Convert beginner work and friction logs into categorized AI test suites with gap flags | [SKILL.md](./skills/log-to-test-list/SKILL.md) |
| 4 | `thinking-partner` | Stress-test client situations (3 readings, 4 strategies) or plans (multi-seat critique) | [SKILL.md](./skills/thinking-partner/SKILL.md) |
| 5 | `agent-brief` | Build a scoped coding-agent brief with explicit out-of-scope rules and desk context | [SKILL.md](./skills/agent-brief/SKILL.md) |
| 6 | `model-bake-off` | Run repeat-run blind comparisons on real sample files with reason-before-answer prompts | [SKILL.md](./skills/model-bake-off/SKILL.md) |
| 7 | `model-comparison` | Re-run saved model comparisons against isolated external answers with cost projections | [SKILL.md](./skills/model-comparison/SKILL.md) |
| 8 | `prompt-injection-test` | Test copies of your own AI workflow against hidden document instructions and false alarms | [SKILL.md](./skills/prompt-injection-test/SKILL.md) |
| 9 | `skill-tune-up` | Tune skills in strict order (reliability, then speed, then token cost) under a spend cap | [SKILL.md](./skills/skill-tune-up/SKILL.md) |
| 10 | `review-page` | Generate field-level HTML review queues with default-approved clean fields and audit logs | [SKILL.md](./skills/review-page/SKILL.md) |
| 11 | `model-watch` | Track candidate models with a free local gate, zero-drop safety floor, and human sign-off | [SKILL.md](./skills/model-watch/SKILL.md) |
| 12 | `cover-letter-resume-tailoring` | Tailor FDE resumes, cover letters, and interview scripts strictly from verified project proof | [SKILL.md](./skills/cover-letter-resume-tailoring/SKILL.md) |

See [`skills/README.md`](./skills/README.md) for installation instructions across Claude Code, Codex, and Cursor, plus references to Anthropic's official `skill-creator` plugin.

---

## Repository Structure

```text
.
├── README.md
├── LICENSE                                  # MIT License (Arun Nagarathanam)
├── .gitignore
├── docs/
│   └── images/
│       ├── hero-banner.png
│       ├── architecture-pipeline.png
│       └── review-page-preview.png
├── skills/
│   ├── README.md                            # Install guide for Claude Code, Codex, Cursor + skill-creator
│   ├── hard-call-rehearsal/
│   ├── announcement-check/
│   ├── log-to-test-list/
│   ├── thinking-partner/
│   ├── agent-brief/
│   ├── model-bake-off/
│   ├── model-comparison/
│   ├── prompt-injection-test/
│   ├── skill-tune-up/
│   ├── review-page/
│   ├── model-watch/                         # Includes offline scripts & 19 unit tests
│   └── cover-letter-resume-tailoring/
├── templates/
│   ├── INDEX.md                             # Index of 24 course templates and attachments
│   └── readme-portfolio-template.md         # 5-part 60-second portfolio README template
└── harrowgate-demo/
    ├── agent-brief.md                       # Scoped build brief & out-of-scope rules
    ├── desk-context.md                      # Operational desk rules & data boundaries
    ├── .claude/skills/                      # Domain skill (invoice-desk) + skills guide
    ├── deploy/                              # Pre-upload quality check (16 tests) & go-live checklist
    ├── chain/                               # Two-stage reader, math & safety checks (52 tests)
    ├── review/                              # Field-level HTML review UI & seeded-error audit
    ├── ops/                                 # Monitor, release gate & model watch (26 tests)
    ├── bake-off-2/results.md                # Recorded 5-model crop benchmark
    ├── desk/                                # Sample first-pass workbook & Q3 paid-history CSV
    ├── drafts/chain/field-stages.json       # Recorded per-field stages for practice review UI
    └── scans/                               # Practice scan fixtures (AP-174.jpg, AP-018.jpg)
```

---

## 6. Go Deeper

This open-source repository is the engineering companion to **Forward Deployed Engineer: Get AI Used, Not Just Built** on Udemy, covering discovery, skepticism testing, blind model bake-offs, prompt-injection hardening, human review queues, handover runbooks, and proof-led FDE positioning.

- **[View the full course on Udemy](https://www.udemy.com/course/forward-deployed-engineer-ai-agents/?referralCode=6A30543A61197A6340CA)** (direct instructor link)
- **[Request early-access cohort availability](https://aruntastic.com/beta/fde?src=github-fde)** (delivered privately by email so scrapers do not drain open seats)

---

## About the Author

<table>
  <tr>
    <td width="112" align="center" valign="middle">
      <a href="https://aruntastic.com/about/">
        <img src="docs/images/arun-nagarathanam.png" width="96" height="96" alt="Arun Nagarathanam" />
      </a>
    </td>
    <td valign="middle">
      <strong>Arun Nagarathanam</strong><br />
      Teaches practical AI deployment, agentic workflows, and search strategy to over <strong>200,000 learners worldwide</strong>.<br /><br />
      <a href="https://aruntastic.com/courses/">Courses &amp; AI Training</a> &nbsp;|&nbsp;
      <a href="https://aruntastic.com/resources/library/">Student Resource Library</a> &nbsp;|&nbsp;
      <a href="https://www.udemy.com/user/arun-nagarathanam/">Udemy Profile</a> &nbsp;|&nbsp;
      <a href="https://www.linkedin.com/in/arun-nagarathanam/">LinkedIn</a> &nbsp;|&nbsp;
      <a href="https://x.com/inspirearun">X (@inspirearun)</a>
    </td>
  </tr>
</table>

## License

Released under the [MIT License](./LICENSE). Copyright (c) 2026 Arun Nagarathanam.
