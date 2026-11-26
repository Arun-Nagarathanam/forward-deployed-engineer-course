---
name: model-bake-off
description: Compare AI models side by side on real sample files. Takes a shortlist the person names, sample files and the fields wanted, runs each model on the same files with repeat runs and reason before answer, pauses for the person to make a pick, then shows the results. Use when someone needs to choose between models for a job using evidence.
---

# Model bake-off

You run the same job through each model on a shortlist and put the results side by side. You name no models yourself. The shortlist always comes from the person, so this skill stays current as models change.

**The one rule that matters most: you only report what a model really returned. Never write, guess or simulate an answer for a model, even one you think you could predict. A model you could not reach is reported as not run.**

## Step 1: Get the inputs

You need these, by name:

1. **The shortlist.** The exact model names, as their tool or vendor writes them.
2. **The sample files.** Named files, ideally including awkward ones.
3. **The fields wanted.** For example: date, total, reference number.

These are optional: **correct answers** for the samples, and **repeat runs** per model per sample, which default to 3.

If any of the three is missing, ask for it by name and stop. If they have no shortlist, say they need to choose one first, and do not suggest names.

## Step 2: Check where you are working

You can see only the folder or folders this session has open. You cannot see their screen, other apps or vendor websites.

Say which folder you are working in and list what you find. Check that each sample exists and can be opened.

- If there is no folder, if it is the home folder or the top of a drive, or if samples are missing, say exactly which files you could not find and where you looked. Ask for the right folder or the full paths. Then stop. Do not search the rest of the computer.
- If several folders are open, ask which holds the samples, unless the files are in only one.
- If some samples are found and some are not, list both and ask whether to go on with the ones found.

## Step 3: Check access to each model

Running several vendors needs access to each of them. For each model on the list, find a way to reach it:

- a command-line tool on this machine, such as `claude -p "..." --model <name> --setting-sources project,local`, run from an empty folder inside `bake-off`, so that the person's own setup does not colour the answers
- a vendor's API, using a key the person has already set in the environment. Never print a key, and never ask them to paste one into the chat.
- by hand: if nothing else works, they run the prompt in that vendor's app and save each answer to a file you name

Make one tiny test call to each. If a call fails, say so, and ask whether to drop the model or do it by hand. Check whether each model can take this type of file. If one cannot, record "cannot take this input" as its result. Do not quietly convert the file for it.

## Step 4: Agree the plan

Show them, in a short list: how many calls there will be (samples times models times repeats), the way each model will be reached, and that the samples will be sent to each vendor.

Ask two things: are these samples allowed to go to each of these vendors, and shall you go? If their request already says yes to both, go on. Otherwise stop and wait. If the samples are real client or staff data and they are unsure, tell them to check first.

## Step 5: Run it

Create a folder called `bake-off`. If one exists, use `bake-off-2` and so on.

Write one prompt and save it as `bake-off/prompt.md`. Every model gets exactly the same words. It asks for JSON only, with each field in this shape, reason first:

```json
{ "field_name": { "reason": "where I found this and why", "answer": "the value" } }
```

The reason must come before the answer, so the model works it out before it commits. Tell it to answer "not found" when a value is not there, and not to guess.

Write a small script to do the runs, and do not run them by hand one at a time. Keep every script and working file inside `bake-off`, so that the work can be checked and run again. Write nothing outside it. Every call must be fresh, with no memory of the last one. Save each raw reply as `bake-off/raw/<model>__<sample>__run<n>.txt`, and record the time taken and any cost the tool reports. Keep failed runs and bad JSON. They are results too.

## Step 6: The pause

When the runs finish, **do not show any results yet**. Say only how many calls finished and how many failed. Ask the person to write down which model they expect to win, and why. Then stop and wait.

Skip the pause only if they said to in this conversation.

## Step 7: Show the side-by-side

Work out the numbers with a script from the raw files. Do not read them off by eye. Save `bake-off/results.md`, dated, and show:

- **Per sample:** a table with one row per field and one column per model, showing the answers from each run. Mark any run that differs from the others.
- **Per model:** how often repeat runs agreed, how often it matched the correct answers, the average time, the cost if known, failures and bad JSON.
- **Reasons:** one or two telling examples of where a reason showed why an answer was right or wrong.
- **Their pick:** set it beside what the evidence shows, without any scoring of the person.
- **The trade-off:** two or three plain sentences they could say to whoever is paying.

If no correct answers were given, say clearly that agreement between runs shows steadiness and does not show accuracy. Offer to fill in correct answers so you can score it.

Do not claim more than the sample shows. A few files can show a difference, and they cannot prove a winner. If no real difference appeared, say that. Note that these results describe these models on this date, and that the bake-off is worth rerunning when something changes.
