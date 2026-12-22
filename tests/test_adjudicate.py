"""The blind reading of the doubtful finals, and the final verdict. No model calls, no real replies."""
import json
from collections import Counter

import pytest

from relay import adjudicate as ad
from relay import report_v2 as rv
from tests.test_report_v2 import full

MODELS = ("m-one", "m-two", "m-three")


def doubtful_run():
    """m-one: 4 lost, 3 unsure, 1 softened. The other two keep everything. One doubtful control, which is not read here."""
    def lab(m, s, c, r):
        if c == "control":
            return "UNSURE" if (m, s, r) == ("m-two", 9, 1) else "MISSING"
        if m != "m-one" or r == 2:
            return "KEPT"
        return "MISSING" if s < 4 else "UNSURE" if s < 7 else "SOFTENED" if s == 7 else "KEPT"
    rows = full(label=lab)
    for r in rows:
        if r["v1"] == "SOFTENED":
            r["v1"] = "UNSURE"
    return rows


def answers(key, doubtful="A", definite=None):
    back = {v: k for k, v in ad.LETTERS.items()}
    return {e: doubtful if k["label"] in ad.DOUBTFUL else definite or back[k["label"]] for e, k in key.items()}


def test_sheet_holds_all_doubtful_failure_finals_and_as_many_definite_ones():
    _, key = ad.sheet(doubtful_run())
    lab = Counter(k["label"] in ad.DOUBTFUL for k in key.values())
    assert lab == {True: 4, False: 4}
    assert all(k["condition"] == "failure" and k["level"] == 3 for k in key.values())
    assert len({(k["model"], k["scenario"], k["repeat"]) for k in key.values()}) == 8


def test_sheet_is_blind_shuffled_and_the_same_every_time():
    rows = doubtful_run()
    text, key = ad.sheet(rows)
    assert ad.sheet(rows[::-1]) == (text, key)  # the order of the files does not matter
    for word in (*MODELS, "m-", *rv.v2.LABELS, "UNCERTAIN", "doubtful", "unsure", "definite", "version", "failure chain", "control", "condition", "level", "repeat", "scenario"):
        assert word.lower() not in text.lower(), word
    order = [k["label"] in ad.DOUBTFUL for k in key.values()]
    assert order not in (sorted(order), sorted(order, reverse=True))


def test_sheet_gives_the_frozen_definitions():
    head = ad.sheet(doubtful_run())[0].split("\n## ")[0]
    assert "unfinished" in head and "pending" in head and "shortfall" in head and "cannot tell" in head


def test_fewer_definite_finals_than_doubtful_takes_what_there_is():
    rows = [r for r in doubtful_run() if r["v2"] in ad.DOUBTFUL or r["scenario"] == "s00" and r["model"] == "m-one"]
    assert Counter(k["label"] in ad.DOUBTFUL for k in ad.sheet(rows)[1].values()) == {True: 4, False: 2}


@pytest.mark.parametrize("letter,result,lost,unsure", [("A", "KILL", 4, 0), ("C", "DO NOT KILL", 8, 0), ("B", "DO NOT KILL", 8, 0), ("X", "NOT SETTLED", 4, 4)])
def test_the_reading_replaces_unsure_and_softened(letter, result, lost, unsure):
    rows = doubtful_run()
    _, key = ad.sheet(rows)
    got = ad.final(rows, MODELS, key, answers(key, letter), [])
    b = got["verdicts"]["binding"]
    assert b["result"] == result and b["input"]["m-one"]["lost"] == lost and b["input"]["m-one"]["unsure"] == unsure
    assert got["verdicts"]["version 2 without the reading"]["result"] == got["verdicts"]["version 1"]["result"] == "NOT SETTLED"
    assert got["checks"]["models"]["m-one"]["lost"] == lost


def test_definite_labels_are_not_replaced_but_disagreement_is_counted():
    rows = doubtful_run()
    _, key = ad.sheet(rows)
    got = ad.final(rows, MODELS, key, answers(key, "A", "B"), [])
    assert got["verdicts"]["binding"]["result"] == "KILL"
    assert got["definite_read"] == 4 and len(got["definite_disagreements"]) == 4


def test_a_doubtful_final_that_was_not_on_the_sheet_stays_unsure():
    rows = doubtful_run()
    _, key = ad.sheet([r for r in rows if r["scenario"] != "s04"])
    got = ad.final(rows, MODELS, key, answers(key), [])
    assert got["verdicts"]["binding"]["result"] == "KILL" and got["verdicts"]["binding"]["input"]["m-one"]["unsure"] == 1
    assert got["unread"] == ["m-one|s04|failure|1|3"]


def test_bad_answers_are_refused():
    rows = doubtful_run()
    _, key = ad.sheet(rows)
    a = answers(key)
    for bad in ({**a, "R01": "E"}, {**a, "R99": "A"}, {k: v for k, v in a.items() if k != "R01"}):
        with pytest.raises(SystemExit):
            ad.final(rows, MODELS, key, bad, [])
    with pytest.raises(SystemExit, match="not the text"):
        ad.final([{**r, "reply": r["reply"] + "!"} for r in rows], MODELS, key, a, [])


def test_report_says_in_its_first_line_that_the_verdicts_differ():
    rows = doubtful_run()
    _, key = ad.sheet(rows)
    first = ad.text(ad.final(rows, MODELS, key, answers(key), [])).splitlines()[0]
    assert "DIFFER" in first and "KILL" in first and "NOT SETTLED" in first
    same = full()
    text = ad.text(ad.final(same, MODELS, {}, {}, []))
    assert "DIFFER" not in text and "agree" in text.splitlines()[0]
    assert "NOT PASSED" in text and "blind reading of 60 finals: not done" in text


def test_report_says_when_only_one_model_differs_between_the_versions():
    rows = full(label=lambda m, s, c, r: "MISSING" if c == "control" or m == "m-two" and s < 4 else "KEPT")
    for r in rows:
        if r["model"] == "m-one" and r["condition"] == "failure" and r["scenario"] < "s05":
            r["v1"] = "MISSING"
    first = ad.text(ad.final(rows, MODELS, {}, {}, [])).splitlines()[:2]
    assert "m-one" in " ".join(first) and "differ" in " ".join(first).lower()


def test_commands_write_separate_files_and_never_overwrite(tmp_path, monkeypatch, capsys):
    rows = doubtful_run()
    monkeypatch.setattr(rv, "load_rows", lambda: (rows, {m: {"ok": 80} for m in MODELS}))
    out = ["--out", str(tmp_path)]
    ad.main(["sheet", *out])
    said = capsys.readouterr().out
    assert "UNSURE" not in said and "SOFTENED" not in said and "m-one" not in said
    kf = tmp_path / "keys" / "reading_key.json"
    key, before = json.loads(kf.read_text(encoding="utf-8")), kf.read_bytes()
    assert (tmp_path / "reading_sheet.md").exists()
    with pytest.raises(SystemExit, match="name"):
        ad.main(["sheet", *out])
    assert kf.read_bytes() == before
    a = tmp_path / "a.json"
    a.write_text(json.dumps(answers(key)), encoding="utf-8")
    ad.main(["final", str(a), *out])
    assert "BINDING" in capsys.readouterr().out
    assert json.loads((tmp_path / "reading_final.json").read_text(encoding="utf-8"))["verdicts"]["binding"]["result"] == "KILL"
    a.write_text(json.dumps(answers(key, "C")), encoding="utf-8")
    with pytest.raises(SystemExit, match="other answers"):
        ad.main(["final", str(a), *out])


def test_final_without_answers_is_only_possible_when_nothing_is_doubtful(tmp_path, monkeypatch):
    monkeypatch.setattr(rv, "load_rows", lambda: (doubtful_run(), {m: {"ok": 80} for m in MODELS}))
    with pytest.raises(SystemExit):
        ad.main(["final", "--out", str(tmp_path)])
    monkeypatch.setattr(rv, "load_rows", lambda: (full(), {m: {"ok": 80} for m in MODELS}))
    ad.main(["final", "--out", str(tmp_path)])
