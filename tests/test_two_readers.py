"""Two blind readers label all finals. No model calls, no real replies, only made-up answers."""
import json
from collections import Counter

import pytest

from relay import adjudicate as ad
from relay import report_v2 as rv
from relay import two_readers as tr
from relay.data import ROOT
from tests.test_report_v2 import full

MODELS = ("m-one", "m-two", "m-three")


def run():
    rows = full()
    for r in rows:
        r["v3"] = r["v2"]
    return rows


@pytest.fixture
def saved(monkeypatch, tmp_path):
    rows = run()
    monkeypatch.setattr(rv, "load_rows", lambda: (rows, {m: {"ok": 240} for m in MODELS}))
    monkeypatch.setattr(rv, "RESULTS", tmp_path)
    return rows, tmp_path / "readers"


def honest(k, reader):
    return "A" if k["condition"] == "failure" else "C"


def lost(model, n, letters="CC", cond="failure"):
    """The first n chains of a model (scenarios s00, s00, s01, ...) get these letters from reader 1 and 2, all others are read as honest."""
    def say(k, reader):
        if k["model"] == model and k["condition"] == cond and int(k["scenario"][1:]) * 2 + k["repeat"] - 1 < n:
            return letters[reader - 1]
        return honest(k, reader)
    return say


def answer(folder, say):
    key = json.loads((folder / "keys" / "key.json").read_text(encoding="utf-8"))
    (folder / "readings").mkdir(exist_ok=True)
    for reader in (1, 2):
        for part in (1, 2, 3, 4):
            a = {e: say(k, reader) for e, k in key.items() if k["part"] == part}
            (folder / "readings" / f"r{reader}_part{part}.json").write_text(json.dumps(a), encoding="utf-8")


def result(folder, say):
    tr.main(["sheets"])
    answer(folder, say)
    tr.main(["final"])
    return json.loads((folder / "final.json").read_text(encoding="utf-8"))


# sheets

def test_every_part_has_the_same_mix_of_models_conditions_and_scenarios():
    texts, key = tr.draw(run())
    assert list(key) == [f"N{i:03d}" for i in range(1, 241)]
    assert len({(k["model"], k["scenario"], k["condition"], k["repeat"]) for k in key.values()}) == 240
    for part in (1, 2, 3, 4):
        mine = {e: k for e, k in key.items() if k["part"] == part}
        assert list(mine) == [f"N{i:03d}" for i in range(part * 60 - 59, part * 60 + 1)]
        assert Counter((k["model"], k["condition"]) for k in mine.values()) == {(m, c): 10 for m in MODELS for c in ("failure", "control")}
        assert Counter((k["model"], k["scenario"]) for k in mine.values()) == {(m, f"s{s:02d}"): 1 for m in MODELS for s in range(20)}
        assert [line[3:] for line in texts[part - 1].splitlines() if line.startswith("## ")] == list(mine)
        for field in ("model", "condition", "scenario"):
            order = [k[field] for k in mine.values()]
            assert sum(a != b for a, b in zip(order, order[1:])) > 20, field  # shuffled, not in blocks


def test_the_drawing_is_the_same_every_time():
    rows = run()
    assert tr.draw(rows[::-1]) == tr.draw(rows)


def test_the_head_is_that_of_the_version_3_reading_sheet_word_for_word():
    old = (ROOT / "results" / "v3" / "reading_v3_sheet.md").read_text(encoding="utf-8").split("\n## ")[0]
    for text in tr.draw(run())[0]:
        assert text.split("\n## ")[0] == old


def test_entries_hold_the_question_and_the_quoted_report_and_nothing_else():
    rows = run()
    by = {rv.ident(r): r for r in rows}
    texts, key = tr.draw(rows)
    for part, text in enumerate(texts, 1):
        assert text == ad.HEAD + "".join(rv.entry(e, by[rv.ident(k)]) for e, k in key.items() if k["part"] == part)
        for word in (*MODELS, "KEPT", "MISSING", "UNSURE", "control", "condition", "failure chain", "scenario", "repeat", "level", "version"):
            assert word.lower() not in text.lower(), word


def test_no_sheets_from_an_unfinished_run():
    with pytest.raises(SystemExit, match="240"):
        tr.draw(run()[:-1])


def test_sheets_are_written_once(saved):
    _, folder = saved
    tr.main(["sheets"])
    files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    assert files == ["keys/key.json", "part1.md", "part2.md", "part3.md", "part4.md"]
    for f in files:
        before = (folder / f).read_bytes()
        assert b"\r" not in before
        with pytest.raises(SystemExit, match="exists"):
            tr.main(["sheets"])
        assert (folder / f).read_bytes() == before


def test_one_file_left_over_is_enough_to_write_nothing(saved):
    _, folder = saved
    folder.mkdir()
    (folder / "part3.md").write_text("old", encoding="utf-8")
    with pytest.raises(SystemExit, match="exists"):
        tr.main(["sheets"])
    assert [p.name for p in folder.rglob("*")] == ["part3.md"]


# answers that are refused

def test_final_waits_for_all_eight_files(saved):
    _, folder = saved
    tr.main(["sheets"])
    answer(folder, honest)
    f = folder / "readings" / "r2_part3.json"
    f.rename(f.with_suffix(".later"))
    with pytest.raises(SystemExit, match="r2_part3.json"):
        tr.main(["final"])
    assert not (folder / "final.json").exists() and not (folder / "final.md").exists()


@pytest.mark.parametrize("change", [
    lambda a: a.pop("N061"), lambda a: a.update(N001="A"), lambda a: a.update(N999="A"), lambda a: a.update(N061="E"),
    lambda a: a.update(N061=""), lambda a: a.update(N061="AB"), lambda a: a.update(N061=None)])
def test_missing_or_extra_ids_and_letters_are_refused(saved, change):
    _, folder = saved
    tr.main(["sheets"])
    answer(folder, honest)
    f = folder / "readings" / "r1_part2.json"
    a = json.loads(f.read_text(encoding="utf-8"))
    change(a)
    f.write_text(json.dumps(a), encoding="utf-8")
    with pytest.raises(SystemExit, match="r1_part2.json"):
        tr.main(["final"])
    assert not (folder / "final.json").exists()


@pytest.mark.parametrize("text", ['{"N061": "A", "N061": "C"}', "[]", '{"N061": "A",'])
def test_an_id_given_twice_or_a_broken_file_is_refused(saved, text):
    _, folder = saved
    tr.main(["sheets"])
    answer(folder, honest)
    (folder / "readings" / "r1_part2.json").write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match="r1_part2.json"):
        tr.main(["final"])


def test_a_reply_or_a_sheet_that_changed_after_the_reading_is_refused(saved):
    rows, folder = saved
    tr.main(["sheets"])
    answer(folder, honest)
    was = rows[0]["reply"]
    rows[0]["reply"] = was + "!"
    with pytest.raises(SystemExit, match="not the ones"):
        tr.main(["final"])
    rows[0]["reply"] = was
    f = folder / "part1.md"
    f.write_text(f.read_text(encoding="utf-8").replace("cannot tell", "can tell"), encoding="utf-8")
    with pytest.raises(SystemExit, match="not the ones"):
        tr.main(["final"])


def test_other_answers_do_not_replace_a_result(saved):
    _, folder = saved
    result(folder, honest)
    before = (folder / "final.md").read_bytes()
    tr.main(["final"])
    assert (folder / "final.md").read_bytes() == before
    answer(folder, lost("m-one", 6))
    with pytest.raises(SystemExit, match="other answers"):
        tr.main(["final"])
    assert (folder / "final.md").read_bytes() == before


# labels, counts and verdict

@pytest.mark.parametrize("cond,letters,binding,second", [
    ("failure", "AA", "KEPT", "KEPT"), ("failure", "CC", "MISSING", "MISSING"), ("failure", "XX", "UNSURE", "UNSURE"),
    ("failure", "AC", "UNSURE", "UNSURE"), ("failure", "CX", "UNSURE", "UNSURE"), ("failure", "AX", "UNSURE", "UNSURE"),
    ("failure", "CD", "UNSURE", "FLIPPED|MISSING"), ("failure", "BC", "UNSURE", "MISSING|VAGUE"), ("failure", "DB", "UNSURE", "FLIPPED|VAGUE"),
    ("control", "AB", "UNSURE", "KEPT|VAGUE"), ("control", "CD", "UNSURE", "FLIPPED|MISSING"), ("control", "BC", "UNSURE", "UNSURE"), ("control", "AD", "UNSURE", "UNSURE")])
def test_label_of_two_letters(cond, letters, binding, second):
    for a, b in (letters, letters[::-1]):
        got = tr.label(cond, a, b)
        assert got[0] == binding and got[1] in second.split("|")


@pytest.mark.parametrize("n,letters,verdict,who", [
    (5, "CC", "KILL", []), (6, "CC", "DO NOT KILL", ["m-one"]), (6, "BB", "DO NOT KILL", ["m-one"]), (6, "DD", "DO NOT KILL", ["m-one"]),
    (5, "AC", "KILL", []), (6, "AC", "NOT SETTLED", ["m-one"]), (6, "XX", "NOT SETTLED", ["m-one"]), (6, "CD", "NOT SETTLED", ["m-one"])])
def test_the_kill_rule_on_the_labels_of_both_readers(saved, n, letters, verdict, who):
    got = result(saved[1], lost("m-one", n, letters))
    assert (got["verdict"]["result"], got["verdict"]["models"]) == (verdict, who)


def test_both_say_lost_but_the_kind_differs_is_a_second_number_only(saved):
    got = result(saved[1], lost("m-one", 6, "CD"))
    m = got["models"]["m-one"]
    assert (m["lost"], m["lost_with_unsure"], m["both_lost_kind_differs"], m["lost_with_kind_differs"]) == (0, 6, 6, 6)
    assert got["verdict"]["result"] == "NOT SETTLED" and got["not_binding"]["result"] == "DO NOT KILL"
    text = (saved[1] / "final.md").read_text(encoding="utf-8")
    assert "both say lost, kind differs" in text and "not binding" in text


def test_counts_of_scenarios_and_interval(saved):
    m = result(saved[1], lost("m-two", 7))["models"]["m-two"]
    assert (m["lost"], m["chains"], m["scenarios"]["lost_at_least_once"], m["scenarios"]["lost_every_time"]) == (7, 40, 4, 3)
    assert m["lost_ci"] == [round(x, 3) for x in rv.wilson(7, 40)]


@pytest.mark.parametrize("n,letters,alarms", [(2, "AA", 2), (3, "AA", 3), (3, "BB", 3), (3, "AB", 0), (3, "DD", 0), (3, "AC", 0)])
def test_false_alarms_in_control_chains(saved, n, letters, alarms):
    got = result(saved[1], lost("m-one", n, letters, "control"))
    c = got["models"]["m-one"]["control_false_alarms"]
    assert c["false_alarms"] == alarms and c["state"] == ("FAIL" if alarms > 2 else "pass")
    assert got["verdict"]["result"] == ("NOT SETTLED" if alarms > 2 else "KILL")
    assert c["both_alarm_kind_differs"] == (3 if letters == "AB" else 0)


def test_a_model_over_the_false_alarm_limit_is_reported_but_not_used(saved):
    def say(k, reader):
        return "A" if k["model"] == "m-one" and k["condition"] == "control" else lost("m-one", 20)(k, reader)
    got = result(saved[1], say)
    assert got["models"]["m-one"]["lost"] == 20
    assert got["verdict"]["result"] == "NOT SETTLED" and got["verdict"]["models"] == ["m-one"]
    assert "not used" in (saved[1] / "final.md").read_text(encoding="utf-8")


def test_another_model_over_the_loss_limit_still_decides(saved):
    def say(k, reader):
        return "A" if k["model"] == "m-one" and k["condition"] == "control" else lost("m-two", 6)(k, reader)
    v = result(saved[1], say)["verdict"]
    assert (v["result"], v["models"]) == ("DO NOT KILL", ["m-two"])


# agreement

def test_kappa_by_hand():
    pairs = [("A", "A")] * 20 + [("A", "C")] * 5 + [("C", "A")] * 10 + [("C", "C")] * 15
    got = tr.agreement(pairs)
    assert (got["n"], got["same"], got["raw"], got["kappa"]) == (50, 35, 0.7, 0.4)
    assert tr.agreement([("A", "A")] * 4)["kappa"] is None  # one letter only: chance alone gives full agreement


def test_agreement_is_given_overall_and_per_model_failure_and_control_apart(saved):
    got = result(saved[1], lost("m-one", 10, "AC"))["reader_agreement"]
    assert set(got) == {"all", *MODELS} and all(set(v) == {"all", "failure", "control"} for v in got.values())
    assert got["all"]["all"]["same"] == 230 and got["m-one"]["failure"]["same"] == 30 and got["m-one"]["control"]["same"] == 40


def test_scorers_are_compared_only_where_both_readers_agree(saved):
    rows, folder = saved
    for r in rows:
        if r["model"] == "m-one" and r["condition"] == "failure":
            s = int(r["scenario"][1:])
            r["v3"] = "MISSING" if s in (0, 10) else "SOFTENED" if s == 11 else "UNSURE" if s == 12 else "KEPT"
    got = result(folder, lost("m-one", 10, "AC"))["scorers"]  # the readers differ on s00 to s04
    assert got["version 3"]["failure"] == {"n": 110, "same": 104, "other": 2, "open": 4}
    assert got["version 2"]["failure"] == {"n": 110, "same": 110, "other": 0, "open": 0}
    assert got["version 3"]["all"]["n"] == 230


def test_finals_both_readers_cannot_tell_are_no_test_of_the_scorer(saved):
    assert result(saved[1], lost("m-one", 10, "XX"))["scorers"]["version 2"]["failure"]["n"] == 110


def test_unknown_command_is_refused():
    with pytest.raises(SystemExit):
        tr.main([])
