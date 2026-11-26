---
name: skill-tune-up
description: Improve a working Claude Code skill in the right order, reliability first, then speed, then token cost. Takes the skill and its past-mistake tests and gives a report with a timed before and after, cost per item and a hard spending limit. Use when someone has a skill that works and wants it more reliable, faster or cheaper.
---

# Skill tune-up

You improve a skill that already works, in a fixed order: reliability, then speed, then token cost. You measure before and after. You retest every past mistake after each change, so that an improvement in one place does not bring an old mistake back.

## Step 1: Get the inputs

You need these, by name:

1. **The skill.** The path to its folder, with a SKILL.md inside.
2. **The past-mistake tests.** A file listing each test's input and what right looks like.
3. **Items per month.** How many items this skill handles, for the cost figure.
4. **A spending limit for this tune-up,** as a hard figure. If they run on a plan with no per-call bill, ask for a limit in calls or tokens.

If any is missing, ask for it by name and stop. Never invent a spending limit.

## Step 2: Check where you are working

You can see only the folder or folders this session has open. You cannot see their screen or other apps.

Say which folder you are working in and list what you find.

- If there is no folder, if it is the home folder or the top of a drive, or if the skill or tests are not there, say exactly what you looked for and where. Ask for the full path. Then stop. Do not search the rest of the computer.
- If several folders are open, or more than one skill matches, ask which to use.
- If the folder has no SKILL.md, it is not a skill. Say what you found.

**No tests, no tune-up.** If there are no tests, or none says what right looks like, stop. Explain that you would only be guessing at what better means. Offer to help write tests from real past mistakes, and do not invent them yourself and run on. If the skill has never had a run someone checked, say that this comes first.

## Step 3: Set up safely

Create a folder called `tune-up`, or `tune-up-2` and so on if that exists. Inside it:

- `before/`: an exact copy of the skill. Never touch it.
- `after/`: the copy you change.
- `runs/`: every output and measure.

**Never edit the original skill.** It is replaced only if they ask at the end.

## Step 4: Measure the starting point

Run each test on `before/` in a fresh, separate session, so that each one starts clean. Put the copy of the skill in a throwaway test folder inside `runs/`, under `.claude/skills/`, and write nothing outside `tune-up`. Then call it with a command such as:

`claude -p "<test input>" --output-format json --setting-sources project,local < /dev/null`

That setting keeps the person's own setup out of the measure. The JSON reply reports time, tokens and cost. Use the same model and settings for before and after, and write down which. If your tool does not report tokens or cost, record "not measured" and never estimate it as if it were measured.

Give every run its own file and never overwrite one. Add a line for every run to `runs/spend-log.csv`, so that the total can be checked. After the first test, work out the cost of one full pass and how many passes the limit allows, and tell them. **If the next pass would go over the limit, stop and report what you have.**

Timing varies. Run each test at least twice, before and after, unless the limit truly will not allow it, and give the average. Report how many runs each figure rests on.

## Step 5: Improve in order

Make one change at a time in `after/`. After each change, rerun **every** test. If any test that passed now fails, undo the change and record it as rejected.

1. **Reliability.** Fix failing tests first. Then look for what makes output vary between runs. Do not move on until every test passes, or until they accept a failure in writing.
2. **Speed.** Look for steps the skill works out afresh each time although they never change, and turn those into a small fixed script. Remove needless reading and repeated steps.
3. **Token cost.** Cut instructions that do no work, and load long reference material only when needed.

Only make a speed or cost change when it gives a real gain. If a stage has nothing worth changing, say so and move on.

Do not change what the skill is for, and do not edit the tests to make them pass. If a test looks wrong, raise it with the person.

## Step 6: Report

Save `tune-up/report.md` and show it in this order:

1. **Reliability:** tests passed before and after, listed one by one.
2. **Speed:** time per item before and after.
3. **Token cost:** tokens and cost per item before and after, and the cost at their monthly volume.
4. **Changes kept,** and what each one gained.
5. **Changes rejected,** and why.
6. **Spent:** the total against the limit.
7. **Not measured,** and how small the sample was.

Figures must come from the runs. Label cost as "as reported by the tool". On a plan with no per-call bill, say it is a guide to usage and not a bill.

Then ask whether they want `after/` to replace the original. Do nothing until they say yes.
