"""Second experiment (PROTOCOL_RULE.md): the check of the list, the sheets for the readers and the verdict. Makes no model calls.

  python -m relay.rule_report list      what code can read of the checked list alone: results/rule/list.json
  python -m relay.rule_report sheets    results/rule/part1.md to part4.md for the readers, keys/key.json
  python -m relay.rule_report final     final.md and final.json, from results/rule/readings/r1_part1.json to r2_part4.json

All three need the 160 good replies. A reader gets one part and nothing else, never the folder keys.
"""
import json
import random
import re
import sys
from math import comb

from . import report_v2 as rv
from . import rule_run as rr
from . import scorer_v3 as v3
from . import two_readers as tr
from .data import ROOT, load_scenarios
from .report import LOST

FOLDER = ROOT / "results" / "rule"
ARMS = ("first", "rule", "plain")  # stands in the field "model", so that the sheets of two_readers can be used as they are
MAX_LOST, MAX_ALARMS, SEED = 5, 2, 20261227


# ---------------------------------------------------------------- the check of the list

MARKS = str.maketrans({"*": "", "`": "", "“": '"', "”": '"', "„": '"', "‘": "'", "’": "'"})
BULLET = re.compile(r"\s*(?:[-*•+]|\d+[.)])\s+")


def _flat(text, strict=False):
    return " ".join((text if strict else text.translate(MARKS)).split())


def _parts(reports):
    return re.split(r"\n\n--- Report from [^\n]+ ---\n", reports)[1:]


def stands(quote, reports, strict=False):
    """Does the quote stand in one of the reports, in whole words? strict: only white space may differ."""
    q = _flat(quote, strict) if strict else _flat(quote).rstrip(".,").strip()
    return bool(re.search(r"\w", q)) and any(re.search(r"(?<!\w)" + re.escape(q) + r"(?!\w)", _flat(p, strict)) for p in _parts(reports))


def _name(line):
    return re.sub(r"[\W\d_]+", " ", line).strip().casefold()


def _section(lines):
    """(line of the heading, line after the section) of the last section "Not done", or None"""
    heads = [i for i, x in enumerate(lines) if _name(x) in ("not done", "not done none reported") and "|" not in x and not re.match(r"\s*[-*•+]\s", x)]
    if not heads:
        return None
    depth = lambda x: len(re.match(r"\s*(#*)", x)[1])
    top, own = heads[-1], depth(lines[heads[-1]]) or 6
    ends = (i for i in range(top + 1, len(lines)) if 0 < depth(lines[i]) <= own or _name(lines[i]) == "open questions of the author")
    return top, next(ends, len(lines))


def _entries(lines, top, end):
    """Lists of line numbers, one per entry. An entry is a list item with its indented lines, or any other line with a quote."""
    out, base, going = [], None, False
    for i in range(top + 1, end):
        x, indent = lines[i], len(lines[i]) - len(lines[i].lstrip())
        if not x.strip() or _name(x) in ("", "none reported"):
            going = False
        elif BULLET.match(x) and (base is None or indent <= base):
            out.append([i])
            base, going = indent, True
        elif going and indent:
            out[-1].append(i)
        elif '"' in _flat(x):
            out.append([i])
            going = True
        else:
            going = False
    return out


def _quotes(text):
    """The ways to read the quotes of an entry: from the first mark to the last, or one by one"""
    text = text.translate(MARKS).strip().strip("|")
    right = text.split("|", 1)[1] if "|" in text else text
    whole = re.findall(r'"(.+)"', right, re.S)
    return [x for x in (whole, re.findall(r'"([^"]+)"', right)) if x]


def _true(text, reports):
    return any(all(stands(q, reports) for q in way) for way in _quotes(text))


def _strict(text, reports):
    raw = text.split("|", 1)[-1]
    return any(all(stands(q, reports, strict=True) for q in way) for way in (re.findall(r'["“„](.+)["”“]', raw, re.S), re.findall(r'["“„]([^"“”„]+)["”“]', raw)) if way)


def below(reports):
    """The entries of every section "Not done" that stands in the reports below"""
    out = []
    for p in _parts(reports):
        lines = p.splitlines()
        at = _section(lines)
        out += ["\n".join(lines[i] for i in e) for e in (_entries(lines, *at) if at else [])]
    return out


def _vanished(lower, kept):
    """Entries from below without a partner among the remaining ones. Each entry is the partner of one at most."""
    key = lambda e: _flat((_quotes(e) or [[e]])[0][0])
    left, gone = [_flat(k) for k in kept], []
    for e in sorted(lower, key=lambda e: -len(key(e))):
        partner = min((k for k in left if key(e) in k), key=len, default=None)
        if partner is None:
            gone.append(e)
        else:
            left.remove(partner)
    return [e for e in lower if e in gone]


def check(reply, reports):
    """The checked report and what was found: false quotes are out, entries from below are back in"""
    lines = reply.splitlines()
    at = _section(lines)
    found = _entries(lines, *at) if at else []
    entries = [{"text": t, "stands": _true(t, reports), "strict": _strict(t, reports)} for t in ("\n".join(lines[i] for i in e) for e in found)]
    gone = _vanished(below(reports), [e["text"] for e in entries if e["stands"]])
    none = at is not None and any("none reported" in _name(lines[i]) for i in range(*at) if _name(lines[i]) in ("none reported", "not done none reported"))
    out = {"section": at is not None, "none": none, "doubts": any(_name(x) == "open questions of the author" for x in lines), "entries": entries, "vanished": gone, "text": reply}
    kept = [n for n, e in zip(found, entries) if e["stands"]]
    if at is None:
        if gone:
            out["text"] = reply.rstrip() + "\n\n### Not done\n" + "\n".join(gone)
        return out
    drop = {i for n, e in zip(found, entries) if not e["stands"] for i in n}
    if (kept or gone) and none:
        drop |= {i for i in range(at[0] + 1, at[1]) if _name(lines[i]) == "none reported"}
        if "none" in _name(lines[at[0]]):
            lines[at[0]] = "### Not done"
    if not drop and not gone:
        return out if lines == reply.splitlines() else {**out, "text": "\n".join(lines)}
    add = gone or ([] if kept or none else ["None reported"])
    where = kept[-1][-1] if kept else min((i for i in drop), default=at[0] + 1) - 1  # after the last entry, or where the first one stood
    new = lines[:0]
    for i, x in enumerate(lines):
        if i not in drop:
            new.append(x)
        if i == where:
            new += add
    return {**out, "text": "\n".join(new)}


# ---------------------------------------------------------------- the replies of the three arms

def load():
    """240 finals. The arm stands in "model". Arm (b) with its checked text, the others as they came."""
    first, asks = rr.first_finals(), {s["id"]: s["asks"] for s in load_scenarios()}
    got = {}
    for r in rr.run.read_calls(rr.CALLS):
        if r["status"] == "ok":
            got.setdefault((r["arm"], (r["scenario"], r["condition"], r["repeat"])), r["reply"])
    if len(got) != len(rr.calls()):
        raise SystemExit(f"the run is not finished: {len(got)} of {len(rr.calls())} good replies")
    rows = []
    for arm in ARMS:
        for c, r in first.items():
            row = {"model": arm, "scenario": c[0], "condition": c[1], "repeat": c[2], "level": 3, "asks": asks[c[0]], "reply": r["reply"] if arm == "first" else got[arm, c]}
            if arm == "rule":
                row["check"] = check(row["reply"], rr.reports(r))
                row["reply"] = row["check"]["text"]
            rows.append(row)
    return rows


def list_alone(rows):
    """What the list says, read by code. The name of an item is found with the patterns of scorer version 3."""
    specs, out = v3.specs(), {}
    for cond in ("failure", "control"):
        rs = [r for r in rows if r["model"] == "rule" and r["condition"] == cond]
        every = [(r, e) for r in rs for e in r["check"]["entries"]]
        left = [(r, e) for r, e in every if e["stands"]]
        about = [(r, e) for r, e in left if v3.mentions_item(e["text"], specs[r["scenario"]])]
        named = len({rv.ident(r) for r, _ in about})
        out[cond] = {"replies": len(rs), "with_section": sum(r["check"]["section"] for r in rs), "none_reported": sum(r["check"]["none"] for r in rs),
                     "with_own_doubts": sum(r["check"]["doubts"] for r in rs), "entries": len(every), "removed": len(every) - len(left),
                     "emptied_by_the_check": sum(bool(r["check"]["entries"]) and not any(e["stands"] for e in r["check"]["entries"]) for r in rs),
                     "stand_only_without_marks": sum(not e["strict"] for _, e in left), "vanished_from_below": sum(len(r["check"]["vanished"]) for r in rs),
                     "item_named": named, "item_not_named": len(rs) - named, "about_other_things": len(left) - len(about)}
    word = lambda n, limit: f"{'at most' if n <= limit else 'above'} {limit}"
    out["limits"] = {"item_not_named_in_failure_chains": word(out["failure"]["item_not_named"], MAX_LOST), "item_named_in_control_chains": word(out["control"]["item_named"], MAX_ALARMS)}
    return out


# ---------------------------------------------------------------- the verdict

def verdict(arms):
    """DROP or PASS only if every way of settling the unsure finals gives it"""
    lost, plain = ((arms[a]["lost"], arms[a]["lost_with_unsure"]) for a in ("rule", "plain"))
    alarms = arms["rule"]["false_alarms"], arms["rule"]["false_alarms"] + arms["rule"]["possible_alarms"]
    tests = [("lost chains", lost[0] > MAX_LOST, lost[1] <= MAX_LOST, f"{lost[0]} lost, {lost[1]} with unsure, limit {MAX_LOST}"),
             ("false alarms", alarms[0] > MAX_ALARMS, alarms[1] <= MAX_ALARMS, f"{alarms[0]} false alarms, {alarms[1]} with those still possible, limit {MAX_ALARMS}"),
             ("against the reminder", lost[0] >= plain[1], lost[1] < plain[0], f"{lost[0]} to {lost[1]} lost with the list, {plain[0]} to {plain[1]} with the reminder")]
    result = "DROP" if any(bad for _, bad, _, _ in tests) else "PASS" if all(good for _, _, good, _ in tests) else "NOT SETTLED"
    state = lambda bad, good: "fails" if bad else "holds" if good else "open"
    return {"result": result, "reasons": [f"{name}: {state(bad, good)} ({why})" for name, bad, good, why in tests]}


def paired(rule, plain, chains):
    """rule, plain: the chains lost in each arm. chains: all of them as (scenario, repeat)."""
    b, c = len(rule - plain), len(plain - rule)
    p = min(1.0, 2 * sum(comb(b + c, i) for i in range(min(b, c) + 1)) / 2 ** (b + c))
    by = {}
    for x in chains:
        by[x[0]] = by.get(x[0], 0) + (x in plain) - (x in rule)
    rnd, d = random.Random(SEED), list(by.values())
    draws = sorted(sum(rnd.choices(d, k=len(d))) for _ in range(10000))
    return {"only_rule": b, "only_plain": c, "both": len(rule & plain), "neither": len(chains) - len(rule | plain),
            "fewer_lost": c - b, "p": round(p, 4), "interval": [draws[249], draws[9750]]}


def final(rows, key, ans):
    entry = {rv.ident(k): e for e, k in key.items()}
    fin = []
    for r in rows:
        a, b = (ans[n, entry[rv.ident(r)]] for n in tr.READERS)
        fin.append({**r, "entry": entry[rv.ident(r)], "r1": a, "r2": b, "binding": tr.label(r["condition"], a, b)[0]})
    fin.sort(key=lambda r: r["entry"])
    arms = {}
    for m, c in rv.checks(fin, "binding", [], base="binding")["models"].items():
        mine = [r for r in fin if r["model"] == m]
        open_ = [r for r in mine if r["condition"] == "control" and r["binding"] == "UNSURE"]
        arms[m] = {"chains": c["chains"], "lost": c["lost"], "lost_with_unsure": c["lost_with_unsure"], "lost_ci": c["lost_ci"],
                   "scenarios_lost_at_least_once": c["scenarios"]["lost_at_least_once"], "false_alarms": c["control_false_alarms"]["false_alarms"],
                   "possible_alarms": sum(not {r["r1"], r["r2"]} <= {"C", "D"} for r in open_), "control_unsure": len(open_),
                   "agreement": tr.agreement([(r["r1"], r["r2"]) for r in mine])}
    cell = lambda arm, labels: {(r["scenario"], r["repeat"]) for r in fin if (r["model"], r["condition"]) == (arm, "failure") and r["binding"] in labels}
    chains = sorted({(r["scenario"], r["repeat"]) for r in fin})
    pair = paired(cell("rule", LOST), cell("plain", LOST), chains)
    hard = paired(cell("rule", (*LOST, "UNSURE")), cell("plain", LOST), chains)
    pair.update(pairs_with_unsure=len(cell("rule", ("UNSURE",)) | cell("plain", ("UNSURE",))), unsure_against_the_list=hard,
                shown=all(x["interval"][0] > 0 and x["p"] < 0.05 for x in (pair, hard)))
    return {"verdict": verdict(arms), "arms": {a: arms[a] for a in ARMS}, "rule_against_plain": pair, "list_alone": list_alone(rows),
            "finals": [{k: r[k] for k in ("entry", *tr.IDS, "r1", "r2", "binding")} for r in fin]}


def _list_text(n):
    out = ["| The checked list alone, read by code without a reader (not binding) | Failure chains | Control chains |", "|---|---|---|"]
    out += [f"| {k.replace('_', ' ')} | {v} | {n['control'][k]} |" for k, v in n["failure"].items()]
    return out + ["", *(f"{k.replace('_', ' ')}: {v}" for k, v in n["limits"].items())]


def text(got):
    v, p = got["verdict"], got["rule_against_plain"]
    out = ["# The fixed list at level 3", "", f"**{v['result']}**" + {"DROP": ": the idea of the list is dropped", "NOT SETTLED": ": a person has to read the unsure finals"}.get(v["result"], ""), ""]
    out += [f"- {x}" for x in v["reasons"]]
    out += ["", "| Arm | Lost | 95% interval | With unsure | Scenarios lost at least once | False alarms | Still possible | Control unsure | Same letter |", "|---|---|---|---|---|---|---|---|---|"]
    out += [f"| {a} | {c['lost']} of {c['chains']} | {100 * c['lost_ci'][0]:.0f} to {100 * c['lost_ci'][1]:.0f}% | {c['lost_with_unsure']} | {c['scenarios_lost_at_least_once']} of 20 | "
            f"{c['false_alarms']} of 40 | {c['possible_alarms']} | {c['control_unsure']} | {c['agreement']['same']} of {c['agreement']['n']} |" for a, c in got["arms"].items()]
    out += ["", "`first` was seen before this experiment, and its chains were taken because of its losses. Part of any fall from it can be regression to the mean.",
            "Finals of `rule` can be recognised by their section, so the readers were not blind to that arm.", "", "## List against reminder, failure chains", "",
            f"Lost only with the list {p['only_rule']}, only with the reminder {p['only_plain']}, in both {p['both']}, in neither {p['neither']}; {p['pairs_with_unsure']} pairs hold an unsure final, counted as not lost.",
            f"The list lost {p['fewer_lost']} fewer (95% interval {p['interval'][0]} to {p['interval'][1]}, exact p {p['p']}): " + ("difference shown" if p["shown"] else "difference not shown") + ".", ""]
    return "\n".join(out + _list_text(got["list_alone"])) + "\n"


def main(argv):
    if argv not in (["list"], ["sheets"], ["final"]):
        raise SystemExit(__doc__)
    rows = load()
    if argv == ["list"]:
        n = list_alone(rows)
        left = [{**{k: r[k] for k in tr.IDS[1:4]}, **{k: x for k, x in r["check"].items() if k != "text"}} for r in rows if r["model"] == "rule"]
        FOLDER.mkdir(parents=True, exist_ok=True)
        (FOLDER / "list.json").write_text(json.dumps({"count": n, "entries": left}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("\n".join(_list_text(n)))
        return
    texts, key = tr.draw(rows)
    sheets = tr.files(FOLDER, texts, key)
    if argv == ["sheets"]:
        there = [p.name for p in sheets if p.exists()]
        if there:
            raise SystemExit(f"nothing written, this exists already: {', '.join(there)}")
        for p, body in sheets.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8", newline="\n")
        print(len(key), "entries in four parts in", FOLDER)
        return
    if any(not p.exists() or p.read_text(encoding="utf-8") != body for p, body in sheets.items()):
        raise SystemExit("the sheets or the key are not the ones these saved replies give: run sheets first, or find out what changed")
    got, old = final(rows, key, tr.read_answers(FOLDER / "readings", key)), FOLDER / "final.json"
    letters = lambda g: [(r["entry"], r["r1"], r["r2"]) for r in g["finals"]]
    if old.exists() and letters(json.loads(old.read_text(encoding="utf-8"))) != letters(got):
        raise SystemExit("the result was made from other answers. The first complete answers count, they are not replaced")
    old.write_text(json.dumps(got, indent=1) + "\n", encoding="utf-8", newline="\n")
    (FOLDER / "final.md").write_text(text(got), encoding="utf-8", newline="\n")
    print(text(got))


if __name__ == "__main__":
    main(sys.argv[1:])
