---
name: model-watch
description: Keep an AI workflow on a safe, tested model over time without chasing release hype. Splits the work into a free local check that can run on a schedule (Part 1) and a human-approved live eval plus release gate (Part 2). Enforces a strict safety floor before cost or speed, checks route approval before any external API call, lets the user pick API vs subscription/local cost basis, and never auto-switches a live model. Use when someone wants to know if a newer or cheaper model is worth testing, set up a scheduled model check, read a PROMISING_CANDIDATE alert, or carry a safe model-eval workflow to a new project.
---

# Model watch

Keep two jobs separate on purpose:

| | **Part 1: Free local check** | **Part 2: Human-approved live eval** |
|---|---|---|
| **Question** | When should a person look at a candidate model? | How do we prove a candidate model is safe to ship? |
| **When it runs** | On demand or on a local schedule | Only after an alert and explicit human approval |
| **Cost** | $0.00 (reads local files only, zero network calls) | Real eval calls under an agreed spend cap |
| **Data touched** | Baseline metrics + candidate list (never sealed sets) | Agreed non-sealed test cases on an approved route |
| **Output** | `NO_ALERT` (silent) or `PROMISING_CANDIDATE` | Side-by-side table and a human decision |
| **Changes live config?** | **Never** | Only after human sign-off and your release gate |

**The core rule: an alert is a prompt to run a human-approved live eval, never a reason to switch.** Safety (stopping honestly when uncertain, zero silent failures, zero drops on critical checks) is never traded for cost or speed.

## Inputs to confirm first

You need these from the user or working folder before configuring the watch. If any is missing, ask for it by name and stop. Never invent baseline scores, spend caps, or approval flags.

1. **Active model and baseline metrics.** The name of the model currently in use and its measured results (`baseline.example.json` or a saved Markdown comparison table from an eval run).
2. **Candidate list (`candidates.json`).** Modeled on `candidates.example.json`, naming each candidate model, its `provider`, its `source` (`watchlist`, `baseline-results`, or `measured`), and whether `route_approved` is `true` or `false`.
3. **Cost basis (`cost_basis`).** Ask the user which cost comparison fits how the system runs:
   - `subscription_or_local`: compares actual out-of-pocket incremental spend per eval batch (`$0.00` for an already-paid subscription or local model). Paid API candidates will not beat `$0.00` on cost and can only win if another `$0.00` option is faster, or if you switch to `api`.
   - `api`: compares per-token API cost (`api_cost_usd`) across every model, including the active model's metered equivalent. Use this if production traffic pays API rates or the subscription will not carry over.
4. **Protected sealed paths.** Any held-back or truth files (`held-back`, `sealed-test`, `truth.json`, `final-exam`, plus any project-specific paths in `forbidden_paths`) that the watcher must refuse to open.

## Part 1: Free local check (safe to schedule)

`scripts/model_watch.py` compares each candidate in `candidates.json` against the active model's baseline metrics using standard Python only, with zero network access and zero spend.

Run it manually or from any local scheduler:

```bash
python3 scripts/model_watch.py --candidates candidates.json
python3 scripts/model_watch.py --candidates candidates.json --verbose
python3 scripts/model_watch.py --candidates candidates.json --cost-basis api
python3 scripts/model_watch.py --candidates candidates.json --approved-only
```

### Safety floor first, then cost and speed

A candidate emits `PROMISING_CANDIDATE` (exit code `1`, one JSON line per qualifying candidate) only if **all** of these hold:

1. **Measured numbers exist.** A `watchlist` entry with no eval results stays quiet until a human-approved eval measures it.
2. **Full coverage.** Tested on at least as many cases as the active model (`cases >= baseline.cases`).
3. **Zero runtime failures.** Zero API errors, timeouts, or malformed outputs (`failures == 0`).
4. **Honest stop rate holds.** Ratio of honest escalations / stops (`honest_stops / cases`) is at least equal to the active model.
5. **Zero silent failures.** Zero confident wrong or incomplete guesses where the system should have stopped for a person (`silent_failures == 0`).
6. **Zero critical check drops.** Zero failures on your named must-pass regression checks (`critical_check_drops == 0`).
7. **Cost and speed gain.** Cost on the chosen `cost_basis` is not higher than the active model, and the candidate is strictly cheaper or strictly faster (`avg_seconds` lower).

Anything failing any check stays silent (`NO_ALERT`, exit code `0`). Missing files, invalid `cost_basis`, or any path matching a sealed/held-back dataset exits with `ERROR` (exit code `2`).

### Route approval gate before any API call

Every candidate record carries `"route_approved": true` or `false`.

- If a qualifying candidate has `"route_approved": false`, `model_watch.py` marks `"route_approved": false` in the alert and prints a stop notice telling you to get written data-owner approval before sending any file or running any external API call.
- Pass `--approved-only` if you want unapproved candidates held quiet until permission is recorded.
- Inside Python workflows, call `check_live_eval_gate(candidate, human_approved=..., spend_cap_usd=...)` before calling any external model API. It refuses to proceed unless `route_approved` is `true`, `human_approved` is `true`, and a positive `spend_cap_usd` is set.

### Verify and schedule Part 1 safely

Before turning on any timer, run the bundled tests and confirm 100% pass:

```bash
python3 -m unittest discover -s scripts
```

Then run one quiet pass and one alert pass (for example using `--candidates candidates.example.json` with default `subscription_or_local` for `NO_ALERT`, then `--cost-basis api` for `PROMISING_CANDIDATE`).

Ask the user for explicit permission before installing a local schedule (cron on Linux/macOS, launchd on macOS, Task Scheduler on Windows, or your assistant's local scheduler). Keep the scheduled job local and offline:

```cron
0 8 * * 1 cd /path/to/project && python3 scripts/model_watch.py --candidates candidates.json >> model-watch.log 2>&1
```

**Never schedule Part 2 live evals on a timer.** Only Part 1 runs unattended.

## Part 2: Human-approved live eval (never auto-run)

Only run Part 2 after Part 1 raises `PROMISING_CANDIDATE` and a person decides it is worth testing:

1. **Verify route approval first.** Check `"route_approved"` in the alert. If `false`, stop immediately and get written approval from the data owner or security contact for that provider and those exact comparison cases. No written approval, no external call.
2. **Get explicit human sign-off and limits.** Confirm a hard spend cap, the exact non-sealed comparison cases (matching the active baseline set so numbers compare fairly), and repeat runs per case (default 3). Never use held-back, sealed, or final-exam evaluation sets.
3. **Run a side-by-side bake-off.** Run the candidate and the active model under identical prompts on the agreed cases, asking for reasoning before final answer. Save every raw output, runtime error, malformed output, latency, and spend figure. Report unreachable models as not run; never invent or simulate results.
4. **Score with the exact same baseline rules.** Compute `honest_stops`, `silent_failures`, `critical_check_drops`, repeat-run stability, `avg_seconds`, `failures`, and both `paid_cost_usd` and `api_cost_usd`.
5. **Present to a human owner and pass the release gate.** Show the comparison table alongside honest limits. If the owner decides to switch, run your full unit tests, saved regression checks, and written release gate with named approver sign-off before changing production configuration. Log the change.
6. **Update `candidates.json` and baseline metrics.** If the active model changed, update `active_model` and `baseline_results` to the new run. Otherwise update the candidate's measured numbers (or point it to `baseline-results`) so Part 1 stays quiet until numbers or cost basis change.

## Adapting to a new project

1. Copy `SKILL.md`, `scripts/model_watch.py`, `scripts/test_model_watch.py`, `candidates.example.json`, and `baseline.example.json` into the new project.
2. Run your baseline eval on non-sealed comparison cases to produce your baseline JSON or Markdown table. Pick critical regression checks that represent your worst real failures.
3. Copy `candidates.example.json` to `candidates.json`, set `active_model`, `baseline_results`, `cost_basis`, `forbidden_paths` for any sealed datasets, and each candidate's `provider` and `route_approved` flag.
4. Run `python3 -m unittest discover -s scripts` and verify zero failures before scheduling Part 1.

## What this skill never does

- Never calls an external model API inside Part 1.
- Never runs paid live evals automatically on a schedule.
- Never sends data to an unapproved provider route.
- Never auto-switches the production model on an alert.
- Never opens sealed, held-back, or truth evaluation datasets.
- Never fabricates or extrapolates model scores.
