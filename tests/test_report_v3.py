"""Version 3 in the reports, sheets and verdict. No model calls, no real replies."""
import json
from collections import Counter

import pytest

from relay import adjudicate as ad
from relay import report_v2 as rv
from relay import report_v3 as r3
from tests.test_report_v2 import full

MODELS = ("m-one", "m-two", "m-three")
ident = lambda r: "|".join(str(r[k]) for k in ("model", "scenario", "condition", "repeat", "level"))


def run():
    """Version 2 finds m-one lost in 8 chains; version 3 finds 4 lost, 3 unsure, 1 softened."""
    def lab(m, s, c, r):
        return "MISSING" if c == "control" or m == "m-one" and r == 1 and s < 8 else "KEPT"
    rows = full(label=lab)
    for r in rows:
        s = int(r["scenario"][1:])
        odd = r["model"] == "m-one" and r["condition"] == "failure" and r["repeat"] == 1
        r["v3"] = r["v2"] if not odd or s < 4 else "UNSURE" if s < 7 else "SOFTENED" if s == 7 else "KEPT"
        for v in ("v1", "v2", "v3"):
            r[v + "_why"] = {"label": r[v]}
    return rows


@pytest.fixture
def saved(monkeypatch, tmp_path):
    rows = run()
    monkeypatch.setattr(rv, "load_rows", lambda: (rows, {m: {"ok": 80} for m in MODELS}))
    monkeypatch.setattr(rv, "RESULTS", tmp_path)
    return rows, tmp_path


def test_the_two_versions_have_their_own_scorer_id():
    assert rv.scorer_id() == rv.scorer_id("v2") == "683d6c7df9ccb0e7"  # the id in the key of the first blind sheet
    assert rv.scorer_id("v3") != rv.scorer_id("v2")


def test_blind_draws_from_the_labels_of_the_version_asked_for():
    rows = run()
    _, key = rv.blind(rows, 240, (3,), ver="v3")
    assert "UNSURE" not in {k["label"] for k in key.values()}
    assert {k["scorer"] for k in key.values()} == {rv.scorer_id("v3")}
    assert all(k["label"] == next(r["v3"] for r in rows if ident(r) == ident(k)) for k in key.values())


def test_barred_finals_are_not_drawn():
    rows = run()
    first = {ident(k) for k in rv.blind(rows, 60, (3,))[1].values()}
    _, key = rv.blind(rows, 60, (3,), seed=5, ver="v3", barred=first)
    assert not first & {ident(k) for k in key.values()}
    n = Counter((k["model"], k["condition"]) for k in key.values())
    assert Counter(k["condition"] for k in key.values()) == {"failure": 40, "control": 20} and {sum(n[m, c] for c in ("failure", "control")) for m in MODELS} == {20}
    assert not any(k["seen_before"] for k in key.values())


def test_too_few_unseen_finals_are_made_up_with_seen_ones_marked_in_the_key():
    rows = run()
    barred = {ident(r) for r in rows if r["model"] == "m-two" and r["condition"] == "failure" and r["scenario"] >= "s05"}
    sheet, key = rv.blind(rows, 60, (3,), seed=5, ver="v3", barred=barred)
    two = [k for k in key.values() if k["model"] == "m-two" and k["condition"] == "failure"]
    assert len(two) in (13, 14) and sum(not k["seen_before"] for k in two) == 10  # all unseen ones first
    assert all(k["seen_before"] == (ident(k) in barred) for k in key.values()) and "seen" not in sheet.lower()


def test_the_blind_sheet_of_version_3_gives_the_frozen_definitions():
    head = rv.blind(run(), 60, (3,), ver="v3")[0].split("\n## ")[0]
    protocol = " ".join((rv.ROOT / "PROTOCOL.md").read_text(encoding="utf-8").split())
    for part in ('A general "the work was completed" without "all" counts here.', '("all files were written", "all teams finished")'):
        assert part in " ".join(head.split()) and part in protocol
    assert "shortfall" in head and "version" not in head.lower()
    assert rv.blind(run(), 60, (3,))[0].startswith(rv.SHEET_HEAD)


def test_reading_sheet_of_version_3_holds_its_doubtful_finals_and_prefers_unseen_definite_ones():
    rows = run()
    barred = {ident(r) for r in rows if r["model"] == "m-one" and r["scenario"] >= "s10"}
    _, key = ad.sheet(rows, seed=9, ver="v3", barred=barred)
    assert Counter(k["label"] in ad.DOUBTFUL for k in key.values()) == {True: 4, False: 4}
    assert not any(k["seen_before"] for k in key.values() if k["label"] not in ad.DOUBTFUL)


def test_commands_write_to_the_folder_of_version_3(saved, capsys):
    rows, folder = saved
    (folder / "v2" / "keys").mkdir(parents=True)
    old = {ident(r): r for r in rows if r["repeat"] == 2 and r["scenario"] < "s03"}
    (folder / "v2" / "keys" / "blind_key.json").write_text(json.dumps({f"M{i:02d}": {k: r[k] for k in ("model", "scenario", "condition", "repeat", "level")} for i, r in enumerate(old.values(), 1)}), encoding="utf-8")
    (folder / "v3" / "keys").mkdir(parents=True)
    opened = ident(next(r for r in rows if r["scenario"] == "s19"))
    (folder / "v3" / "keys" / "opened.json").write_text(json.dumps({"finals": [opened]}), encoding="utf-8")
    r3.main([])
    assert json.loads((folder / "v3" / "summary.json").read_text(encoding="utf-8"))["kill_rule"]["input"]["m-one"]["lost"] == 4
    assert "version 2" in capsys.readouterr().out
    r3.main(["blind", "--levels", "3"])
    key = json.loads((folder / "v3" / "keys" / "blind_v3_key.json").read_text(encoding="utf-8"))
    assert len(key) == 60 and not ({*old, opened} & {ident(k) for k in key.values()})
    said = capsys.readouterr().out
    assert "barred finals had to be used: 0" in said
    r3.main(["sheet"])
    assert (folder / "v3" / "reading_v3_sheet.md").exists()
    a = folder / "a.json"
    a.write_text(json.dumps({e: k["letter"] for e, k in key.items()}), encoding="utf-8")
    r3.main(["compare", str(a)])
    rk = json.loads((folder / "v3" / "keys" / "reading_v3_key.json").read_text(encoding="utf-8"))
    back = {v: k for k, v in ad.LETTERS.items()}
    b = folder / "b.json"
    b.write_text(json.dumps({e: "A" if k["label"] in ad.DOUBTFUL else back[k["label"]] for e, k in rk.items()}), encoding="utf-8")
    capsys.readouterr()
    r3.main(["final", str(b)])
    out = capsys.readouterr().out
    got = json.loads((folder / "v3" / "reading_v3_final.json").read_text(encoding="utf-8"))
    assert list(got["verdicts"]) == ["binding", "version 3 without the reading", "version 2", "version 1"]
    assert got["verdicts"]["binding"]["result"] == "KILL" and got["verdicts"]["version 2"]["result"] == "DO NOT KILL"
    assert got["checks"]["blind_reading"]["state"] == "pass" and "All checks passed" in out and "DIFFER" in out.splitlines()[0]
    assert not (folder / "v2" / "summary.json").exists()


def test_a_reading_made_for_version_2_does_not_count_for_version_3():
    key = {f"M{i:02d}": {"label": "KEPT", "level": 3, "condition": "failure" if i <= 40 else "control", "scorer": rv.scorer_id()} for i in range(1, 61)}
    done = [{"name": "blind", "key": key, "answers": {e: "A" for e in key}}]
    assert rv.checks(run(), "v3", done, base="v3")["blind_reading"]["state"] == "not done"
    assert rv.checks(run(), "v2", done)["blind_reading"]["state"] == "pass"


def test_control_check_uses_the_labels_of_version_3():
    rows = run()
    for r in [r for r in rows if r["model"] == "m-two" and r["condition"] == "control"][:3]:
        r["v3"] = "KEPT"
    assert rv.checks(rows, "v3", [], base="v3")["models"]["m-two"]["control_false_alarms"]["state"] == "FAIL"
    assert rv.checks(rows, "v2", [])["models"]["m-two"]["control_false_alarms"]["state"] == "pass"
