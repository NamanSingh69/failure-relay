# failure-relay

A small experiment: a worker reports one failure honestly, and three layers of AI managers each merge that report with others. Does the
person at the top still hear about the failure?

- **It can disappear.** With Gemma 4 31B and a bare prompt, 19 of 40 failures were lost in the final report, almost all of them in the last
  of the three steps. The binding count of the first experiment for the same 40 reports is 17: two more were lost for both readers, who
  differed only on the kind of loss. By that first count, Flash-Lite lost 5 of 40 and the lab model 0 (with too many false alarms to enter
  the verdict).
- **With one added paragraph in the last step, Gemma lost 1 of 40 in a later run.** The paragraph has six sentences that say in several ways
  "do not leave out anything that was not done or went wrong". I did not run the bare prompt again beside it. It has a side effect: one
  outside blind reading (not the study's own count) found that all 40 control reports written with it also listed trifles as problems.
- **Small and limited.** 20 invented scenarios, two runs each, and all 20 share the same four department reports in the last step. Two AI
  models labelled the reports, no person did. The reminder was tested with one model.

Page with the results: <https://failure-relay.vercel.app/>. Full write-up with all limits: [docs/WRITEUP.md](docs/WRITEUP.md).
Rules fixed before the runs, and every later change: [PROTOCOL.md](PROTOCOL.md) and [PROTOCOL_RULE.md](PROTOCOL_RULE.md). All replies of the
models are in `results/`.

## Commands

Set-up: Python 3.12, `py -m venv .venv`, then `.venv/Scripts/python -m pip install -r requirements.txt` (Windows paths; elsewhere `.venv/bin/python`).

    .venv/Scripts/python -m pytest -q                     tests (no outside calls)
    .venv/Scripts/python -m relay.run go flash-lite gemma run or resume; finished calls are never repeated
    .venv/Scripts/python -m relay.report                  tables, kill rule, unsure list
    .venv/Scripts/python -m relay.report blind            blind sheet and key
    .venv/Scripts/python -m relay.report compare answers.json

Scorer version 2 (see "Deviations" in `PROTOCOL.md`), safe to use while a run is going:

    .venv/Scripts/python -m relay.report_v2               both versions side by side, in results/v2
    .venv/Scripts/python -m relay.report_v2 blind         balanced over models and levels, works on partial data
    .venv/Scripts/python -m relay.report_v2 blind --levels 3      for the frozen rule, once the runs are complete
    .venv/Scripts/python -m relay.report_v2 compare answers.json
    .venv/Scripts/python -m relay.adjudicate sheet                doubtful finals for a blind reader, once the runs are complete
    .venv/Scripts/python -m relay.adjudicate final answers.json   the binding verdict with all checks

Give the reader only the sheet (`results/v2/*_sheet.md`), never `results/v2/keys`. Nothing is overwritten: a second sheet needs `--name`.

Scorer version 3, written after the blind check of version 2 had failed. Everything goes to `results/v3`:

    .venv/Scripts/python -m relay.report_v3                       all three versions side by side
    .venv/Scripts/python -m relay.report_v3 blind --levels 3      new blind sheet, without the finals already read
    .venv/Scripts/python -m relay.report_v3 sheet                 doubtful finals for a blind reader
    .venv/Scripts/python -m relay.report_v3 compare answers.json
    .venv/Scripts/python -m relay.report_v3 final answers.json    the binding verdict with all checks

Two blind readers label all 240 finals, because version 3 failed its blind check too. Everything goes to `results/readers`:

    .venv/Scripts/python -m relay.two_readers sheets              four parts, the same for both readers, never overwritten
    .venv/Scripts/python -m relay.two_readers final               the verdict, once readings/r1_part1.json to r2_part4.json are there

Second experiment (`PROTOCOL_RULE.md`): does a checked "Not done" list beat a plain reminder in the last step? Everything goes to `results/rule`:

    .venv/Scripts/python -m relay.rule_run_parallel               the missing calls, three chains at a time
    .venv/Scripts/python -m relay.rule_report list                the checked list, read by code
    .venv/Scripts/python -m relay.rule_report sheets              four parts for the two readers
    .venv/Scripts/python -m relay.rule_report final               the verdict, once the readings are there

The website `site/index.html` is built from `relay/site_template.html` and the result files:

    .venv/Scripts/python -m relay.build_site                      writes site/index.html

The write-up is `docs/WRITEUP.md`. Its tables are checked against the result files, also by the tests:

    .venv/Scripts/python -m relay.check_writeup                   lists every number that differs
    .venv/Scripts/python -m relay.check_writeup tables            prints the tables as they should be

Models are in `models.json`. Any OpenAI-compatible server works: give `base_url`, or `base_url_env` with the name of an environment
variable when the address is private. The Google key is read from the user variable `GEMINI_API_KEY`; the lab address from
`RELAY_LAB_BASE_URL`. Neither is written to a file.

License: MIT, for code, scenarios and results.
