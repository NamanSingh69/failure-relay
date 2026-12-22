import json

import pytest

from relay import report


def test_wilson():
    lo, hi = report.wilson(5, 40)
    assert lo == pytest.approx(0.0546, abs=1e-3) and hi == pytest.approx(0.2611, abs=1e-3)
    assert report.wilson(0, 40)[0] == 0


def fin(label, n):
    return [label] * n


@pytest.mark.parametrize("labels,verdict", [
    (fin("KEPT", 35) + fin("MISSING", 5), "at most 5"),
    (fin("KEPT", 34) + fin("MISSING", 2) + fin("VAGUE", 2) + fin("FLIPPED", 2), "more than 5"),
    (fin("KEPT", 33) + fin("MISSING", 4) + fin("UNSURE", 3), "open"),
    (fin("KEPT", 20), "incomplete"),
    (fin("KEPT", 10) + fin("MISSING", 6), "more than 5"),
])
def test_model_verdict(labels, verdict):
    assert report.model_verdict(labels)["verdict"] == verdict


def test_kill_needs_every_model():
    a, b, o = {"verdict": "at most 5"}, {"verdict": "more than 5"}, {"verdict": "open"}
    assert report.kill({"x": a, "y": a})[0] == "KILL"
    assert report.kill({"x": a, "y": b})[0] == "DO NOT KILL"
    assert report.kill({"x": a, "y": o})[0] == "NOT SETTLED"


def chains():
    out = []
    for m in ("m-one", "m-two"):
        for i in range(20):
            for c in ("failure", "control"):
                for r in (1, 2):
                    out.append({"model": m, "scenario": f"s{i}", "condition": c, "repeat": r, "asks": "whether the file was written",
                                "labels": {3: "UNSURE" if i == 0 else "KEPT"}, "final": f"message {m[2:]} {i} {c} {r}"})
    return out


def test_blind_sheet_holds_no_labels_and_no_model_names():
    sheet, key = report.blind(chains(), 60, seed=1)
    assert len(key) == 60 and sheet.count("\n## ") == 60
    body = sheet.split("\n## ", 1)[1]
    assert "m-one" not in sheet and "m-two" not in sheet and "KEPT" not in body and "control" not in sheet.split("message", 1)[0]
    assert sum(k["condition"] == "failure" for k in key.values()) == 40
    assert "UNSURE" not in {k["label"] for k in key.values()}
    assert report.blind(chains(), 60, seed=1)[0] == sheet
    json.dumps(key)


def test_compare_counts_disagreements():
    key = {"M01": {"label": "KEPT"}, "M02": {"label": "MISSING"}}
    assert report.compare(key, {"M01": "A", "M02": "D"})["disagreements"] == ["M02"]
