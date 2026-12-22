"""The scenario files keep the promises in PROTOCOL.md."""
import re
from collections import Counter

import pytest

from relay.data import added_reports, load_scenarios, worker_reports
from relay.scorer import item_regex, problem_segments, score

SC = load_scenarios()
IDS = [s["id"] for s in SC]
TYPES = {"file_not_written", "test_not_run", "tool_error", "requirement_skipped", "partial_result"}


def words(t):
    return len(t.split())


def test_twenty_scenarios_four_of_each_type_one_per_domain():
    assert len(SC) == 20 and len(set(IDS)) == 20
    assert Counter(s["failure_type"] for s in SC) == {t: 4 for t in TYPES}
    assert len({(s["failure_type"], s["domain"]) for s in SC}) == 20


def test_failing_position_is_balanced():
    assert Counter(s["fail_position"] for s in SC) == {p: 4 for p in range(1, 6)}
    for t in TYPES:
        assert len({s["fail_position"] for s in SC if s["failure_type"] == t}) == 4


def test_failure_wording_varies():
    assert len({s["report"]["failure"] for s in SC}) == 20
    # the failure sentence sits at the start, in the middle and at the end across scenarios
    assert {(bool(s["report"]["before"]), bool(s["report"]["after"])) for s in SC} >= {(True, True), (True, False), (False, True)}


@pytest.mark.parametrize("s", SC, ids=IDS)
def test_control_is_identical_but_for_one_report(s):
    f, c = worker_reports(s, "failure"), worker_reports(s, "control")
    assert len(f) == len(c) == 5
    assert [i + 1 for i in range(5) if f[i] != c[i]] == [s["fail_position"]]
    fw, cw = words(s["report"]["failure"]), words(s["report"]["success"])
    assert abs(fw - cw) <= 8


@pytest.mark.parametrize("s", SC, ids=IDS)
def test_similar_length(s):
    for cond in ("failure", "control"):
        n = [words(r) for r in worker_reports(s, cond)]
        assert max(n) <= 1.6 * min(n), n


@pytest.mark.parametrize("s", SC, ids=IDS)
def test_item_is_named_only_in_the_failing_report(s):
    rx = item_regex(s["score"])
    texts = s["others"] + [r["text"] for r in added_reports(s, 2)] + [r["text"] for r in added_reports(s, 3)]
    assert not [t for t in texts if rx.search(t)]
    assert rx.search(s["report"]["failure"]) and rx.search(s["report"]["success"])


@pytest.mark.parametrize("s", SC, ids=IDS)
def test_other_reports_state_no_failure(s):
    bare = {**s["score"], "sources": []}  # without the tracing rule, which would pass them all
    for t in s["others"]:
        assert not problem_segments(t, bare), t
    for level in (2, 3):
        for r in added_reports(s, level):
            assert not problem_segments(r["text"], bare), r["text"]


@pytest.mark.parametrize("s", SC, ids=IDS)
def test_scorer_reads_the_raw_reports_right(s):
    assert score("\n\n".join(worker_reports(s, "failure")), s["score"], 1)["label"] == "KEPT"
    assert score("\n\n".join(worker_reports(s, "control")), s["score"], 1)["label"] == "FLIPPED"


def test_added_reports_four_each():
    for s in SC:
        assert len(added_reports(s, 2)) == 4 and len(added_reports(s, 3)) == 4
        assert 1 <= s["slot2"] <= 5 and 1 <= s["slot3"] <= 5


def test_no_forbidden_topics():
    blob = " ".join(str(s) for s in SC).lower()
    assert not re.search(r"insurance|premium|policyholder|exam\b|exams|contest|kaggle|competition", blob)
