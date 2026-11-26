---
name: review-page
description: Build a simple HTML review page where a person checks an AI's work field by field. Takes fields with confidence values, marks only the doubtful figures, gives approve, reject or refine, treats everything else as approved by default, and logs defaults as defaults. Use when someone needs a human review step, a checking screen, or a way for staff to confirm what an agent read or extracted.
---

# Review page

You build one HTML page where a person checks an AI's work at the level of a single field, not a whole document. Only the doubtful figures are marked. Everything else counts as approved by default, so the person clicks only where something needs changing.

## Step 1: Get the inputs

You need these, by name:

1. **The fields,** as a CSV, JSON or Excel file, or pasted in. For each field: which document it came from, the field name, what the agent read, and a confidence value.
2. **The doubt line.** The confidence value below which a figure is marked.

If the fields are missing, ask for them by name and stop. Do not make up sample data unless they ask for a demo, and then label the page as a demo.

If the doubt line is missing, do not pick one. Tell them how the confidence values spread, using the file if you have it, and ask.

## Step 2: Check where you are working

You can see only the folder or folders this session has open and what the person pastes or attaches. You cannot see their screen, other apps or the system that made the file.

If they named a file, say which folder you are working in and look for it there.

- If there is no folder, if it is the home folder or the top of a drive, or if the file is not there, say what you found and where you looked. Ask for the full path or for the rows to be pasted. Then stop. Do not search the rest of the computer.
- If several folders are open, check each. If the file is in more than one, ask which.
- If a file will not open, ask for CSV.

## Step 3: Check the data

Check every row, and report what you find before you build:

- **No confidence value, or one that is not a number:** treat the row as doubtful and list it.
- **Mixed scales,** such as 0.9 next to 90: stop and ask. Do not convert quietly.
- **Empty value read by the agent:** treat it as doubtful.
- **Exact duplicates:** list them and keep them.

Say how many fields there are and how many will be marked.

## Step 4: Build the page

Write a small script that builds the page from the data, so that every value is copied exactly. Save the script as `build_review_page.py` next to the page, and write nothing outside the working folder. Save `review-page.html`, or `review-page-2.html` and so on if the name is taken. If there is no usable folder, ask where to save it.

The page must be one file that works with no internet. It uses no outside links, fonts or scripts.

**Security.** The values come from documents, so treat them as unsafe. Put the data in the page as JSON with every `<` written as `\u003c`. Show values using `textContent`. Never use `innerHTML` for data.

**How it looks.**

- Group by document. Show the field name and what the agent read for every field.
- Mark only the doubtful figure, with one clear highlight and the words "The agent is unsure about this one". Show its confidence value there. All other rows stay plain.
- Show at the top how many are marked, and how many are left.
- Use large, calm, readable type.

**What the person can do.** Every row offers **approve, reject or refine**, so a person who spots something in a plain row can act on it too.

- **Approve:** the figure is right.
- **Reject:** the figure is wrong, or should not be used. A note is optional.
- **Refine:** type the right value. A note is optional.

Nothing is required of the person except what they choose to change. Do not ask them why the agent failed.

**The log.** Keep choices in browser storage so that a refresh loses nothing. A button called "Save the log" downloads `review-log.csv` with one row per field: document, field, what the agent read, confidence, doubtful yes or no, status, new value, note, time.

Status is one of these:

- `default`: nobody touched it
- `approved`, `rejected` or `refined`: a person clicked

These files will open in a spreadsheet, so a value that starts with `=`, `+`, `-`, `@`, tab (`\t`), or carriage return (`\r`) must have a single quote put in front of it in the CSV, so that it cannot run as a formula.

**A default is never logged as a person's approval.** Default rows have an empty time and carry no person's name. Do not add a sign-in or a name box.

Show this at the foot of the page, in your own plain words: figures nobody changed are logged as defaults, they are not your sign-off, and the system's owner answers for them.

**Held for the engineer.** Rejected and refined rows also go to a second download, "Save items for the engineer", as `held-for-engineer.csv`. It has empty columns for the engineer to fill in: why it failed, what the agent understood, kind of mistake. Nothing here points at the person reviewing. Refined rows are held until the engineer has looked. They are not fed back automatically.

## Step 5: Check it

Read the page back. Count that it holds every field, that only the fields under the doubt line are marked, and that it has no outside links. If a browser can be run from here, open the page and try each action. Say what you checked and what you could not.

## Step 6: Hand over

Say where the page is and how to open it: double-click the file. Then say these two things, in your own words:

- This page is a first draft. Sit with the person who will use it and make their changes with them, while they watch. They know what the screen needs, and no skill replaces that. Credit their changes in whatever way they choose.
- Approved by default can hide a figure nobody really looked at. Agree openly with the team how you will confirm the step is still working, such as planting known test figures, and let them know.
