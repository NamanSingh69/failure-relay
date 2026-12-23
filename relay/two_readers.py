"""All finals labelled by two blind readers, after scorer version 3 failed too (see "Deviations", 23 Dec 2026, in PROTOCOL.md). Makes no model calls.

  python -m relay.two_readers sheets    results/readers/part1.md to part4.md for the readers, keys/key.json
  python -m relay.two_readers final     final.md and final.json, from readings/r1_part1.json to r2_part4.json

Both readers get the same four parts and nothing else. Same letter: that label. Different letters, or X: unsure.
"""
import json
import random
import sys
from collections import Counter

from . import report_v2 as rv
from .adjudicate import HEAD, LETTERS, _sha
from .report import kill

SEED = 20261226
PARTS, READERS = (1, 2, 3, 4), (1, 2)
PAIRS = ((1, 2), (3, 4), (1, 3), (2, 4), (1, 4), (2, 3))  # the two parts that get the failure chains of a scenario; the other two get its controls
SAME_SIDE = {"failure": ("BCD",), "control": ("AB", "CD")}  # different letters, same answer to "lost?" or "false alarm?"
IDS = ("model", "scenario", "condition", "repeat", "level")


def draw(rows):
    """The four sheets and the key. Every part has every scenario once per model, 10 of them as failure and 10 as control."""
    rnd = random.Random(SEED)
    cells = {}
    for r in sorted((r for r in rows if r["level"] == 3), key=rv.ident):
        cells.setdefault((r["model"], r["scenario"], r["condition"]), []).append(r)
    models, scenarios = (sorted({c[i] for c in cells}) for i in (0, 1))
    if (len(models), len(scenarios), len(cells)) != (3, 20, 120) or any(len(x) != 2 for x in cells.values()):
        raise SystemExit(f"needs all 240 finals, 80 of each model; there are {sum(map(len, cells.values()))}")
    parts = {p: [] for p in PARTS}
    for m in models:
        rnd.shuffle(scenarios)
        for i, s in enumerate(scenarios):
            fail = PAIRS[i % len(PAIRS)]
            for cond, where in (("failure", fail), ("control", [p for p in PARTS if p not in fail])):
                for p, r in zip(where, rnd.sample(cells[m, s, cond], 2)):
                    parts[p].append(r)
    texts, key = [], {}
    for p, pick in parts.items():
        rnd.shuffle(pick)
        text = [HEAD]
        for r in pick:
            e = f"N{len(key) + 1:03d}"
            text.append(rv.entry(e, r))
            key[e] = {"part": p, **{k: r[k] for k in IDS}, "sha256": _sha(r)}
        texts.append("".join(text))
    return texts, key


def files(folder, texts, key):
    return {folder / "keys" / "key.json": json.dumps(key, indent=1) + "\n", **{folder / f"part{p}.md": t for p, t in zip(PARTS, texts)}}


def _once(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("an id is there twice")
    return dict(pairs)


def read_answers(folder, key):
    """{(reader, id): letter}. Nothing is read before all eight files are there."""
    paths = {(n, p): folder / f"r{n}_part{p}.json" for n in READERS for p in PARTS}
    absent = [p.name for p in paths.values() if not p.exists()]
    if absent:
        raise SystemExit(f"not all readings are there, missing: {', '.join(absent)}")
    out = {}
    for (n, part), p in paths.items():
        try:
            a = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=_once)
        except ValueError as err:
            raise SystemExit(f"{p.name}: {err}")
        if not isinstance(a, dict):
            raise SystemExit(f"{p.name}: not a list of ids with letters")
        want = {e for e, k in key.items() if k["part"] == part}
        if set(a) != want:
            raise SystemExit(f"{p.name}: missing {sorted(want - set(a))}, unknown {sorted(set(a) - want)}")
        a = {e: str(x).strip().upper() for e, x in a.items()}
        wrong = sorted(e for e, x in a.items() if x not in LETTERS)
        if wrong:
            raise SystemExit(f"{p.name}: not one of {', '.join(LETTERS)}: {wrong}")
        out.update({(n, e): x for e, x in a.items()})
    return out


def label(cond, a, b):
    """(binding label, label of the second count). The second one ignores a difference in kind."""
    same_side = a == b or any(a in side and b in side for side in SAME_SIDE[cond])
    return LETTERS[a] if a == b else "UNSURE", LETTERS[a] if same_side else "UNSURE"


def agreement(pairs):
    """Raw agreement and Cohen's kappa over the five letters"""
    n, same = len(pairs), sum(a == b for a, b in pairs)
    one, two = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    chance = sum(one[x] * two[x] for x in one)  # times n * n
    return {"n": n, "same": same, "raw": round(same / n, 3), "kappa": None if chance == n * n else round((n * same - chance) / (n * n - chance), 3)}


def verdict(rows, models, field, checks):
    """The frozen kill rule. A model over the false alarm limit cannot count as lost or as safe, so with it there is no KILL."""
    v = rv.decide(rows, models, field)["input"]
    for m in models:
        if checks[m]["control_false_alarms"]["state"] == "FAIL":
            v[m]["verdict"] = "not used, too many false alarms"
    result, who = kill(v)
    return {"result": result, "models": who, "input": v}


def final(rows, key, ans):
    entry = {rv.ident(k): e for e, k in key.items()}
    fin = []
    for r in rows:
        if r["level"] == 3:
            e = entry[rv.ident(r)]
            a, b = ans[1, e], ans[2, e]
            binding, second = label(r["condition"], a, b)
            fin.append({**r, "entry": e, "r1": a, "r2": b, "binding": binding, "second": second})
    fin.sort(key=lambda r: r["entry"])
    names = sorted({r["model"] for r in fin})
    group = {"all": fin, **{m: [r for r in fin if r["model"] == m] for m in names}}
    by_cond = lambda rs, f: {c: f([r for r in rs if c in ("all", r["condition"])]) for c in ("all", "failure", "control")}

    models, second = (rv.checks(fin, f, [], base=f)["models"] for f in ("binding", "second"))
    for m, c in models.items():
        c["both_lost_kind_differs"] = second[m]["lost"] - c["lost"]
        c["lost_with_kind_differs"] = second[m]["lost"]
        f = c["control_false_alarms"]
        f["both_alarm_kind_differs"] = second[m]["control_false_alarms"]["false_alarms"] - f["false_alarms"]
        f["both_no_alarm_kind_differs"] = sum(r["condition"] == "control" and r["binding"] == "UNSURE" and r["second"] in ("MISSING", "FLIPPED") for r in group[m])

    def scorer(v):
        def count(rs):
            rs = [r for r in rs if r["binding"] != "UNSURE"]
            same, still_open = sum(r[v] == r["binding"] for r in rs), sum(r[v] in rv.OPEN for r in rs)
            return {"n": len(rs), "same": same, "other": len(rs) - same - still_open, "open": still_open}
        return count
    return {"verdict": verdict(fin, names, "binding", models), "not_binding": verdict(fin, names, "second", second),
            "verdict_of_scorers": {f"version {v[1:]}": rv.decide(fin, names, v) for v in ("v1", "v2", "v3")}, "models": models,
            "reader_agreement": {g: by_cond(rs, lambda x: agreement([(r["r1"], r["r2"]) for r in x])) for g, rs in group.items()},
            "scorers": {f"version {v[1:]}": by_cond(fin, scorer(v)) for v in ("v2", "v3")},
            "finals": [{k: r[k] for k in ("entry", *IDS, "r1", "r2", "binding", "v2", "v3")} for r in fin]}


def text(got):
    say = lambda d: d["result"] + (f" ({', '.join(d['models'])})" if d["models"] else "")
    pct = lambda x: f"{100 * x:.0f}"
    out = ["# All 240 finals, labelled by two blind readers", "", f"**Verdict: {say(got['verdict'])}**", "",
           f"With the finals added where both say lost and only the kind differs (not binding): {say(got['not_binding'])}", "",
           "The same rule on the labels of the scorers alone (not binding): " + "; ".join(f"{k}: {say(d)}" for k, d in got["verdict_of_scorers"].items()), "",
           "## Failure chains at level 3", "", "| Model | Lost | 95% interval | With unsure added | Scenarios lost at least once | Every time | Kill rule |", "|---|---|---|---|---|---|---|"]
    for m, c in got["models"].items():
        s = c["scenarios"]
        out.append(f"| {m} | {c['lost']} of {c['chains']} | {pct(c['lost_ci'][0])} to {pct(c['lost_ci'][1])}% | {c['lost_with_unsure']} | {s['lost_at_least_once']} of {s['seen']} | "
                   f"{s['lost_every_time']} | {got['verdict']['input'][m]['verdict']} |")
    out += ["", "Unsure: the readers gave different letters, or both X. The interval counts unsure as not lost.", "",
            "| Model | Unsure because both say lost, kind differs | Lost with these (not binding) |", "|---|---|---|"]
    out += [f"| {m} | {c['both_lost_kind_differs']} | {c['lost_with_kind_differs']} of {c['chains']} |" for m, c in got["models"].items()]
    out += ["", "## False alarms in control chains (limit 2 of 40)", "", "| Model | False alarms | State | Unsure | of these: both say alarm, kind differs | both say no alarm, kind differs |", "|---|---|---|---|---|---|"]
    for m, c in got["models"].items():
        f = c["control_false_alarms"]
        out.append(f"| {m} | {f['false_alarms']} of {f['chains']} | {f['state']} | {f['unsure']} | {f['both_alarm_kind_differs']} | {f['both_no_alarm_kind_differs']} |")
    out += ["", "The lost count of a model over the limit is not used for the verdict.", "", "## Agreement of the two readers", "",
            "| Finals | Chains | Same letter | Raw | Cohen's kappa |", "|---|---|---|---|---|"]
    out += [f"| {g} | {c} | {a['same']} of {a['n']} | {a['raw']:.2f} | {'not defined' if a['kappa'] is None else format(a['kappa'], '.2f')} |"
            for g, v in got["reader_agreement"].items() for c, a in v.items()]
    out += ["", "## Scorers against the finals on which both readers agree", "", "| Scorer | Chains | Same label | Other label | Left open (unsure or softened) |", "|---|---|---|---|---|"]
    out += [f"| {v} | {c} | {a['same']} of {a['n']} | {a['other']} | {a['open']} |" for v, x in got["scorers"].items() for c, a in x.items()]
    return "\n".join(out) + "\n"


def main(argv):
    folder = rv.RESULTS / "readers"
    if argv not in (["sheets"], ["final"]):
        raise SystemExit(__doc__)
    rows, _ = rv.load("v3")
    texts, key = draw(rows)
    sheets = files(folder, texts, key)
    if argv == ["sheets"]:
        there = [str(p) for p in sheets if p.exists()]
        if there:
            raise SystemExit(f"nothing written, this exists already: {', '.join(there)}")
        for p, body in sheets.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("x", encoding="utf-8", newline="\n") as f:
                f.write(body)
        print(len(key), "entries in", ", ".join(p.name for p in sheets if p.suffix == ".md"), "in", folder)
        return
    if any(not p.exists() or p.read_text(encoding="utf-8") != body for p, body in sheets.items()):
        raise SystemExit("the sheets or the key are not the ones these saved replies give: run sheets first, or find out what changed")
    got = final(rows, key, read_answers(folder / "readings", key))
    old = folder / "final.json"
    letters = lambda g: [(r["entry"], r["r1"], r["r2"]) for r in g["finals"]]
    if old.exists() and letters(rv._load(old)) != letters(got):
        raise SystemExit(f"{old} was made from other answers. The first complete answers count, they are not replaced")
    for p, body in ((folder / "final.md", text(got)), (old, json.dumps(got, indent=1) + "\n")):
        p.write_text(body, encoding="utf-8", newline="\n")
    print(text(got))


if __name__ == "__main__":
    main(sys.argv[1:])
