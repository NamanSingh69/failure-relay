"""Every number in the tables of the write-up must be the one in the result files. No model calls."""
import re
from collections import Counter

import pytest

from relay import check_writeup as cw

TEXT = cw.WRITEUP.read_text(encoding="utf-8")


def cells():
    """(line number, start, end) of every number in a table row of the write-up"""
    return [(i, m.start(), m.end()) for i, line in enumerate(TEXT.splitlines()) if line.startswith("|") for m in re.finditer(r"\d+(?:[.,]\d+)*", line)]


def test_the_writeup_agrees_with_the_result_files():
    assert cw.problems(TEXT) == []


def test_one_wrong_number_anywhere_in_a_table_is_found():
    lines, spots = TEXT.splitlines(), cells()
    assert len(spots) > 300
    for i, a, b in spots:
        n = lines[i][a:b]
        changed = lines[:]
        changed[i] = lines[i][:a] + n[:-1] + str((int(n[-1]) + 1) % 10) + lines[i][b:]
        assert cw.problems("\n".join(changed)), f"not found: {n} in {lines[i]}"


def test_a_missing_row_a_missing_table_and_an_unknown_table_are_found():
    lines = TEXT.splitlines()
    rows = [i for i, x in enumerate(lines) if x.startswith("| Lost |")]
    assert rows and cw.problems("\n".join(x for i, x in enumerate(lines) if i != rows[0]))
    assert cw.problems("\n".join(x for x in lines if not x.startswith("|")))
    assert cw.problems(TEXT + "\n\n| New | table |\n|---|---|\n| a | 1 |\n")


def test_an_open_placeholder_is_found():
    assert cw.problems(TEXT + "\n[RESULT: something]\n")


@pytest.mark.parametrize("n", range(len(cw.sentences(cw.load()))))
def test_a_changed_number_in_a_checked_sentence_is_found(n):
    s = cw.sentences(cw.load())[n]
    assert re.search(r"\d", s)
    assert cw.problems(TEXT.replace(s, re.sub(r"\d", lambda m: str((int(m[0]) + 1) % 10), s, count=1)))


def test_the_totals_of_the_result_file_follow_from_its_240_finals():
    d = cw.load()
    for m in cw.MODELS:
        c = cw.labels(d, m)
        got = d["final"]["models"][m]
        assert sum(c["failure"].values()) == sum(c["control"].values()) == 40
        assert got["lost"] == sum(c["failure"][x] for x in cw.LOST)
        assert got["control_false_alarms"]["false_alarms"] == c["control"]["KEPT"] + c["control"]["VAGUE"]


def test_the_reading_of_causes_covers_exactly_the_false_alarms_and_the_lost_gemma_chains():
    d = cw.load()
    name = lambda f: f"{f['model']}|{f['scenario']}|{f['condition']}|{f['repeat']}"
    fin = d["final"]["finals"]
    alarms = {(f["entry"], name(f)) for f in fin if f["condition"] == "control" and f["binding"] in ("KEPT", "VAGUE")}
    lost = {name(f) for f in fin if f["model"] == "gemma" and f["condition"] == "failure" and f["binding"] in cw.LOST}
    assert Counter((x["entry"], x["id"]) for x in d["causes"]["false_alarms"]) == Counter(alarms)
    assert Counter(x["id"] for x in d["causes"]["gemma_losses"]) == Counter(lost)
    assert {x["cause"] for x in d["causes"]["false_alarms"]} == set(d["causes"]["causes"])


def test_every_quote_stands_word_for_word_in_the_saved_reply():
    d = cw.load()
    for x in d["causes"]["false_alarms"] + d["causes"]["gemma_losses"]:
        for level in (1, 2, 3):
            q = x.get(f"level_{level}")
            assert q is None or q in d["replies"][f"{x['id']}|{level}"], (x["id"], level)
