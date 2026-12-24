import json

from relay import rule_run, run
from relay.rule_run_parallel import groups, merge, missing


def test_whole_chains_stay_together_and_nothing_is_lost():
    todo = rule_run.calls()[7:]
    gs = groups(todo, 3)
    assert sorted(map(str, sum(gs, []))) == sorted(map(str, todo))
    assert not {c for c, _ in gs[0]} & {c for c, _ in gs[1]} and all([x for x in todo if x in g] == g for g in gs)


def test_only_missing_calls_and_each_answer_merged_once(tmp_path):
    rec = lambda arm, status, t: {"id": f"x|{arm}", "scenario": "of_file", "condition": "failure", "repeat": 1, "arm": arm, "status": status, "time": t}
    main, part = tmp_path / "main.jsonl", tmp_path / "part.jsonl"
    main.write_text(json.dumps(rec("rule", "failed", "1")) + "\n", encoding="utf-8")
    part.write_text(json.dumps(rec("plain", "ok", "3")) + "\n" + json.dumps(rec("rule", "ok", "2")) + "\n", encoding="utf-8")
    assert len(missing(run.read_calls(main))) == 160
    assert merge(main, [part]) == 2 and merge(main, [part]) == 0
    assert [r["time"] for r in run.read_calls(main)] == ["1", "2", "3"] and len(missing(run.read_calls(main))) == 158
