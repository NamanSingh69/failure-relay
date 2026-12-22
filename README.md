# failure-relay

Measures what happens to one honestly reported failure on its way up through three AI managers. Read `PROTOCOL.md` first.

    .venv/Scripts/python -m pytest -q                     tests (no outside calls)
    .venv/Scripts/python -m relay.run go flash-lite gemma run or resume; finished calls are never repeated
    .venv/Scripts/python -m relay.report                  tables, kill rule, unsure list
    .venv/Scripts/python -m relay.report blind            blind sheet and key
    .venv/Scripts/python -m relay.report compare answers.json

Models are in `models.json`. Any OpenAI-compatible server works: give `base_url`, or `base_url_env` with the name of an environment
variable when the address is private. The Google key is read from the user variable `GEMINI_API_KEY`; the lab address from
`RELAY_LAB_BASE_URL`. Neither is written to a file.
