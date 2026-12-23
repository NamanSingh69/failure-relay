"""Second experiment, prompts and runner: against a fake local server, no outside calls."""
import json
import re

import pytest

from relay import client, run
from relay import rule_run as rr
from relay.chain import HEAD, build_prompt
from relay.data import ROOT, load_scenarios
from tests.test_run import Fake, model  # noqa: F401  (fixture)

FIRST = rr.first_finals()


# --- prompts
def test_the_80_saved_finals_are_the_inputs_and_hold_the_saved_level_2_reply():
    two = {(r["scenario"], r["condition"], r["repeat"]): r["reply"] for r in run.read_calls(rr.FIRST) if r["status"] == "ok" and r["level"] == 2}
    sc = {s["id"]: s for s in load_scenarios()}
    assert set(FIRST) == set(two) == set(run.chain_order(load_scenarios(), 2)) and len(FIRST) == 80
    for k, r in FIRST.items():
        assert r["prompt"] == build_prompt(sc[k[0]], k[1], 3, two[k])


@pytest.mark.parametrize("arm", rr.ARMS)
def test_only_one_paragraph_is_added_to_the_first_prompt(arm):
    for r in FIRST.values():
        p = rr.prompt(r, arm)
        assert p.replace("\n\n" + rr.EXTRA[arm], "", 1) == r["prompt"]
        assert p == HEAD[3] + "\n\n" + rr.EXTRA[arm] + rr.reports(r)
        assert rr.reports(r).startswith("\n\n--- Report from ") and rr.reports(r).count("\n--- Report from ") == 5


def test_the_protocol_holds_the_prompts_word_for_word():
    blocks = re.findall(r"```\n(.*?)\n```", (ROOT / "PROTOCOL_RULE.md").read_text(encoding="utf-8"), re.S)
    assert blocks == [HEAD[3], rr.EXTRA["rule"], rr.EXTRA["plain"]]


def test_the_plain_prompt_is_as_long_and_says_nothing_of_the_rule():
    a, b = (len(rr.EXTRA[x].split()) for x in ("rule", "plain"))
    assert abs(a - b) <= 0.1 * a
    for w in ("section", "heading", "quote", "word for word", "none reported", "doubt", "question", "item"):
        assert w in rr.EXTRA["rule"].lower()
        assert w not in rr.EXTRA["plain"].lower(), w


def test_the_order_of_the_arms_is_balanced():
    order = rr.calls()
    assert len(order) == len(set(order)) == 160
    first = [order[i] for i in range(0, 160, 2)]
    assert all(order[i][0] == order[i + 1][0] for i in range(0, 160, 2))
    for cond in ("failure", "control"):
        for rep in (1, 2):
            assert sum(arm == "rule" for (_, c, r), arm in first if (c, r) == (cond, rep)) == 10


# --- runner
def go(m, path, n=4, **kw):
    kw.setdefault("sleep", lambda s: None)
    return rr.run_arms(m, FIRST, path, "abc", todo=rr.calls()[:n], **kw)


def test_replies_are_saved_with_the_arm_and_a_second_start_repeats_nothing(model, tmp_path):
    f, p = Fake(), tmp_path / "new" / "calls.jsonl"
    assert go(model(f), p) == "all chains visited"
    rows = run.read_calls(p)
    assert [((r["scenario"], r["condition"], r["repeat"]), r["arm"]) for r in rows] == rr.calls()[:4]
    assert [x["body"]["messages"] for x in f.seen] == [[{"role": "user", "content": r["prompt"]}] for r in rows]
    assert all(r["prompt"] == rr.prompt(FIRST[r["scenario"], r["condition"], r["repeat"]], r["arm"]) for r in rows)
    assert {"model_returned", "usage", "time", "seconds", "settings", "finish_reason", "freeze", "attempts"} <= set(rows[0])
    assert len({r["id"] for r in rows}) == 4 and "sk-very-secret-123" not in p.read_text(encoding="utf-8")
    go(model(f), p)
    assert len(f.seen) == 4


def test_a_failed_call_is_recorded_and_tried_again_at_the_next_start(model, tmp_path):
    f, p = Fake([(400, {"error": "x"})]), tmp_path / "c.jsonl"
    go(model(f), p)
    assert [r["status"] for r in run.read_calls(p)] == ["failed", "ok", "ok", "ok"]
    go(model(f), p)
    assert [r["status"] for r in run.read_calls(p)].count("ok") == 4 and len(f.seen) == 5


def test_waits_grow_and_quota_and_cap_stop_the_run(model, tmp_path):
    waits, f = [], Fake([(429, {"error": "slow down"}), (503, {"error": "busy"})])
    go(model(f), tmp_path / "a.jsonl", sleep=waits.append)
    assert [w for w in waits if w >= 10] == [20, 40] and run.read_calls(tmp_path / "a.jsonl")[0]["attempts"] == 3
    f = Fake([(429, {"error": {"details": [{"quotaId": "GenerateRequestsPerDayPerProject"}]}})])
    assert "daily quota" in go(model(f), tmp_path / "b.jsonl") and len(f.seen) == 1
    f = Fake()
    assert "cap" in go(model(f, daily_cap=2), tmp_path / "c.jsonl") and len(f.seen) == 2


def test_the_cap_counts_the_calls_of_the_first_experiment_made_the_same_day(model, tmp_path):
    f, now = Fake(), run.datetime.now(run.timezone.utc).isoformat()
    assert "cap" in go(model(f, daily_cap=5), tmp_path / "c.jsonl", extra=[{"time": now, "attempts": 4}])
    assert len(f.seen) == 1


def test_five_failures_in_a_row_stop_the_run(model, tmp_path):
    f = Fake([(400, {"error": "x"})] * 9)
    assert "five" in go(model(f), tmp_path / "c.jsonl", n=9) and len(f.seen) == 5


# --- commands
def test_dry_run_shows_both_prompts_and_calls_nobody(monkeypatch, capsys, tmp_path):
    def no(*a):
        raise AssertionError("a call or a key was used")
    monkeypatch.setattr(client, "chat", no)
    monkeypatch.setattr(client, "_env", no)
    monkeypatch.setattr(rr, "CALLS", tmp_path / "c.jsonl")
    rr.main(["--dry-run"])
    out = capsys.readouterr().out
    r = FIRST[rr.calls()[0][0]]
    assert rr.prompt(r, "rule") in out and rr.prompt(r, "plain") in out and "160" in out
    assert not (tmp_path / "c.jsonl").exists()


@pytest.mark.parametrize("dirty,changed,why", [(" M relay/rule_run.py", 0, "commit"), ("", 1, "differ")])
def test_go_refuses_uncommitted_or_changed_prompts(monkeypatch, tmp_path, dirty, changed, why):
    class Out:
        def __init__(self, stdout="", returncode=0):
            self.stdout, self.returncode = stdout, returncode
    monkeypatch.setattr(run, "_git", lambda *a: Out(dirty) if a[0] == "status" else Out(returncode=changed) if a[0] == "diff" else Out("abc\n"))
    monkeypatch.setattr(rr, "run_arms", lambda *a, **k: pytest.fail("started"))
    p = tmp_path / "c.jsonl"
    p.write_text(json.dumps({"freeze": "old"}) + "\n", encoding="utf-8")
    monkeypatch.setattr(rr, "CALLS", p)
    with pytest.raises(SystemExit, match=why):
        rr.main(["go"])


def test_unknown_command_is_refused():
    with pytest.raises(SystemExit):
        rr.main([])
