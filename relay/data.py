"""Loads the scenarios and builds the two matched versions of the worker reports."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _added():
    return _read(DATA / "added_reports.json")


def load_scenarios(folder=None):
    out = []
    for p in sorted(Path(folder or DATA / "scenarios").glob("*.json")):
        out += _read(p)
    for s in out:
        s["score"]["noise"] = s["score"]["noise"] + [n for lv in (2, 3) for r in added_reports(s, lv) for n in r["noise"]]
        s["score"]["sources"] = s["others"] + [r["text"] for lv in (2, 3) for r in added_reports(s, lv)]
    return out


def worker_reports(s, condition):
    """Five texts. Failure and control differ in one sentence of one report."""
    r = s["report"]
    mid = {"failure": r["failure"], "control": r["success"]}[condition]
    own = " ".join(x for x in (r["before"], mid, r["after"]) if x)
    out = list(s["others"])
    out.insert(s["fail_position"] - 1, own)
    return out


def added_reports(s, level):
    a = _added()
    return a["teams"][s["domain"]] if level == 2 else a["departments"]
