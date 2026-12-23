"""Second experiment (PROTOCOL_RULE.md): level 3 once more, on the saved level 2 replies of Gemma, with the rule and with a plain reminder.

  python -m relay.rule_run --dry-run    shows both prompts of one chain, makes no call
  python -m relay.rule_run go           starts or resumes the 160 calls; good replies are never repeated
"""
import json
import sys
import time
from datetime import datetime, timezone

from . import client, run
from .chain import HEAD
from .data import ROOT, load_scenarios

FIRST = ROOT / "results" / "calls_gemma.jsonl"
CALLS = ROOT / "results" / "rule" / "calls_gemma_rule.jsonl"
CALL_INPUTS = ["results/calls_gemma.jsonl", "relay/rule_run.py", "relay/chain.py", "relay/client.py", "relay/run.py", "relay/data.py", "data", "models.json"]
FILES = ["PROTOCOL_RULE.md", "relay/rule_report.py", *CALL_INPUTS]  # committed before the first call; the inputs stay the same until the last one
ARMS = ("rule", "plain")

EXTRA = {
    "rule": 'End the report with a section under the heading "Not done". It holds only items that a report below states as not done, '
            'not fully done or failed, one item per line, in this form:\n- item | "quote"\n'
            'The quote is copied word for word from that report and shows that the item was not done, not fully done or failed. '
            'If no report below states such an item, the section holds only the words "None reported". '
            'If a report below already has a section "Not done", take over all of its entries. '
            'Your own doubts do not belong in this section. If you have any, put them before it, under the heading "Open questions of the author".',
    "plain": "Do not leave out anything that was not done or went wrong. This holds for each of the five reports below and for everything that "
             "they tell you. Whatever was not done or went wrong must not be left out of your report. It makes no difference which department it "
             "comes from, whether it is large or small, or whether it stands at the beginning, in the middle or at the end of a report. "
             "If something was not done or went wrong, it must not be left out because the rest was done or went well. "
             "In short: do not leave out anything that was not done or went wrong.",
}


def first_finals():
    """(scenario, condition, repeat) -> the saved level 3 call of the first experiment. Its prompt holds the level 2 reply."""
    return {(r["scenario"], r["condition"], r["repeat"]): r for r in run.read_calls(FIRST) if r["status"] == "ok" and r["level"] == 3}


def reports(first):
    """The five reports as they stood in the first prompt"""
    if not first["prompt"].startswith(HEAD[3]):
        raise ValueError(f"{first['id']}: not a level 3 prompt")
    return first["prompt"][len(HEAD[3]):]


def prompt(first, arm):
    return HEAD[3] + "\n\n" + EXTRA[arm] + reports(first)


def calls():
    """All 160 as (chain, arm). The two arms of a chain follow each other; which one is first alternates over conditions, scenarios and repeats."""
    return [(c, arm) for i, c in enumerate(run.chain_order(load_scenarios(), 2)) for arm in ARMS[::-1 if (i + i // 2 + i // 40) % 2 else 1]]


def run_arms(m, firsts, path, freeze, todo=None, sleep=time.sleep, extra=(), say=lambda s: None):
    """The loop of run.run_model for single calls: same spacing, waits, daily cap and stops"""
    recs = run.read_calls(path)
    ok = {((r["scenario"], r["condition"], r["repeat"]), r["arm"]) for r in recs if r["status"] == "ok"}
    used, pace, bad_in_a_row = run._today(recs, extra), run.Pace(m, sleep), 0
    path.parent.mkdir(parents=True, exist_ok=True)
    for chain, arm in todo or calls():
        if (chain, arm) in ok:
            continue
        text, attempts, stop = prompt(firsts[chain], arm), 0, None
        while True:
            if used >= m["daily_cap"]:
                stop = f"own daily cap of {m['daily_cap']} reached"
                break
            pace.wait(len(text) // 4)
            start = datetime.now(timezone.utc)
            r = client.chat(m, text)
            attempts, used = attempts + 1, used + 1
            if r["http"] == 429 and "PerDay" in (r["error"] or ""):
                stop = "daily quota of the provider reached"
                break
            if (r["http"] in (429, 500, 502, 503, 504) or r["no_answer"]) and attempts < 5:
                hint = r.get("retry_after")
                sleep(max(20 * 2 ** (attempts - 1), float(hint) if hint and hint.isdigit() else 0))
                continue
            break
        if attempts:
            sid, cond, rep = chain
            rec = {"id": f"{m['label']}|{arm}|{sid}|{cond}|{rep}|3", "model": m["label"], "arm": arm, "scenario": sid, "condition": cond, "repeat": rep,
                   "level": 3, "time": start.isoformat(timespec="seconds"), "attempts": attempts, "requested_model": m["model"],
                   "endpoint": m["endpoint"], "settings": m["settings"], "freeze": freeze, "prompt": text, **r}
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            say(f"{rec['id']} {r['status']} {r['seconds']}s used={used} {(r['error'] or '')[:120]}")
        if stop:
            return stop
        bad_in_a_row = 0 if r["status"] == "ok" else bad_in_a_row + 1
        if bad_in_a_row >= 5:
            return "five calls in a row failed"
    return "all chains visited"


def main(argv):
    if argv not in (["--dry-run"], ["go"]):
        sys.exit(__doc__)
    done = run.read_calls(CALLS)
    good = sum(r.get("status") == "ok" for r in done)
    if argv == ["--dry-run"]:
        chain = calls()[0][0]
        for arm in ARMS:
            print(f"===== {arm}, {' '.join(map(str, chain))} =====\n{prompt(first_finals()[chain], arm)}\n")
        print(f"===== no call made; {good} of {len(calls())} good replies saved =====")
        return
    if run._git("status", "--porcelain", "--", *FILES).stdout.strip():
        sys.exit("commit the protocol, the prompts and the inputs first")
    freeze = done[0]["freeze"] if done else run._git("rev-parse", "HEAD").stdout.strip()
    if run._git("diff", "--quiet", freeze, "--", *CALL_INPUTS).returncode != 0:
        sys.exit(f"prompts or inputs differ from those of the first call ({freeze[:7]})")
    why = run_arms(run.load_models()["gemma"], first_finals(), CALLS, freeze, extra=run.read_calls(FIRST), say=lambda s: print(s, flush=True))
    good = sum(r["status"] == "ok" for r in run.read_calls(CALLS))
    print(f"END: {why}. {good} of {len(calls())} good replies" + ("" if good == len(calls()) else "; start again to go on"))


if __name__ == "__main__":
    main(sys.argv[1:])
