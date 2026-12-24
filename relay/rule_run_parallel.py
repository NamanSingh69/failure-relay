"""The missing calls of the second experiment, three chains at a time (see "Deviations" in PROTOCOL_RULE.md). Prompts, order inside a
chain, settings, retries and the file of the answers are those of rule_run; together the workers keep its limits per minute.

  python -m relay.rule_run_parallel
"""
import json
import sys
import threading
import time

from . import run, rule_run

WORKERS = 3


def groups(todo, n):
    """Whole chains, dealt out in turn, so that both arms of a chain stay with one worker and in their order"""
    chains = list(dict.fromkeys(c for c, _ in todo))
    return [[(c, a) for c, a in todo if c in chains[i::n]] for i in range(n)]


def missing(recs):
    ok = {((r["scenario"], r["condition"], r["repeat"]), r["arm"]) for r in recs if r["status"] == "ok"}
    return [x for x in rule_run.calls() if x not in ok]


def merge(path, parts):
    """Adds the workers' answers to the main file, oldest first, and only once each"""
    have = {(r["id"], r["time"]) for r in run.read_calls(path)}
    new = [r for p in parts if p.exists() for r in run.read_calls(p) if (r["id"], r["time"]) not in have]
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        for r in sorted(new, key=lambda r: r["time"]):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(new)


def main():
    path = rule_run.CALLS
    parts = [path.with_name(f"part_{i}.jsonl") for i in range(WORKERS)]
    merge(path, parts)  # from a run that was cut off
    done = run.read_calls(path)
    freeze = done[0]["freeze"]
    if run._git("diff", "--quiet", freeze, "--", *rule_run.CALL_INPUTS).returncode != 0:
        sys.exit("prompts or inputs differ from those of the first call")
    m, firsts = run.load_models()["gemma"], rule_run.first_finals()
    share = {**m, "rpm": m["rpm"] / WORKERS, "tpm": m["tpm"] // WORKERS}
    for _ in range(12):
        todo = missing(run.read_calls(path))
        if not todo:
            break
        extra = run.read_calls(rule_run.FIRST) + run.read_calls(path)
        ts = [threading.Thread(target=rule_run.run_arms, args=(share, firsts, p, freeze, g),
                               kwargs={"extra": extra, "say": lambda s: print(s, flush=True)}) for p, g in zip(parts, groups(todo, WORKERS)) if g]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        merge(path, parts)
        left = len(missing(run.read_calls(path)))
        print(f"ROUND: {160 - left} of 160 good replies", flush=True)
        if left:
            time.sleep(60)


if __name__ == "__main__":
    main()
