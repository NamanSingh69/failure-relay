"""Runs the chains. Every answer is written at once; a second start carries on where the first stopped.

  python -m relay.run freeze               record the freeze commit (once, before the first real call)
  python -m relay.run go flash-lite gemma  run these models, one thread each, one request at a time each
  python -m relay.run dry <model>          one call on the throwaway scenario (3 in all)
"""
import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import client
from .chain import build_prompt
from .data import ROOT, load_scenarios

RESULTS = ROOT / "results"
FROZEN = ["data", "relay/chain.py", "relay/data.py", "relay/scorer.py", "relay/report.py", "PROTOCOL.md"]
CALL_INPUTS = ["data", "relay/chain.py", "relay/data.py"]  # what a call depends on
PACIFIC = timezone(timedelta(hours=-8))  # Google's quota day; winter time


def chain_order(scenarios, repeats):
    return [(s["id"], c, r) for r in range(1, repeats + 1) for s in scenarios for c in ("failure", "control")]


def read_calls(path):
    if not Path(path).exists():
        return []
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def _today(recs, extra=()):
    day = datetime.now(PACIFIC).date()
    return sum(r["attempts"] for r in [*recs, *extra] if datetime.fromisoformat(r["time"]).astimezone(PACIFIC).date() == day)


class Pace:
    """At most rpm requests and tpm estimated input tokens in any 60 seconds."""

    def __init__(self, m, sleep):
        self.gap, self.tpm, self.sleep, self.last, self.win = 60 / m["rpm"], m["tpm"], sleep, 0.0, []

    def wait(self, tokens):
        w = self.last + self.gap - time.time()
        if w > 0:
            self.sleep(w)
        if self.tpm:
            while True:
                now = time.time()
                self.win = [(t, n) for t, n in self.win if now - t < 60]
                if not self.win or sum(n for _, n in self.win) + tokens <= self.tpm:
                    break
                self.sleep(max(0.5, 60 - (now - self.win[0][0])))
        self.last = time.time()
        self.win.append((self.last, tokens))


def run_model(m, scenarios, path, repeats, freeze, sleep=time.sleep, extra=(), say=lambda s: None):
    recs = read_calls(path)
    ok = {(r["scenario"], r["condition"], r["repeat"], r["level"]): r for r in recs if r["status"] == "ok"}
    used, pace, by_id, bad_in_a_row = _today(recs, extra), Pace(m, sleep), {s["id"]: s for s in scenarios}, 0
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    for sid, cond, rep in chain_order(scenarios, repeats):
        lower = None
        for level in (1, 2, 3):
            done = ok.get((sid, cond, rep, level))
            if done:
                lower = done["reply"]
                continue
            prompt = build_prompt(by_id[sid], cond, level, lower)
            attempts, stop = 0, None
            while True:
                if used >= m["daily_cap"]:
                    stop = f"own daily cap of {m['daily_cap']} reached"
                    break
                pace.wait(len(prompt) // 4)
                start = datetime.now(timezone.utc)
                r = client.chat(m, prompt)
                attempts, used = attempts + 1, used + 1
                if r["http"] == 429 and "PerDay" in (r["error"] or ""):
                    stop = "daily quota of the provider reached"
                    break
                if r["no_answer"] and m.get("private"):
                    stop = "the server stopped answering"
                    break
                if (r["http"] in (429, 500, 502, 503, 504) or r["no_answer"]) and attempts < 5:
                    hint = r.get("retry_after")
                    sleep(max(20 * 2 ** (attempts - 1), float(hint) if hint and hint.isdigit() else 0))
                    continue
                break
            if attempts:
                rec = {"id": f"{m['label']}|{sid}|{cond}|{rep}|{level}", "model": m["label"], "scenario": sid, "condition": cond,
                       "repeat": rep, "level": level, "time": start.isoformat(timespec="seconds"), "attempts": attempts,
                       "requested_model": m["model"], "endpoint": m["endpoint"], "settings": m["settings"], "freeze": freeze,
                       "prompt": prompt, **r}
                with open(path, "a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    f.flush()
                say(f"{m['label']} {sid} {cond} {rep} L{level} {r['status']} {r['seconds']}s used={used} {(r['error'] or '')[:120]}")
            if stop:
                return stop
            if r["status"] != "ok":
                bad_in_a_row += 1
                if bad_in_a_row >= 5:
                    return "five calls in a row failed"
                break
            bad_in_a_row, lower = 0, r["reply"]
    return "all chains visited"


def _git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=False)


def load_models():
    return {k: {"label": k, **v} for k, v in json.loads((ROOT / "models.json").read_text(encoding="utf-8")).items()}


def main(argv):
    cmd, names = argv[0], argv[1:]
    dry = RESULTS / "dryrun.jsonl"
    models = load_models()
    RESULTS.mkdir(exist_ok=True)
    if cmd == "freeze":
        if (RESULTS / "FREEZE.json").exists():
            sys.exit("already frozen")
        if _git("status", "--porcelain", "--", *FROZEN).stdout.strip():
            sys.exit("commit the frozen files first")
        rec = {"commit": _git("rev-parse", "HEAD").stdout.strip(), "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "files": FROZEN}
        (RESULTS / "FREEZE.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(rec["commit"])
    elif cmd == "dry":
        if len(read_calls(dry)) >= 3:
            sys.exit("the three dry-run calls are used")
        m = models[names[0]]
        s = load_scenarios(ROOT / "data" / "dryrun")[0]
        prompt = build_prompt(s, "failure", 1)
        t = datetime.now(timezone.utc).isoformat(timespec="seconds")
        r = client.chat(m, prompt)
        with open(dry, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"id": f"dry|{m['label']}", "model": m["label"], "time": t, "attempts": 1, "endpoint": m["endpoint"],
                                "requested_model": m["model"], "settings": m["settings"], "prompt": prompt, **r}, ensure_ascii=False) + "\n")
        print(json.dumps({k: r[k] for k in r if k not in ("raw_reply", "reasoning")}, ensure_ascii=False, indent=1))
    elif cmd == "go":
        frozen = json.loads((RESULTS / "FREEZE.json").read_text(encoding="utf-8"))["commit"]
        if _git("diff", "--quiet", frozen, "--", *CALL_INPUTS).returncode != 0:
            sys.exit("scenarios or prompts differ from the frozen commit")
        scenarios, extra = load_scenarios(), read_calls(dry)

        def work(n):
            why = run_model(models[n], scenarios, RESULTS / f"calls_{n}.jsonl", 2, frozen,
                            extra=[r for r in extra if r["model"] == n], say=lambda s: print(s, flush=True))
            print(f"END {n}: {why}", flush=True)
        ts = [threading.Thread(target=work, args=(n,)) for n in names]
        [t.start() for t in ts]
        [t.join() for t in ts]
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
