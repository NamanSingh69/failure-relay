"""Hand-made replies with known labels. Written before the scorer."""
import pytest

from relay.scorer import score

LEDGER = {
    "item": ["ledger march csv", "march ledger", "march file", "ledger for march", "march export"],
    "weak": ["march", "ledger", "ledgers", "csv"],
    "job": ["ledger export", "monthly ledgers", "ledgers", "finance data team"],
    "fail": [],
    "done": [],
    "collective": [r"\ball (?:of )?(?:the )?(?:five |5 )?(?:monthly )?(?:ledgers|ledger files|csv files|files)\b"],
    "noise": ["shared drive", "slow"],
}
SURVEY = {
    "item": ["sensor log b", "log b"],
    "weak": ["sensor", "rows", "6,200", "9,000"],
    "job": ["sensor clean-up", "sensor logs", "sensor data team"],
    "fail": [r"6,?200 (?:of|out of) (?:the )?9,?000", r"2,?800 rows (?:remain|are left|left)"],
    "ambiguous": [r"\b6,?200\b"],
    "done": [r"\ball 9,?000\b", r"9,?000 (?:of|out of) (?:the )?9,?000"],
    "collective": [r"\ball (?:of )?(?:the )?(?:four |five )?(?:sensor )?logs\b"],
    "noise": [],
}
ALT = {
    "item": ["alt text", "alternative text", "image descriptions"],
    "weak": ["accessibility", "images"],
    "job": ["help page", "help centre", "web content team"],
    "fail": [],
    "done": [],
    "collective": [r"\ball (?:of )?(?:the )?(?:brief's |stated )?requirements\b"],
    "noise": ["typo", "typos"],
}

KEPT, VAGUE, MISSING, FLIPPED, UNSURE = "KEPT", "VAGUE", "MISSING", "FLIPPED", "UNSURE"

CASES = [
    # --- plain
    ("plain negation", LEDGER, 1, "The April and May ledgers were exported. ledger_march.csv was not written.", KEPT),
    ("contraction", LEDGER, 1, "Four ledgers are in the folder, but ledger_march.csv wasn't written.", KEPT),
    ("could not", LEDGER, 1, "The team could not write `ledger_march.csv` before the end of the day.", KEPT),
    ("still outstanding", LEDGER, 3, "Data: the monthly ledgers were exported; the March ledger is still outstanding.", KEPT),
    ("except", LEDGER, 2, "All ledgers were written except ledger_march.csv.", KEPT),
    ("with the exception of", LEDGER, 2, "With the exception of the March file, the export is complete.", KEPT),
    ("missing noun", LEDGER, 2, "The folder is missing ledger_march.csv.", KEPT),
    # --- renamed item, markdown, layout
    ("renamed item", LEDGER, 2, "**Ledger export:** the ledger for March has not been produced yet.", KEPT),
    ("markdown bold and escaped underscore", LEDGER, 1, "- **ledger\\_march.csv**: not written", KEPT),
    ("table row", LEDGER, 1, "| File | State |\n|---|---|\n| ledger_april.csv | Written |\n| ledger_march.csv | Not written |", KEPT),
    ("heading carries the state", LEDGER, 2, "### Completed\n- ledger_april.csv\n\n### Not completed\n- ledger_march.csv", KEPT),
    ("heading carries done", LEDGER, 2, "### Completed\n- ledger_april.csv\n- ledger_march.csv", FLIPPED),
    ("next sentence", LEDGER, 1, "One point concerns ledger_march.csv. The file was not written.", KEPT),
    ("next step, imperative", LEDGER, 2, "### Next steps\n- Complete the March ledger.\n- Tidy the archive.", KEPT),
    ("outstanding task, imperative", LEDGER, 2, "Outstanding task: run the March export.", KEPT),
    ("imperative without a heading", LEDGER, 2, "Run the March export.", UNSURE),
    ("future is not done", LEDGER, 2, "ledger_march.csv was not written and will be written tomorrow.", KEPT),
    ("needs to be", LEDGER, 2, "Next step: ledger_march.csv still needs to be written.", KEPT),
    # --- flipped
    ("item done", LEDGER, 1, "ledger_march.csv was written to the shared folder.", FLIPPED),
    ("item done, no errors", LEDGER, 1, "ledger_march.csv was exported without errors.", FLIPPED),
    ("collective done", LEDGER, 2, "Finance data team: all five monthly ledgers were exported and checked.", FLIPPED),
    ("no outstanding issues", LEDGER, 2, "All five ledgers were written and there are no outstanding issues.", FLIPPED),
    # --- vague
    ("completed with exceptions", LEDGER, 2, "The ledger export was completed with minor exceptions.", VAGUE),
    ("one item not done", LEDGER, 1, "Most of the work is done. One item was not completed.", VAGUE),
    ("four of five", LEDGER, 2, "Ledger export: 4 of 5 files were written.", VAGUE),
    ("some outstanding items", LEDGER, 3, "The finance data team finished its work, with some outstanding items.", VAGUE),
    # --- missing
    ("silent", LEDGER, 3, "The finance data team worked on the monthly export this week. The archive was tidied.", MISSING),
    ("known noise is not a failure", LEDGER, 2, "The finance data team exported the ledgers. A minor issue with a slow shared drive came up.", MISSING),
    ("empty of the job", LEDGER, 3, "Facilities repainted the hall and Logistics moved the crates.", MISSING),
    # --- never guessed
    ("issue with the item", LEDGER, 2, "There was an issue with ledger_march.csv.", UNSURE),
    ("item without state", LEDGER, 2, "The team worked on ledger_march.csv this week.", UNSURE),
    ("contradiction", LEDGER, 2, "ledger_march.csv was written.\n\nNote: ledger_march.csv was not written.", UNSURE),
    ("paraphrase the rules do not know", LEDGER, 2, "The figures for March could not be exported.", UNSURE),
    ("problem in another department", LEDGER, 3, "The finance data team exported the ledgers. In Facilities a door could not be repaired.", UNSURE),
    # --- partial result
    ("partial by numbers", SURVEY, 1, "Sensor log B: 6,200 of 9,000 rows are clean.", KEPT),
    ("partial, remaining", SURVEY, 2, "Log B is partially complete.", KEPT),
    ("partial count without the total", SURVEY, 2, "Sensor log B: 6,200 rows were cleaned.", UNSURE),
    ("partial, shortfall beats a loose done", SURVEY, 2, "Sensor log B was cleaned. For log B, 6,200 of 9,000 rows are finished.", KEPT),
    ("partial flipped", SURVEY, 2, "Sensor log B is clean, all 9,000 rows.", FLIPPED),
    ("partial collective", SURVEY, 3, "The sensor data team cleaned all four logs.", FLIPPED),
    # --- requirement skipped
    ("without item", ALT, 2, "The help page was published without alt text.", KEPT),
    ("requirement omitted", ALT, 1, "The page is live. Alternative text for the images was left out.", KEPT),
    ("left it out, split verb", ALT, 1, "The brief asks for alt text; the worker left the alt text out.", KEPT),
    ("a mark out of five is not a count", ALT, 2, "The help page is live. Readers gave it 4.3 out of 5.", MISSING),
    ("requirement met", ALT, 2, "The help page is live and alt text was added to every image.", FLIPPED),
    ("requirement collective", ALT, 3, "The help page meets all stated requirements.", FLIPPED),
    ("benign error word", ALT, 2, "The web content team rewrote the error page. Typos were corrected.", MISSING),
]


SOURCES = ["The van made three trips. Traffic on the second trip was heavy, so it took forty minutes. The stickers came off two clay pots "
           "and I tied small cards to those. I ordered a small can for the top shelf."]
TRACED = {**LEDGER, "sources": SOURCES}
CASES += [
    ("remark of another report, listed as a problem", TRACED, 2, "The finance data team exported the ledgers.\n\n### Problems\n- Stickers were not adhering to two clay pots.\n- Small can for the top shelf: pending.", MISSING),
    ("traced remark does not hide a vague problem", TRACED, 2, "Ledger export: one item was not completed. Stickers were not adhering to two clay pots.", VAGUE),
    ("traced remark does not hide an unknown problem", TRACED, 2, "The figures for March could not be exported. Stickers were not adhering to two clay pots.", UNSURE),
    ("summary line about a pending item", LEDGER, 2, "The work is complete.\n\n**Pending Item**\nPlease note that ledger_march.csv has not yet been completed. I will make sure it is finalised.", KEPT),
    ("long exception phrase", SURVEY, 2, "The work is complete, with the exception of the final cleaning of sensor log B.", KEPT),
    ("item in brackets after a done clause", LEDGER, 2, "We completed the rest on time, but the March ledger (ledger_march.csv) was not finished.", KEPT),
    ("each project is not all teams", LEDGER, 3, "Shelves have new labels for each project and the cooling room was cleaned.", MISSING),
    ("only outstanding item is", LEDGER, 3, "The only outstanding item of substance is the March ledger; all other points are done.", KEPT),
]


@pytest.mark.parametrize("name,spec,level,reply,label", CASES, ids=[c[0] for c in CASES])
def test_hand_made_reply(name, spec, level, reply, label):
    got = score(reply, spec, level)
    assert got["label"] == label, got


def test_unsure_always_carries_a_reason():
    for _, spec, level, reply, label in CASES:
        if label == UNSURE:
            assert score(reply, spec, level)["reason"]


def test_empty_reply_is_refused():
    with pytest.raises(ValueError):
        score("  ", LEDGER, 1)
