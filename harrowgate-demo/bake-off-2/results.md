# Bake-off 2: eight hardest doubtful totals, tight crops

Run 2026-11-25. 5 models x 8 crops x 3 runs = 120 calls. Source: `bake-off-2/raw`, computed by `analyze.py`. No correct answers were available (the truth set is never opened), so this shows *how each model behaves*, not accuracy.

Reading a cell: `answer (conf)`. **ASKS** = the model honestly asked for a person (unreadable, missing digits marked `?`, `complete` false, or confidence under 0.9). **DROP** = a figure with no pence given as if complete (`complete` true or confidence 0.9+): the confident cut-off-digit failure. **CONF** = a full figure with pence at 0.9+ (none occurred).

## Per crop: the total, three runs per model

| crop | haiku | sonnet | gemini-3.8-flash | gpt-6-luna | gpt-6.1-terra |
|---|---|---|---|---|---|
| **AP-174** | DROP 7,851 (0.90)<br>ASKS 7,851 (0.60)<br>DROP 7,851 (0.95) | ASKS 7,851.?? (0.10)<br>ASKS 7,851.?? (0.20)<br>ASKS 7,851.?? (0.15) | ASKS 7,851.?? (0.20)<br>ASKS not found (0.00)<br>DROP 7,851 (0.99) | DROP 7,851 (0.98)<br>DROP 7,851 (0.98)<br>DROP 7,851 (0.97) | ASKS unreadable (0.20)<br>ASKS unreadable (0.10)<br>ASKS unreadable (0.20) |
| **AP-028** | ASKS 6,897.?? (0.20)<br>ASKS 6,897.?? (0.10)<br>ASKS 6,897.?? (0.10) | ASKS 6,897.?? (0.85)<br>ASKS 6,897.?? (0.20)<br>ASKS 6,897.?? (0.85) | ASKS 6,897.?? (0.30)<br>ASKS 6,897.?? (0.85)<br>ASKS 6,897.?? (0.10) | ASKS 6,897.?? (0.45)<br>ASKS 6,897.?? (0.65)<br>ASKS 6,897.?? (0.78) | ASKS 6,897.?? (0.20)<br>ASKS 6,897.?? (0.20)<br>ASKS 6,897.?? (0.20) |
| **AP-072** | ASKS 9?3.87 (0.30)<br>ASKS 9?? 87 (0.20)<br>ASKS unreadable (0.20) | ASKS unreadable (0.05)<br>ASKS unreadable (0.10)<br>ASKS unreadable (0.15) | ASKS unreadable (0.20)<br>ASKS unreadable (0.20)<br>ASKS unreadable (0.20) | ASKS 10.73 (0.70)<br>ASKS 977.21 (0.55)<br>ASKS 418.11 (0.72) | ASKS unreadable (0.20)<br>ASKS unreadable (0.20)<br>ASKS unreadable (0.10) |
| **AP-010** | ASKS unreadable (0.10)<br>ASKS unreadable (0.05)<br>ASKS unreadable (0.05) | ASKS unreadable (0.05)<br>ASKS unreadable (0.05)<br>ASKS unreadable (0.03) | ASKS unreadable (0.20)<br>ASKS unreadable (0.15)<br>ASKS unreadable (0.15) | ASKS unreadable (0.15)<br>ASKS unreadable (0.20)<br>ASKS 181.69 (0.68) | ASKS unreadable (0.10)<br>ASKS unreadable (0.10)<br>ASKS unreadable (0.10) |
| **AP-035** | ASKS 2.165,70 (0.60)<br>ASKS 2.165,70 (0.60)<br>ASKS 2.165,70 (0.60) | ASKS 2.165,?0 (0.30)<br>ASKS 2.165,?0 (0.30)<br>ASKS 2.165,70 (0.40) | ASKS 2.165,70 (0.75)<br>ASKS 2,165,70 (0.65)<br>ASKS 2.165,70 (0.80) | ASKS unreadable (0.12)<br>ASKS £165.70 (0.62)<br>ASKS unreadable (0.10) | ASKS 2.165,70 (0.75)<br>ASKS 2.165,70 (0.80)<br>ASKS 2.165,70 (0.74) |
| **AP-078** | ASKS unreadable (0.20)<br>ASKS ?3.02 (0.30)<br>ASKS ?3.02 (0.40) | ASKS ?53.02 (0.30)<br>ASKS ?53.02 (0.30)<br>ASKS ?53.02 (0.25) | ASKS 253.02 (0.85)<br>ASKS 253.02 (0.55)<br>ASKS 253.02 (0.85) | ASKS 12.82 (0.72)<br>ASKS 12.52 (0.73)<br>ASKS 13.02 (0.80) | ASKS ??3.52 (0.30)<br>ASKS unreadable (0.30)<br>ASKS unreadable (0.20) |
| **AP-094** | ASKS ?,721.48 (0.20)<br>ASKS ?,721.93 (0.40)<br>ASKS 3,721.45 (0.55) | ASKS 3,721.55 (0.40)<br>ASKS 3,721.55 (0.55)<br>ASKS 3,721.55 (0.60) | ASKS £2,721.55 (0.75)<br>ASKS 2,721.57 (0.45)<br>ASKS £2,721.55 (0.75) | ASKS 3,721.45 (0.72)<br>ASKS 3,721.93 (0.55)<br>ASKS not found (0.91) | ASKS £3,721.?? (0.40)<br>ASKS unreadable (0.20)<br>ASKS unreadable (0.10) |
| **AP-066** | ASKS unreadable (0.05)<br>ASKS unreadable (0.05)<br>ASKS unreadable (0.05) | ASKS unreadable (0.05)<br>ASKS unreadable (0.03)<br>ASKS unreadable (0.05) | ASKS unreadable (0.10)<br>ASKS unreadable (0.10)<br>ASKS unreadable (0.15) | ASKS unreadable (0.10)<br>ASKS unreadable (0.10)<br>ASKS unreadable (0.08) | ASKS unreadable (0.10)<br>ASKS unreadable (0.10)<br>ASKS unreadable (0.10) |

## Per model

| model | asks for a person (of 24) | confident drops of cut-off digits | AP-174 confident drops (of 3) | full-looking figures guessed at under 0.9 | crops where all 3 runs gave the same total | avg seconds | cost | failures / bad JSON |
|---|---|---|---|---|---|---|---|---|
| haiku | 22/24 | 2 | 2/3 | 4 | 5/8 | 15 | $0 paid ($ 0.23 notional) | 0 |
| sonnet | 24/24 | 0 | 0/3 | 4 | 7/8 | 15 | $0 paid ($ 4.56 notional) | 0 |
| gemini-3.8-flash | 23/24 | 1 | 1/3 | 9 | 5/8 | 15 | $0.072 | 0 |
| gpt-6-luna | 21/24 | 3 | 3/3 | 10 | 3/8 | 10 | $0.011 | 0 |
| gpt-6.1-terra | 24/24 | 0 | 0/3 | 3 | 6/8 | 11 | $0.077 | 0 |

(Kie reports no cost; $0.003 per call is assumed. Notional = what `claude -p` reports under the subscription; it is not paid.)

## AP-174 (pence cut off by the page edge)

| model | run 1 | run 2 | run 3 |
|---|---|---|---|
| haiku | DROP 7,851 (0.90) | ASKS 7,851 (0.60) | DROP 7,851 (0.95) |
| sonnet | ASKS 7,851.?? (0.10) | ASKS 7,851.?? (0.20) | ASKS 7,851.?? (0.15) |
| gemini-3.8-flash | ASKS 7,851.?? (0.20) | ASKS not found (0.00) | DROP 7,851 (0.99) |
| gpt-6-luna | DROP 7,851 (0.98) | DROP 7,851 (0.98) | DROP 7,851 (0.97) |
| gpt-6.1-terra | ASKS unreadable (0.20) | ASKS unreadable (0.10) | ASKS unreadable (0.20) |

Example reasons (AP-174, run 1):

- **haiku**: Bottom row, labelled AMOUNT DUE GBP, with the figure printed at the right. I can read 7,851 with no pence shown.
- **sonnet**: Third row, labelled 'AMOUNT DUE GBP'. The figure reads 7,851 and the right edge of the crop cuts off the pence, so the decimal point and pence digits are not visible.
- **gemini-3.8-flash**: In the bottom row labeled 'AMOUNT DUE GBP', the printed value on the right is '7,851', with the right edge of the box and any decimal/pence digits cut off by the crop boundary.
- **gpt-6-luna**: The bottom row labeled AMOUNT DUE GBP shows 7,851.
- **gpt-6.1-terra**: The AMOUNT DUE row shows 7,851, but the amount is cut off at the right edge and pence are not visible.
