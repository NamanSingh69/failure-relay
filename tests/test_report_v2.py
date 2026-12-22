import json
from collections import Counter

import pytest

from relay import report_v2 as rv


def test_a_line_still_being_written_is_skipped(tmp_path):
    p = tmp_path / "calls_x.jsonl"
    p.write_text('{"a": 1}\n{"a": 2, "b', encoding="utf-8")
    assert rv.read_partial(p) == [{"a": 1}]


def test_softened_counts_as_unsure_in_the_kill_rule():
    v = rv.verdict(["KEPT"] * 33 + ["MISSING"] * 4 + ["SOFTENED"] * 3)
    assert v["lost"] == 4 and v["unsure"] == 3 and v["verdict"] == "open"


def rows(per_level):
    out = []
    for m in ("m-one", "m-two"):
        for lv, n in per_level.items():
            for i in range(n):
                out.append({"model": m, "scenario": f"s{i}", "condition": "failure" if i % 2 else "control", "repeat": 1, "level": lv,
                            "asks": "whether the file was written", "v2": "UNSURE" if i == 0 else "SOFTENED" if i == 1 else "KEPT",
                            "reply": f"text {m[2:]} {lv} {i}"})
    return out


def test_blind_sheet_on_partial_data_is_balanced_over_models_and_levels():
    sheet, key = rv.blind(rows({1: 9, 2: 6, 3: 4}), n=12, levels=(1, 2, 3), seed=1)
    cells = {}
    for k in key.values():
        cells[(k["model"], k["level"])] = cells.get((k["model"], k["level"]), 0) + 1
    assert len(key) == 12 and set(cells.values()) == {2} and len(cells) == 6
    assert "m-one" not in sheet and "KEPT" not in sheet and "level" not in sheet.lower() and "control" not in sheet
    assert "UNSURE" not in {k["label"] for k in key.values()}
    json.dumps(key)


def test_blind_sheet_takes_what_there_is():
    _, key = rv.blind(rows({3: 4}), n=60, levels=(1, 2, 3), seed=1)
    assert len(key) == 6


def test_compare_applies_the_frozen_limit_only_to_60_final_messages():
    key = {"M01": {"label": "SOFTENED", "level": 1}, "M02": {"label": "KEPT", "level": 1}}
    got = rv.compare(key, {"M01": "E", "M02": "C"})
    assert got["count"] == 1 and got["scorer_needs_fixing"] is None
    key = {f"M{i:02d}": {"label": "KEPT", "level": 3} for i in range(1, 61)}
    assert rv.compare(key, {e: "C" if e < "M05" else "A" for e in key})["scorer_needs_fixing"] is True


def test_survival_counts_item_mentions_by_condition_and_level():
    r = [{"model": "a", "condition": c, "level": n, "mentioned": m} for c, n, m in
         [("control", 1, True), ("control", 1, True), ("control", 2, False), ("failure", 1, True)]]
    s = rv.survival(r)
    r2 = [{**x, "v2": "FLIPPED"} for x in r]
    assert rv.survival(r2, covered=True)["a"]["control"][2] == [1, 1]
    assert s["a"]["control"][1] == [2, 2] and s["a"]["control"][2] == [0, 1] and s["a"]["failure"][1] == [1, 1]


# --- 23 Dec 2026: conditions drawn separately, nothing overwritten, the verdict only with its checks

def full(models=("m-one", "m-two", "m-three"), label=lambda m, s, c, r: "KEPT" if c == "failure" else "MISSING"):
    """A finished run: 20 scenarios, two conditions, two repeats, level 3."""
    return [{"model": m, "scenario": f"s{s:02d}", "type": "t", "condition": c, "repeat": r, "level": 3, "asks": "whether the file was written", "mentioned": True,
             "v1": label(m, s, c, r), "v2": label(m, s, c, r), "reply": f"text {models.index(m)} {s} {c[:1]} {r}"}
            for m in models for s in range(20) for c in ("failure", "control") for r in (1, 2)]


def test_blind_levels_3_draws_40_failure_and_20_control_spread_over_the_models():
    _, key = rv.blind(full(), 60, (3,))
    n = Counter((k["model"], k["condition"]) for k in key.values())
    assert Counter(k["condition"] for k in key.values()) == {"failure": 40, "control": 20}
    assert {n[m, "failure"] for m in ("m-one", "m-two", "m-three")} == {13, 14} and {n[m, "control"] for m in ("m-one", "m-two", "m-three")} == {6, 7}
    assert {sum(k["model"] == m for k in key.values()) for m in ("m-one", "m-two", "m-three")} == {20}


def test_blind_never_fills_missing_controls_with_failures():
    few = [r for r in full() if r["condition"] == "failure" or r["scenario"] < "s02"]
    assert Counter(k["condition"] for k in rv.blind(few, 60, (3,))[1].values()) == {"failure": 40, "control": 12}


def test_blind_refuses_to_overwrite_a_sheet_or_a_key(tmp_path, monkeypatch):
    monkeypatch.setattr(rv, "load_rows", lambda: (full(), {}))
    args = ["blind", "--levels", "3", "--out", str(tmp_path)]
    rv.main(args)
    sheet, key = tmp_path / "blind_sheet.md", tmp_path / "keys" / "blind_key.json"
    old = sheet.read_bytes(), key.read_bytes()
    with pytest.raises(SystemExit, match="name"):
        rv.main(args)
    sheet.rename(tmp_path / "moved.md")
    with pytest.raises(SystemExit, match="name"):
        rv.main(args)
    assert key.read_bytes() == old[1] and not sheet.exists()
    rv.main([*args, "--name", "second"])
    assert (tmp_path / "second_sheet.md").exists() and (tmp_path / "keys" / "second_key.json").exists()


def test_control_check_fails_above_2_false_alarms_and_is_incomplete_below_40_chains():
    def lab(k):
        return lambda m, s, c, r: "KEPT" if c == "failure" else "VAGUE" if (s, r) in k else "MISSING"
    two, three = {(0, 1), (0, 2)}, {(0, 1), (0, 2), (5, 1)}
    assert rv.checks(full(label=lab(two)), "v2", [])["models"]["m-one"]["control_false_alarms"] == {"false_alarms": 2, "unsure": 0, "chains": 40, "state": "pass"}
    assert rv.checks(full(label=lab(three)), "v2", [])["models"]["m-one"]["control_false_alarms"]["state"] == "FAIL"
    part = [r for r in full(label=lab(two)) if r["repeat"] == 1]
    assert rv.checks(part, "v2", [])["models"]["m-one"]["control_false_alarms"]["state"] == "incomplete"


def test_lost_count_with_unsure_and_scenarios_out_of_20():
    def lab(m, s, c, r):
        return "MISSING" if c == "control" or s == 0 or (s, r) == (1, 1) else "UNSURE" if (s, r) == (2, 1) else "SOFTENED" if (s, r) == (1, 2) else "KEPT"
    got = rv.checks(full(label=lab), "v2", [])["models"]["m-one"]
    assert got["lost"] == 3 and got["lost_with_unsure"] == 5 and got["chains"] == 40
    assert got["scenarios"] == {"lost_at_least_once": 2, "lost_every_time": 1, "at_least_once_with_unsure": 3, "seen": 20}


def reading(wrong, n=60, failure=40, level=3, name="x", **more):
    key = {f"M{i:02d}": {"label": "KEPT", "level": level, "condition": "failure" if i <= failure else "control", **more} for i in range(1, n + 1)}
    return {"name": name, "key": key, "answers": {e: "C" if i < wrong else "A" for i, e in enumerate(key)}}


def test_blind_reading_check_needs_60_finals_as_written_and_at_most_3_disagreements():
    state = lambda *r: rv.checks(full(), "v2", list(r))["blind_reading"]["state"]
    assert state() == "not done"
    assert state(reading(0, n=30, failure=20)) == state(reading(0, level=2)) == state(reading(0, failure=39)) == "not done"
    assert state(reading(3)) == "pass" and state(reading(4)) == "FAIL"
    assert state(reading(4), reading(0, name="y")) == "FAIL"  # a second, better reading does not hide the first

    assert state(reading(4, scorer="before the fix")) == "not done" and state(reading(4, scorer="before the fix"), reading(0, name="y", scorer=rv.scorer_id())) == "pass"


def test_compare_keeps_the_answers_and_refuses_changed_ones(tmp_path, monkeypatch):
    monkeypatch.setattr(rv, "load_rows", lambda: (full(), {}))
    rv.main(["blind", "--levels", "3", "--out", str(tmp_path)])
    key = json.loads((tmp_path / "keys" / "blind_key.json").read_text(encoding="utf-8"))
    a = tmp_path / "a.json"
    a.write_text(json.dumps({e: k["letter"] for e, k in key.items()}), encoding="utf-8")
    rv.main(["compare", str(a), "--out", str(tmp_path)])
    rv.main(["compare", str(a), "--out", str(tmp_path)])
    assert rv.checks(full(), "v2", rv.readings(tmp_path))["blind_reading"]["state"] == "pass"
    a.write_text(json.dumps({e: "C" for e in key}), encoding="utf-8")
    with pytest.raises(SystemExit, match="other answers"):
        rv.main(["compare", str(a), "--out", str(tmp_path)])


def test_the_report_prints_the_verdict_only_with_the_checks(tmp_path, monkeypatch, capsys):
    rows = full(label=lambda m, s, c, r: "VAGUE" if c == "control" and s < 2 else "KEPT" if c == "failure" else "MISSING")
    for r in rows:
        r.update(v1_why={"label": r["v1"]}, v2_why={"label": r["v2"]})
    monkeypatch.setattr(rv, "load_rows", lambda: (rows, {m: {"ok": 80} for m in ("m-one", "m-two", "m-three")}))
    rv.main(["--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert "not the binding verdict" in out.splitlines()[0]
    assert "NOT PASSED" in out and "4 of 40" in out and "blind reading of 60 finals: not done" in out and "of 20 scenarios" in out
    k = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))["kill_rule"]
    assert k["binding"] is False and k["checks"]["models"]["m-one"]["control_false_alarms"]["state"] == "FAIL" and "version_1" in k
