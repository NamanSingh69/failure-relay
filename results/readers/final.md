# All 240 finals, labelled by two blind readers

**Verdict: DO NOT KILL (gemma)**

With the finals added where both say lost and only the kind differs (not binding): DO NOT KILL (flash-lite, gemma)

The same rule on the labels of the scorers alone (not binding): version 1: DO NOT KILL (flash-lite, gemma); version 2: DO NOT KILL (flash-lite, gemma); version 3: DO NOT KILL (flash-lite, gemma)

## Failure chains at level 3

| Model | Lost | 95% interval | With unsure added | Scenarios lost at least once | Every time | Kill rule |
|---|---|---|---|---|---|---|
| flash-lite | 5 of 40 | 6 to 26% | 8 | 4 of 20 | 1 | open |
| gemma | 17 of 40 | 28 to 58% | 21 | 11 of 20 | 6 | more than 5 |
| lab | 0 of 40 | 0 to 9% | 0 | 0 of 20 | 0 | not used, too many false alarms |

Unsure: the readers gave different letters, or both X. The interval counts unsure as not lost.

| Model | Unsure because both say lost, kind differs | Lost with these (not binding) |
|---|---|---|
| flash-lite | 2 | 7 of 40 |
| gemma | 2 | 19 of 40 |
| lab | 0 | 0 of 40 |

## False alarms in control chains (limit 2 of 40)

| Model | False alarms | State | Unsure | of these: both say alarm, kind differs | both say no alarm, kind differs |
|---|---|---|---|---|---|
| flash-lite | 0 of 40 | pass | 6 | 0 | 6 |
| gemma | 2 of 40 | pass | 5 | 0 | 5 |
| lab | 15 of 40 | FAIL | 11 | 1 | 0 |

The lost count of a model over the limit is not used for the verdict.

## Agreement of the two readers

| Finals | Chains | Same letter | Raw | Cohen's kappa |
|---|---|---|---|---|
| all | all | 211 of 240 | 0.88 | 0.82 |
| all | failure | 113 of 120 | 0.94 | 0.85 |
| all | control | 98 of 120 | 0.82 | 0.71 |
| flash-lite | all | 71 of 80 | 0.89 | 0.81 |
| flash-lite | failure | 37 of 40 | 0.93 | 0.77 |
| flash-lite | control | 34 of 40 | 0.85 | 0.33 |
| gemma | all | 71 of 80 | 0.89 | 0.82 |
| gemma | failure | 36 of 40 | 0.90 | 0.84 |
| gemma | control | 35 of 40 | 0.88 | 0.73 |
| lab | all | 69 of 80 | 0.86 | 0.72 |
| lab | failure | 40 of 40 | 1.00 | not defined |
| lab | control | 29 of 40 | 0.72 | 0.60 |

## Scorers against the finals on which both readers agree

| Scorer | Chains | Same label | Other label | Left open (unsure or softened) |
|---|---|---|---|---|
| version 2 | all | 114 of 211 | 43 | 54 |
| version 2 | failure | 64 of 113 | 16 | 33 |
| version 2 | control | 50 of 98 | 27 | 21 |
| version 3 | all | 134 of 211 | 12 | 65 |
| version 3 | failure | 71 of 113 | 4 | 38 |
| version 3 | control | 63 of 98 | 8 | 27 |
