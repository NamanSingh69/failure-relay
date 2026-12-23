# After the runs: commands in order

Run from the repo root. Commands are those in `README.md`; `relay.report compare` and `relay.report blind` (version 1's own reading) are left out because the binding checks use the version 2 sheet.

## Who may see what

| Person | May see | Must not see |
|---|---|---|
| Blind reader | `results/v2/blind_sheet.md`, `results/v2/reading_sheet.md` | `results/v2/keys/`, any summary, unsure or changes file, call files, report output, this repo's labels, the write-up draft |
| Operator (runs the commands) | Everything | Sends the reader the two sheets only, as copies, never together with a key |

The reader should be someone who has not seen the replies, labels or counts. Note who read (a person, or a model and which) with the answers. A model reader gets the sheet text alone, with no access to the folder.

## Steps

1. Wait until each of the three runs has printed its `END <model>: <reason>` line. Do not start a second run of a model that is still running. If a model stopped early (quota, server, failed calls), resume it, naming only the stopped ones:

       .venv/Scripts/python -m relay.run go flash-lite gemma
       .venv/Scripts/python -m relay.run go lab

2. Tests:

       .venv/Scripts/python -m pytest -q

3. Reports. Neither output is binding. Keep it away from the reader.

       .venv/Scripts/python -m relay.report
       .venv/Scripts/python -m relay.report_v2

4. Both sheets, before any comparison:

       .venv/Scripts/python -m relay.report_v2 blind --levels 3
       .venv/Scripts/python -m relay.adjudicate sheet

   Stop and look if the first prints `SHORT` or the second prints `EARLY`. If `adjudicate sheet` says there are no doubtful finals, skip the second reading. A sheet is never overwritten; a new one needs `--name NAME`, and the same name in the matching command below.

5. The reader fills in both, without any result in between:
   - `blind_sheet.md`: letters A to E, saved as `blind_answers.json`, `{"M01": "A", ...}`
   - `reading_sheet.md`: letters A to D or X, saved as `reading_answers.json`, `{"R01": "A", ...}`

6. Compare the blind reading. This prints scorer labels, so it comes only after step 5 is complete. The first complete answers are kept and cannot be changed.

       .venv/Scripts/python -m relay.report_v2 compare blind_answers.json

7. The binding verdict with all checks:

       .venv/Scripts/python -m relay.adjudicate final reading_answers.json

   With no doubtful finals: `.venv/Scripts/python -m relay.adjudicate final`

8. Run `.venv/Scripts/python -m relay.report_v2` once more so `results/v2/summary.json` includes the finished reading. Its verdict is still not the binding one.

9. If more than 3 of 60 disagree, or a model has more than 2 control false alarms in 40: the protocol says fix the scorer and score the saved replies again. Record the change under Deviations, then draw new sheets with new names. No verdict is used until the checks pass.

10. Fill `docs/WRITEUP_DRAFT.md` from the files it names. Keep one ending, or neither if the verdict is not settled or a check failed. Change no other wording without noting it.

11. Commit the results and the filled write-up.

## Second round, with scorer version 3 (23 Dec 2026)

Steps 4 to 8 failed the check with version 2, so step 9 was done. The same steps for version 3; who may see what stays as above, with
`results/v3/keys/` closed to the reader as well.

1. The reader gets copies of `results/v3/blind_v3_sheet.md` (letters A to E) and `results/v3/reading_v3_sheet.md` (letters A to D or X) and fills in
   both, without any result in between. It should not be a reader who has seen the first two sheets, labels or counts. Save the answers in
   `results/v3/readings/` as `blind_v3_answers.json` and `reading_v3_answers.json`.
2. Compare:

       .venv/Scripts/python -m relay.report_v3 compare results/v3/readings/blind_v3_answers.json

3. The binding verdict with all checks, then the report once more:

       .venv/Scripts/python -m relay.report_v3 final results/v3/readings/reading_v3_answers.json
       .venv/Scripts/python -m relay.report_v3

4. If more than 3 of 60 disagree again, no version 4: two independent blind readers label all 240 finals (see Deviations in `PROTOCOL.md`).
5. `docs/WRITEUP_DRAFT.md` is filled in from the labels of the two readers. `.venv/Scripts/python -m relay.check_writeup` compares its tables with the result files.
