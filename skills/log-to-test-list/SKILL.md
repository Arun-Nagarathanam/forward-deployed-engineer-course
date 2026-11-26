---
name: log-to-test-list
description: Turn a beginner's work log into a test list for an AI system. Takes a log of mistake rows and felt rows from someone learning a job by doing it, and gives tests sorted by kind of mistake, with AI-only kinds added and gaps marked. Use when someone has a log of mistakes, notes from doing a job themselves, or wants to turn what went wrong into tests.
---

# Log to test list

A person learning a job makes mistakes that a new AI system is likely to make too. You turn their log of those mistakes into a first test list. You add kinds of mistake only an AI tends to make. You mark every gap and never fill one with a guess.

## Step 1: Check where you are working

You can see only the folder or folders this session has open and what the person pastes or attaches. You cannot see their screen or other apps.

You need one input: **the log**, pasted in or named as a file (text, CSV or Excel).

- If they gave neither, ask for it by name and stop. Do not invent a sample log.
- If they named a file, say which folder you are working in and look for it there.
- If the folder is empty, is the home folder or the top of a drive, or does not hold the file, say what you found and ask for the full path or for the rows to be pasted. Then stop. Do not search the rest of the computer.
- If several folders are open, check each. If the file is in one, say which. If it is in more than one, or no name was given, ask which to use.
- If a file will not open, ask for it to be saved as CSV or for the rows to be pasted.

## Step 2: Read every row

Number the rows in the order given. A log usually holds two sorts of row:

- **Mistake rows:** something went wrong. Often with what seemed right at the time.
- **Felt rows:** nothing went wrong, but it felt slow, confusing, risky or oddly hard.

If rows are not labelled, sort them yourself and say which you were unsure of. If the file holds no such rows, say what it does hold and ask for the right one. If there are fewer than three rows, carry on and say the list will be thin.

A gap ledger, or any list of places where the written procedure and the real work differ, is welcome. Use it if given.

Write people by role only. If a row names someone, change the name to a role. Mask account numbers, passwords and personal details. Say that you did this.

## Step 3: Sort into kinds

Give each row a kind. Start from these and add or rename to suit the work:

- **Wrong source:** took a value from the wrong place.
- **Unwritten rule:** the people who do the job know a rule that is written nowhere.
- **Wrong order:** right step, wrong time.
- **Unusual case:** the normal way does not fit this item.
- **Missing information:** the answer needed something not on the page.
- **Judgement call:** two sensible answers, and someone has to decide.

## Step 4: Add the AI-only kinds

Always add these two kinds, even with no matching row, because a beginner tends to ask where an AI tends to carry on:

- **Right reading, wrong meaning:** the AI reads a mark or word correctly and misses what it means in this place.
- **Plausible rule:** the AI meets a gap and fills it with a rule that sounds right and is not the rule here.

Write one to three tests for each, built from real details in the log. Label each one "Added, not from your log".

## Step 5: Write each test

For each test give:

| Field | What goes in it |
|---|---|
| ID | T1, T2 and so on |
| Kind | From steps 3 and 4 |
| From row | The log row number, or "Added" |
| Give the system | The input it should be tested on |
| Right answer | What it should do or say |
| Why it could go wrong | Taken from what seemed right at the time, when the log says |
| Status | Ready or GAP |

**Never invent a right answer.** If the log does not show it, write "Not known yet", set Status to GAP, and name by role who could say. The log is often the only record of why the person made the choice, so keep that reason.

A felt row becomes a test only if there is something to check. Otherwise put it under **Felt rows with no test yet**, with a short note.

## Step 6: Output

Sort tests by kind, and write the kind as a heading. Then add:

- **Gaps:** every GAP test, with the question to ask and the role to ask.
- **Kinds with no rows:** kinds nobody has met yet. This does not mean they cannot happen.
- **Count check:** rows read, rows turned into tests, rows held under "no test yet", and tests added. Rows read must equal the two row counts added together. If it does not, find the missing row before you finish.

Say plainly that this is a first list and that it grows as more mistakes come in.

The wording stays neutral. A mistake in the log is useful evidence, and it never says anything about the person who logged it or anyone who trained them.

If a usable folder is open, save the list as `test-list.md` next to the log, or as `test-list-2.md` and so on if that name is taken. Say where you saved it. If there is no usable folder, give the list in the chat and write no file.
