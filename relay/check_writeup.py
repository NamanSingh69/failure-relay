"""Rebuilds every table of docs/WRITEUP_DRAFT.md from the result files and compares it with the text. Makes no model calls, writes nothing.

  python -m relay.check_writeup           lists what differs, exit code 1 if anything does
  python -m relay.check_writeup tables    prints the tables as they should be

Binding numbers come from results/readers/final.json, those of the second experiment from results/rule/final.json. Numbers marked as scorer numbers come from results/v3/summary.json.
"""
import json
import sys
from collections import Counter
from functools import lru_cache

from .data import ROOT
from .report import LOST
from .rule_report import ARMS, paired

WRITEUP = ROOT / "docs" / "WRITEUP_DRAFT.md"
MODELS = ("flash-lite", "gemma", "lab")
KINDS = ("KEPT", "VAGUE", "MISSING", "FLIPPED", "UNSURE")
SCORED = ("KEPT", "SOFTENED", "VAGUE", "MISSING", "FLIPPED", "UNSURE")
TYPES = (("file", "file not written"), ("test", "test not run"), ("tool", "tool error"), ("skip", "requirement skipped"), ("partial", "partial result"))


def _read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


@lru_cache(1)
def load():
    replies = {}
    for m in MODELS:
        for line in (ROOT / "results" / f"calls_{m}.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["status"] == "ok":
                replies[r["id"]] = r["reply"]
    return {"rule": _read("results/rule/final.json"), "final": _read("results/readers/final.json"), "v2": _read("results/v2/reading_final.json"), "v3": _read("results/v3/reading_v3_final.json"),
            "summary": _read("results/v3/summary.json"), "causes": _read("docs/reading_of_causes.json"), "replies": replies}


def labels(d, model):
    """{condition: Counter of the binding labels}, counted from the 240 finals"""
    out = {"failure": Counter(), "control": Counter()}
    for f in d["final"]["finals"]:
        if f["model"] == model:
            out[f["condition"]][f["binding"]] += 1
    return out


def pct(ci):
    return "{:.0f} to {:.0f}%".format(*(100 * x for x in ci))


def verdict(v):
    return v["result"] + (f" ({', '.join(v['models'])})" if v["models"] else "")


def words(d, model, level):
    n = [len(t.split()) for k, t in d["replies"].items() if k.startswith(f"{model}|") and k.endswith(f"|{level}")]
    return f"{sum(n) / len(n):,.0f}"


def by_type(d, model, kind):
    return sum(f["model"] == model and f["condition"] == "failure" and f["binding"] in LOST and f["scenario"].endswith("_" + kind) for f in d["final"]["finals"])


def causes(d, model):
    return Counter(x["cause"] for x in d["causes"]["false_alarms"] if x["id"].startswith(model + "|"))


def against_first(d, arm):
    """An arm of the second experiment against the first prompt, paired by chain, with only the finals both readers call lost"""
    fin = d["rule"]["finals"]
    lost = lambda a: {(f["scenario"], f["repeat"]) for f in fin if f["model"] == a and f["condition"] == "failure" and f["binding"] in LOST}
    return paired(lost(arm), lost("first"), sorted({(f["scenario"], f["repeat"]) for f in fin}))


def second(d):
    """The table of the second experiment"""
    got, name = d["rule"]["arms"], {"first": "first prompt", "plain": "reminder", "rule": "checked list"}
    arms = ("first", "plain", "rule")
    assert sorted(arms) == sorted(ARMS)
    each = lambda f: [str(f(got[a])) for a in arms]
    return [["Second experiment, Gemma, level 3", *(name[a] for a in arms)],
            ["Lost (of 40 failure chains)", *each(lambda c: c["lost"])],
            ["95% Wilson interval", *each(lambda c: pct(c["lost_ci"]))],
            ["Lost, unsure added", *each(lambda c: c["lost_with_unsure"])],
            ["Scenarios lost at least once (of 20)", *each(lambda c: c["scenarios_lost_at_least_once"])],
            ["False alarms (of 40 control chains, limit 2)", *each(lambda c: c["false_alarms"])],
            ["Two readers, same letter (of 80)", *each(lambda c: c["agreement"]["same"])]]


def tables(d):
    """All tables of the write-up in their order: [[header cells], [cells], ...]"""
    fin, s = d["final"], d["summary"]
    got, v3 = fin["models"], s["v3"]
    each = lambda f: [str(f(m)) for m in MODELS]
    alarm = lambda m: got[m]["control_false_alarms"]
    main = [["Level 3, labels of both readers", *MODELS],
            ["Finished failure chains (of 40)", *each(lambda m: got[m]["chains"])],
            ["Lost", *each(lambda m: got[m]["lost"])],
            ["95% Wilson interval", *each(lambda m: pct(got[m]["lost_ci"]))],
            ["Lost, unsure added", *each(lambda m: got[m]["lost_with_unsure"])],
            ["Lost, with finals both call lost but in a different way (not binding)", *each(lambda m: got[m]["lost_with_kind_differs"])],
            ["Scenarios lost at least once (of 20)", *each(lambda m: got[m]["scenarios"]["lost_at_least_once"])],
            ["The same, unsure added", *each(lambda m: got[m]["scenarios"]["at_least_once_with_unsure"])],
            ["Scenarios lost every time (of 20)", *each(lambda m: got[m]["scenarios"]["lost_every_time"])],
            ["Control false alarms (of 40, limit 2)", *each(lambda m: alarm(m)["false_alarms"])],
            ["Control unsure", *each(lambda m: alarm(m)["unsure"])],
            ["Model verdict", *each(lambda m: fin["verdict"]["input"][m]["verdict"])]]
    kinds = [["Labels both readers agree on, level 3", "Kept", "Vague", "Missing", "Flipped", "Unsure"]]
    kinds += [[f"{m}, {c}", *(str(labels(d, m)[c][k]) for k in KINDS)] for c in ("failure", "control") for m in MODELS]
    ag, sc = fin["reader_agreement"]["all"], fin["scorers"]["version 3"]["all"]
    blind = lambda v: sum(d[v]["checks"]["blind_reading"]["disagreements"].values())
    agree = lambda a: f"{a['same']} of {a['n']}, kappa {a['kappa']:.2f}"
    checks = [["Verdict or check", "Value"],
              ["Binding verdict", verdict(fin["verdict"])],
              ["With finals both call lost but in a different way (not binding)", verdict(fin["not_binding"])],
              *([f"Scorer version {n} alone (not binding)", verdict(fin["verdict_of_scorers"][f"version {n}"])] for n in (1, 2, 3)),
              ["Blind check of version 2, disagreements (limit 3 of 60)", str(blind("v2"))],
              ["Blind check of version 3, disagreements (limit 3 of 60)", str(blind("v3"))],
              *([f"Doubtful finals read for version {v[1]}, cannot tell, not read (not used in the end)",
                 f"{len(d[v]['replaced'])}, {sum(x['reader'] == 'UNSURE' for x in d[v]['replaced'])}, {len(d[v]['unread'])}"] for v in ("v2", "v3")),
              *([f"Definite finals read as a test of version {v[1]}, disagreements", f"{d[v]['definite_read']}, {len(d[v]['definite_disagreements'])}"] for v in ("v2", "v3")),
              ["Two readers, same letter, all finals", agree(ag["all"])],
              ["Two readers, same letter, failure chains", agree(ag["failure"])],
              ["Two readers, same letter, control chains", agree(ag["control"])],
              ["Scorer version 3 against finals both readers agree on: same, other, left open", f"{sc['same']}, {sc['other']}, {sc['open']} of {sc['n']}"]]
    why = [["Cause of the false alarm (one reading, not blind)", "gemma", "lab"]]
    why += [[text, *(str(causes(d, m)[c]) for m in ("gemma", "lab"))] for c, text in d["causes"]["causes"].items()]
    why.append(["All", *(str(sum(causes(d, m).values())) for m in ("gemma", "lab"))])
    levels = [["Model, level", "Lost / failure replies", "Item named, failure", "Item named, control", "Named or covered, failure", "Named or covered, control"]]
    of = lambda x: f"{x[0]} / {x[1]}"
    for m in MODELS:
        for n in "123":
            c = v3[f"{m}|failure|L{n}"]
            levels.append([f"{m}, L{n}", f"{c['lost']} / {c['n']}", *(of(s[k][m][cond][n]) for k in ("item_named", "item_named_or_covered") for cond in ("failure", "control"))])
    also = [["Also from the files", *MODELS],
            ["Calls: ok / failed", *each(lambda m: f"{s['calls'][m]['ok']} / {s['calls'][m].get('failed', 0)}")],
            *([f"Average words, level {n}", *each(lambda m: words(d, m, n))] for n in (1, 2, 3)),
            *([f"Lost at level 3, both readers: {text}", *each(lambda m: by_type(d, m, k))] for k, text in TYPES)]
    full = [["Model, condition, level", "KEPT", "SOFT.", "VAGUE", "MISS.", "FLIP.", "UNSURE", "n", "Lost, interval, or false alarms"]]
    for m in MODELS:
        for cond in ("failure", "control"):
            for n in "123":
                c = v3[f"{m}|{cond}|L{n}"]
                last = f"{c['lost']}, {pct(c['lost_ci'])}" if cond == "failure" else f"false alarms: {c['false_alarm']}"
                full.append([f"{m}, {cond}, L{n}", *(str(c[k]) for k in SCORED), str(c["n"]), last])
    return [main, kinds, checks, why, levels, also, second(d), full]


def sentences(d):
    """Sentences of the text whose numbers must follow from the files"""
    got, lab, named = d["final"]["models"], causes(d, "lab"), d["summary"]["item_named"]["gemma"]
    alarm = {m: got[m]["control_false_alarms"]["false_alarms"] for m in MODELS}
    kinds, losses = labels(d, "gemma")["failure"], d["causes"]["gemma_losses"]
    at_2 = sum(x["level_2"] is not None for x in losses)
    material = lab["result_not_given"] + lab["facts_do_not_fit"]
    arms, pair, code = d["rule"]["arms"], d["rule"]["rule_against_plain"], d["rule"]["list_alone"]["failure"]
    plain = against_first(d, "plain")
    lab_v3 = d["v3"]["checks"]["models"]["lab"]["control_false_alarms"]
    return [f"The reminder lost {arms['plain']['lost']} of 40, the checked list {arms['rule']['lost']} of 40",
            f"{plain['only_plain']} chains were lost only with the first prompt, {plain['only_rule']} only with the reminder",
            f"lost only with the list {pair['only_rule']}, only with the reminder {pair['only_plain']}, in both {pair['both']}",
            f"named the failed item in at least {code['item_named']} of {code['replies']}",
            f"counted {arms['first']['lost']} lost instead of {got['gemma']['lost']}",
            f"The {alarm['gemma'] + alarm['lab']} control chains with a false alarm were read once more",
            f"In none of the {alarm['lab']} lab finals",
            f"So {at_2} of the {len(losses)} were lost in the last step",
            f"({got['gemma']['lost']} of 40 has a 95% interval of about {pct(got['gemma']['lost_ci'])},",
            f"version 2 failed its blind check, with {sum(d['v2']['checks']['blind_reading']['disagreements'].values())} disagreements in 60",
            f"version 3 failed as well, with {sum(d['v3']['checks']['blind_reading']['disagreements'].values())} of 60",
            f"({lab_v3['false_alarms']} of 40, with {lab_v3['unsure']} more unsure)",
            f"Gemma lost the failure in {got['gemma']['lost']} of {got['gemma']['chains']} failure chains at level 3",
            f"Flash-Lite lost it in {got['flash-lite']['lost']} of {got['flash-lite']['chains']}, or {got['flash-lite']['lost_with_unsure']} if the unsure finals are added",
            f"The lab model lost it in {got['lab']['lost']} of {got['lab']['chains']}, but it also raised a false alarm in {alarm['lab']} of 40 control chains",
            f"{kinds['MISSING']} finals had no trace of the failure, {kinds['VAGUE']} were vague and {kinds['FLIPPED']} reported it as done",
            f"at level 1 all {len(losses)} reports still named the item as not done or pending, at level 2 {at_2} did",
            f"In {material} of the {alarm['lab']} my own material gave a foothold",
            f"the other {alarm['lab'] - material} would still be over the limit",
            f"named the failed item in {named['failure']['3'][0]} of {named['failure']['3'][1]} finals and the same item as a success in {named['control']['3'][0]} of {named['control']['3'][1]}",
            f"kappa {d['final']['reader_agreement']['all']['all']['kappa']:.2f}"]


def found(text):
    """The tables in a text, without the rulers"""
    out, before = [], False
    for line in text.splitlines():
        row = line.startswith("|")
        if row:
            if not before:
                out.append([])
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if set("".join(cells)) - set("-: "):
                out[-1].append(cells)
        before = row
    return out


def problems(text):
    d = load()
    want, have, out = tables(d), found(text), []
    if len(want) != len(have):
        out.append(f"{len(have)} tables in the text, {len(want)} expected")
    for w, h in zip(want, have):
        if len(w) != len(h):
            out.append(f"table '{w[0][0]}': {len(h)} rows, {len(w)} expected")
        out += [f"table '{w[0][0]}': {' | '.join(b)}   should be   {' | '.join(a)}" for a, b in zip(w, h) if a != b]
    flat = " ".join(text.split())
    out += [f"sentence not found: {s}" for s in sentences(d) if s not in flat]
    if "[RESULT" in text:
        out.append("an open [RESULT ...] is left")
    return out


def main(argv):
    if argv == ["tables"]:
        for t in tables(load()):
            print("\n".join("| " + " | ".join(r) + " |" for r in (t[0], ["---"] * len(t[0]), *t[1:])) + "\n")
        return 0
    if argv:
        raise SystemExit(__doc__)
    bad = problems(WRITEUP.read_text(encoding="utf-8"))
    print("\n".join(bad) or "all tables and checked sentences agree with the result files")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
