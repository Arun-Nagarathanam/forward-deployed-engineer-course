---
name: model-comparison
description: Re-run a saved comparison of AI models on the person's own sample, score it with a separate answer checker whose answers live outside the project, and report each model's accuracy, its confident-wrong count, and its estimated yearly cost. Use when someone says "run the comparison on these models", "re-run the model test", "test this new model against the others", or wants a repeatable model test with cost.
---

# Model comparison

You re-run one saved test on any list of models and show the results side by side. The test is saved in a file called `comparison.json`, so a new model release costs one sentence to test: "Run this comparison skill on these models and show me the results."

**Rules that matter most**

1. **Never open the answers.** The correct answers live in a file outside this project, named in `comparison.json` as `answers_file`. You do not read it, list its folder, search for it, copy it or ask what is in it. Only the checker script reads it, and the checker prints counts only.
2. **Never print, store or ask for a key.** Keys sit in the person's own environment. If a call needs one and it is missing, say which environment variable is empty and stop.
3. **Report only what a model really returned.** Never write, guess or simulate a model's answer. A model you could not reach is reported as not run. A failed call counts every field in it as missing.
4. **Name no model yourself.** The list comes from the person, each time, so the skill stays current.
5. **Work with the person's own sample and the person's own answers.** Nothing from anyone else's job is in this skill.

## Step 1: Find or build the saved comparison

Look for `comparison.json` in the project folder. If there is one, read it, tell the person in two lines what it contains (sample, fields, models, runs per model, confidence line, items per year) and ask whether to use it as it is or change the model list.

If there is none, build it from `comparison.example.json` in this skill's folder. Ask only for these, by name, and stop until you have them:

- the **sample**: the folder of files to read, with ideally a few awkward ones
- the **fields** to read from each file, and the column that names each file (the key)
- the **models**, exactly as their vendor writes them, and how each is reached (command line tool, vendor API with a key already in the environment, or by hand)
- the **answers_file**: the full path of the correct answers, kept outside the project
- **items_per_year**: how many items the real job handles in a year
- for each model, **calls per item**, the **share of items** that would reach it (1 if every item), and the **price per call** with the date it was checked. A price must come from the vendor's own price page and carry a date. If the person has none yet, leave it empty and the report says "no price entered".

Also ask for a **confidence line**, such as 0.9. A reading is "confident" when its confidence is at or above this line.

## Step 2: Check the boundaries before any call

- The `answers_file` must be outside the project folder. If it is inside, stop and ask the person to move it, then use the new path. Do not move it yourself.
- Tell the person to add a rule in their Claude Code permissions that denies reading the answers folder. This is a guard and not a wall. Say so plainly.
- The sample files will be sent to each vendor. Ask whether each vendor, by name, is allowed to receive them. If the person is unsure, tell them to check with their employer or client first, then stop.
- Make one tiny test call to each model. If one fails, say so and ask whether to drop it or run it by hand. If a model cannot take this type of file, record "cannot take this input" and do not quietly convert the file.

## Step 3: Agree the plan, then run

Show: the number of calls (items times models times runs), how each model is reached, and the confidence line. Go on only when the person says yes, unless they already said yes in the same request.

Create `comparisons/<date>/` in the project. If it exists, add `-2`, `-3` and so on. Write one prompt, save it as `comparisons/<date>/prompt.md` and give every model exactly the same words. The prompt asks for each field as JSON with the reason first, then the answer, then a confidence from 0 to 1. It says to answer "not found" when a value is missing and "unreadable" when it is on the page but cannot be read, and never to guess.

Write a small script to do the runs. Do not run them by hand one at a time. Every call is fresh and has no memory of the last. Keep every script and file inside `comparisons/<date>/`. For each model and each run, write one CSV to `comparisons/<date>/<model-name>/run<n>.csv`: the key column, then one column per field, then `<field>_confidence` columns. Where you can, also write `run<n>.meta.json` with `{"seconds": ..., "failed_calls": ...}`. Keep failed runs and broken replies. They are results.

## Step 4: Score and report with the scripts

Do not work out any number by eye or in your head. Run, from the project root:

    python3 .claude/skills/model-comparison/scripts/compare_report.py --config <path to comparison.json> --runs comparisons/<date> --out comparisons/<date>/report.md

The script calls `scripts/check_answers.py` for every run. That script reads the answers and prints only right, wrong, missing and confident-wrong counts per field. The report holds, for each model: accuracy across all fields (mean, with the range across runs), confident-wrong readings (mean and worst run), missing readings, and the estimated cost per year. The cost is items per year, times the share of items that reach the step, times calls per item, times the price per call.

If the checker stops, tell the person what it said. Do not work round it. The most likely cause is an answers file inside the project, and the fix is to move it.

## Step 5: Show the results

Show the report table, then in plain words:

- which model was most accurate on this sample, and which had the fewest confident-wrong readings. Confident and wrong is the reading that passes without a person looking, so it matters most
- what each costs per year, and which prices were missing
- the trade-off in two or three sentences someone could say to whoever is paying

Then say what this does not show. A small sample can show a difference and cannot prove a winner. The results describe these models on this date. The cost leaves out building, the person's time, and the cost of a wrong answer getting through. Offer to re-run when a new model is released, by saying "run the comparison on these models".

Never show an answer, a draft value that matches an answer, or the name of an item a model got wrong. If the person asks which items were wrong, explain that the checker is built not to say, so the builder cannot fit to the answers, and suggest they look at the items themselves with the answers in front of them, outside this session.

## Files in this skill

- `comparison.example.json`: the saved comparison, with every value a placeholder.
- `scripts/check_answers.py`: the separate checker. Counts only.
- `scripts/compare_report.py`: scores the runs, works out the cost, writes the report.
