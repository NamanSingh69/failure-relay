import json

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
