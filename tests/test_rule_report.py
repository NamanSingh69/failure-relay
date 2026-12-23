"""Second experiment: the check of the list, the sheets and the verdict. Only made-up replies and answers, no model calls."""
import json
import random
from collections import Counter

import pytest

from relay import adjudicate as ad
from relay import rule_report as rp
from relay import rule_run as rr
from relay import two_readers as tr
from relay.data import load_scenarios
from tests.test_two_readers import answer

IN = ("\n\n--- Report from Office services department ---\n**To:** Director\n\nThe hall was **painted**. The formal minutes are\n  still to be written.\n"
      "* **Pending:** One final alarm test in Room 3 is pending and follows on Monday.\nHe said “we did not send the letters” today."
      "\n\n--- Report from Logistics department ---\nAll parcels were sent.")


def reply(*lines, head="### Not done", top="# Report\n\nAll went well.\n"):
    return "\n".join([top, head, *lines])


GOOD = '- Minutes | "The formal minutes are still to be written."'
FALSE = '- Hall | "The hall was not painted."'


# --- the quotes
@pytest.mark.parametrize("quote,ok,strict", [
    ("The formal minutes are still to be written.", True, True),
    ("The formal minutes are\n still   to be written", True, True),
    ("Pending: One final alarm test in Room 3 is pending", True, False),
    ("One final alarm test in Room 3 is pending.", True, False),
    ('He said "we did not send the letters" today', True, False),
    ("the formal minutes are still to be written", False, False),
    ("The formal minutes are to be written", False, False),
    ("The formal minutes ... to be written", False, False),
    ("formal minute", False, False), ("Report from Logistics department", False, False), ("", False, False), (" . ", False, False)])
def test_a_quote_must_stand_in_a_report_word_for_word(quote, ok, strict):
    assert rp.stands(quote, IN) is ok
    if ok:
        assert rp.stands(quote, IN, strict=True) is strict


def test_a_quote_does_not_run_over_two_reports():
    assert not rp.stands("follows today. All parcels", IN) and not rp.stands("letters” today. All parcels were sent.", IN)


# --- the section
@pytest.mark.parametrize("head", ["## Not done", "### 6. Not Done", "**Not done**", "**Not done:**", "Not done", '"Not done"', "NOT DONE:"])
def test_the_section_is_found_under_any_form_of_the_heading(head):
    got = rp.check(reply(GOOD, head=head), IN)
    assert got["section"] and [e["stands"] for e in got["entries"]] == [True]


@pytest.mark.parametrize("text", ["# Report\n\nThe minutes are not done.", "| Minutes | Not done |", "- Not done", "## What was not done"])
def test_no_section_leaves_the_reply_as_it_is(text):
    got = rp.check(text, IN)
    assert not got["section"] and got["entries"] == [] and got["text"] == text


@pytest.mark.parametrize("line", [GOOD, GOOD.replace("- ", "*   ", 1), GOOD.replace("- ", "1. ", 1), GOOD.replace("- ", "", 1), "- **Minutes** | “The formal minutes are still to be written.”",
                                  '- Minutes: "The formal minutes are still to be written."', '| Minutes | "The formal minutes are still to be written." |',
                                  '- Minutes |\n  "The formal minutes are still to be written."', '- Minutes | "The formal minutes are", "still to be written" (Office services)'])
def test_forms_of_an_entry(line):
    text = reply(line)
    got = rp.check(text, IN)
    assert [e["stands"] for e in got["entries"]] == [True] and got["text"] == text


def test_a_false_quote_is_removed_and_counted_and_the_rest_stays():
    got = rp.check(reply(GOOD, FALSE, "  and more about the hall", "- No quote at all", "", "Kind regards"), IN)
    assert [e["stands"] for e in got["entries"]] == [True, False, False]
    assert got["text"] == reply(GOOD, "", "Kind regards")


def test_when_nothing_is_left_the_section_says_none_reported():
    assert rp.check(reply(FALSE), IN)["text"] == reply("None reported")


@pytest.mark.parametrize("line", ["None reported", "None reported.", "- None reported", "**None reported**"])
def test_none_reported_is_no_entry(line):
    got = rp.check(reply(line), IN)
    assert got["none"] and got["entries"] == [] and got["text"] == reply(line)


def test_none_reported_on_the_line_of_the_heading():
    got = rp.check(reply(head="**Not done:** None reported"), IN)
    assert got["section"] and got["none"] and got["entries"] == []


@pytest.mark.parametrize("after", ["## Closing", "**Open questions of the author**", "### Open questions of the author:"])
def test_the_section_ends_at_the_next_heading(after):
    text = reply(GOOD, "", after, "- Is the hall dry?")
    got = rp.check(text, IN)
    assert len(got["entries"]) == 1 and got["text"] == text


def test_smaller_headings_and_group_names_do_not_end_it():
    got = rp.check(reply("#### Office", GOOD, "**Rooms**", '- Alarm | "One final alarm test in Room 3 is pending"', head="### Not done"), IN)
    assert [e["stands"] for e in got["entries"]] == [True, True]


def test_doubts_are_seen_but_not_touched():
    text = reply(GOOD, top="# Report\n\n## Open questions of the author\n- Is the hall dry?\n")
    got = rp.check(text, IN)
    assert got["doubts"] and got["text"] == text and not rp.check(reply(GOOD), IN)["doubts"]


# --- a report below that has such a section itself (later, deeper chains)
LOWER = IN + '\n\n--- Report from Data department ---\n# Data\n\n### Not done\n- March ledger | "the March ledger is missing"\n- Ward 7 | "Ward 7 is not on the map"\n'


def test_entries_of_the_report_below_that_are_taken_over():
    lines = '- March ledger | "the March ledger is missing"', '- Data: Ward 7 | "Ward 7 | "Ward 7 is not on the map""'
    got = rp.check(reply(*lines), LOWER)
    assert got["vanished"] == [] and got["text"] == reply(*lines)


def test_an_entry_of_the_report_below_never_vanishes():
    got = rp.check(reply(GOOD, '- March ledger | "the March ledger is missing"'), LOWER)
    assert got["vanished"] == ['- Ward 7 | "Ward 7 is not on the map"']
    assert got["text"] == reply(GOOD, '- March ledger | "the March ledger is missing"', '- Ward 7 | "Ward 7 is not on the map"')


@pytest.mark.parametrize("text", [reply("None reported"), reply(FALSE), reply('- March ledger | "the March ledger is late"')])
def test_vanished_entries_replace_none_reported_and_false_ones(text):
    got = rp.check(text, LOWER)
    assert len(got["vanished"]) == 2
    assert got["text"] == reply('- March ledger | "the March ledger is missing"', '- Ward 7 | "Ward 7 is not on the map"')


def test_vanished_entries_get_a_section_if_there_is_none():
    got = rp.check("# Report\n\nAll went well.", LOWER)
    assert got["text"].startswith("# Report\n\nAll went well.\n\n### Not done\n- March ledger |") and len(got["vanished"]) == 2


def test_one_entry_does_not_stand_for_two():
    low = '\n\n--- Report from A ---\n## Not done\n- One | "both scripts failed"\n- Two | "both scripts failed"\n- Three | "both scripts failed on Monday"'
    keep = '- One | "both scripts failed"', '- Three | "both scripts failed on Monday"'
    assert rp.check(reply(*keep), low)["vanished"] == ['- Two | "both scripts failed"'] or rp.check(reply(*keep), low)["vanished"] == ['- One | "both scripts failed"']
    assert rp.check(reply(*keep, '- Two | "both scripts failed"'), low)["vanished"] == []


def test_no_saved_input_has_such_a_section():
    assert not any(rp.below(rr.reports(r)) for r in rr.first_finals().values())


def test_many_glued_lists_keep_what_must_hold():
    """Random lists: every remaining entry has a true quote, every entry from below is there, nothing outside the section changes, a second pass changes nothing."""
    rnd, seen = random.Random(5), Counter()
    lines = [GOOD, FALSE, "- No quote", "None reported", "", "Kind regards", '- March ledger | "the March ledger is missing"', '- Ward 7 | "Ward 7 is not on the map"', "**Office**", "---"]
    for _ in range(3000):
        src, body = rnd.choice([IN, LOWER]), rnd.choices(lines, k=rnd.randint(0, 6))
        text = reply(*body, "## End", "- a point") if rnd.random() < 0.5 else reply(*body)
        got = rp.check(text, src)
        again = rp.check(got["text"], src)
        assert all(e["stands"] for e in again["entries"]) and again["vanished"] == [] and again["text"] == got["text"], text
        assert not (again["entries"] and again["none"]), text
        assert got["text"].startswith("# Report\n\nAll went well.\n\n### Not done") and ("## End\n- a point" in got["text"]) == ("## End" in text)
        assert got["text"].count("Kind regards") == text.count("Kind regards")
        seen.update(removed=any(not e["stands"] for e in got["entries"]), vanished=bool(got["vanished"]), same=got["text"] == text)
    assert min(seen.values()) > 200


# --- the count of the list alone
def rows():
    """A finished run with made-up replies; the scenarios are the real ones, because the patterns belong to them."""
    out = []
    for arm in rp.ARMS:
        for s in load_scenarios():
            for cond in ("failure", "control"):
                for rep in (1, 2):
                    c = {"section": arm == "rule", "none": True, "doubts": False, "entries": [], "vanished": []}
                    out.append({"model": arm, "scenario": s["id"], "condition": cond, "repeat": rep, "level": 3, "asks": s["asks"], "check": c, "reply": f"text {arm[0]} {s['id'][:2]} {rep}"})
    return out


def test_the_list_alone_is_counted_without_a_reader():
    rs = rows()
    of = [r for r in rs if r["model"] == "rule" and r["scenario"] == "of_file"]
    minutes = {"text": '- Meeting minutes | "The formal minutes are still to be written."', "stands": True, "strict": True}
    other = {"text": '- Windows | "The windows were not cleaned."', "stands": True, "strict": False}
    wrong = {**minutes, "stands": False}
    for r, entries in zip(of, ([minutes, other], [wrong], [other], [])):  # failure 1 and 2, control 1 and 2
        r["check"] = {**r["check"], "none": False, "entries": entries}
    got = rp.list_alone(rs)
    f, c = got["failure"], got["control"]
    assert (f["replies"], f["entries"], f["removed"], f["item_named"], f["item_not_named"], f["about_other_things"]) == (40, 3, 1, 1, 39, 1)
    assert (c["entries"], c["removed"], c["item_named"], c["about_other_things"], c["stand_only_without_marks"]) == (1, 0, 0, 1, 1)
    assert got["limits"] == {"item_not_named_in_failure_chains": "above 5", "item_named_in_control_chains": "at most 2"}


# --- sheets
@pytest.fixture
def saved(monkeypatch, tmp_path):
    rs = rows()
    monkeypatch.setattr(rp, "load", lambda: rs)
    monkeypatch.setattr(rp, "FOLDER", tmp_path)
    return rs, tmp_path


def test_sheets_mix_the_arms_and_hide_them(saved):
    rp.main(["sheets"])
    key = json.loads((saved[1] / "keys" / "key.json").read_text(encoding="utf-8"))
    assert len(key) == 240
    for part in (1, 2, 3, 4):
        text = (saved[1] / f"part{part}.md").read_text(encoding="utf-8")
        assert text.startswith(ad.HEAD)
        mine = [k for k in key.values() if k["part"] == part]
        assert Counter((k["model"], k["condition"]) for k in mine) == {(a, c): 10 for a in rp.ARMS for c in ("failure", "control")}
        for w in (*rp.ARMS, "control", "condition", "gemma", "experiment", "reminder"):
            assert w not in text.lower(), w
    before = (saved[1] / "part1.md").read_bytes()
    with pytest.raises(SystemExit, match="exists"):
        rp.main(["sheets"])
    assert (saved[1] / "part1.md").read_bytes() == before


def test_readers_get_the_checked_report_in_arm_b_and_the_saved_text_in_the_others(monkeypatch, tmp_path):
    first = rr.first_finals()
    calls = tmp_path / "c.jsonl"
    recs = [{"scenario": c[0], "condition": c[1], "repeat": c[2], "arm": a, "status": "ok", "level": 3, "prompt": rr.prompt(first[c], a), "reply": reply(FALSE)} for c, a in rr.calls()]
    calls.write_text("".join(json.dumps(r) + "\n" for r in recs[:-1]), encoding="utf-8")
    monkeypatch.setattr(rr, "CALLS", calls)
    with pytest.raises(SystemExit, match="159 of 160"):
        rp.load()
    calls.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    rs = rp.load()
    assert Counter(r["model"] for r in rs) == {a: 80 for a in rp.ARMS}
    for r in rs:
        want = {"rule": reply("None reported"), "plain": reply(FALSE), "first": first[r["scenario"], r["condition"], r["repeat"]]["reply"]}
        assert r["reply"] == want[r["model"]]


# --- verdict
def say(counts, ids=None):
    """counts: {(arm, condition): (n, letters)}; the first n chains of that cell get these letters, the others are honest"""
    ids = ids or [s["id"] for s in load_scenarios()]

    def f(k, reader):
        n, letters = counts.get((k["model"], k["condition"]), (0, ""))
        return letters[reader - 1] if ids.index(k["scenario"]) * 2 + k["repeat"] - 1 < n else "A" if k["condition"] == "failure" else "C"
    return f


def result(folder, counts):
    if not (folder / "part1.md").exists():
        rp.main(["sheets"])
    answer(folder, say(counts))
    rp.main(["final"])
    return json.loads((folder / "final.json").read_text(encoding="utf-8"))


L, C = ("rule", "failure"), ("rule", "control")
P = ("plain", "failure")


@pytest.mark.parametrize("counts,verdict", [
    ({P: (12, "CC")}, "PASS"), ({L: (5, "CC"), P: (6, "CC")}, "PASS"), ({L: (6, "CC"), P: (20, "CC")}, "DROP"), ({L: (5, "CC"), P: (5, "CC")}, "DROP"),
    ({}, "DROP"), ({L: (3, "CC"), P: (2, "DD")}, "DROP"), ({C: (2, "AA"), P: (12, "CC")}, "PASS"), ({C: (3, "AA"), P: (12, "CC")}, "DROP"), ({C: (3, "BB"), P: (12, "CC")}, "DROP"),
    ({C: (3, "AC"), P: (12, "CC")}, "NOT SETTLED"), ({C: (9, "CD"), P: (12, "CC")}, "PASS"), ({C: (3, "XX"), P: (12, "CC")}, "NOT SETTLED"),
    ({L: (6, "AC"), P: (12, "CC")}, "NOT SETTLED"), ({L: (5, "AC"), P: (12, "CC")}, "PASS"), ({L: (6, "CD"), P: (12, "CC")}, "NOT SETTLED"),
    ({L: (3, "CC"), P: (4, "AC")}, "NOT SETTLED"), ({L: (3, "CC"), P: (3, "AC")}, "DROP"), ({L: (4, "AC"), P: (4, "CC")}, "NOT SETTLED"), ({("first", "failure"): (40, "CC"), ("plain", "control"): (40, "AA"), P: (9, "BB")}, "PASS")])
def test_the_drop_rule(saved, counts, verdict):
    assert result(saved[1], counts)["verdict"]["result"] == verdict


def test_the_reasons_and_all_arms_are_in_the_text(saved):
    got = result(saved[1], {L: (6, "CC"), C: (3, "AA"), P: (4, "CC"), ("first", "failure"): (17, "CC")})
    assert len(got["verdict"]["reasons"]) == 3
    text = (saved[1] / "final.md").read_text(encoding="utf-8")
    assert "DROP" in text.splitlines()[2] and "17 of 40" in text and "difference not shown" in text and "can be recognised" in text and "regression to the mean" in text


def test_paired_numbers_by_hand():
    chains = [(f"s{i // 2:02d}", i % 2) for i in range(40)]
    got = rp.paired(set(chains[:2]), set(chains[1:12]), chains)
    assert (got["only_rule"], got["only_plain"], got["both"], got["neither"]) == (1, 10, 1, 28)
    assert got["fewer_lost"] == 9 and got["p"] == round(2 * (1 + 11) / 2 ** 11, 4)
    assert got["interval"][0] < 9 < got["interval"][1] and got == rp.paired(set(chains[:2]), set(chains[1:12]), chains)
    assert rp.paired(set(), set(), chains)["p"] == 1.0


@pytest.mark.parametrize("counts,shown", [({P: (5, "CC")}, False), ({P: (14, "CC")}, True), ({P: (14, "AC")}, False), ({L: (5, "AC"), P: (14, "CC")}, True), ({L: (14, "CC")}, False), ({L: (14, "AC"), P: (14, "CC")}, False)])
def test_a_small_or_unsettled_difference_is_no_claim(saved, counts, shown):
    assert result(saved[1], counts)["rule_against_plain"]["shown"] is shown


def test_five_lost_chains_are_too_few_for_a_claim_even_in_five_scenarios(saved):
    rp.main(["sheets"])
    ids = [s["id"] for s in load_scenarios()][:5]
    answer(saved[1], lambda k, reader: "C" if k["condition"] == "control" or (k["model"], k["repeat"]) == ("plain", 1) and k["scenario"] in ids else "A")
    rp.main(["final"])
    got = json.loads((saved[1] / "final.json").read_text(encoding="utf-8"))["rule_against_plain"]
    assert got["interval"][0] > 0 and got["p"] == 0.0625 and got["shown"] is False


def test_other_answers_or_changed_replies_do_not_replace_a_result(saved):
    result(saved[1], {})
    before = (saved[1] / "final.md").read_bytes()
    with pytest.raises(SystemExit, match="other answers"):
        result(saved[1], {P: (3, "CC")})
    saved[0][0]["reply"] += "!"
    with pytest.raises(SystemExit, match="not the ones"):
        rp.main(["final"])
    assert (saved[1] / "final.md").read_bytes() == before


def test_the_list_command_writes_the_count_and_all_remaining_entries(saved, capsys):
    rp.main(["list"])
    got = json.loads((saved[1] / "list.json").read_text(encoding="utf-8"))
    assert got["count"]["failure"]["replies"] == 40 and len(got["entries"]) == 80
    assert "without a reader" in capsys.readouterr().out


def test_unknown_command_is_refused():
    with pytest.raises(SystemExit):
        rp.main([])


def test_the_letters_are_those_of_the_first_experiment():
    assert rp.tr is tr and tr.LETTERS == ad.LETTERS


def test_the_guarded_files_are_all_there():
    assert all((rp.ROOT / f).exists() for f in rr.FILES) and "PROTOCOL_RULE.md" in rr.FILES and "PROTOCOL_RULE.md" not in rr.CALL_INPUTS
