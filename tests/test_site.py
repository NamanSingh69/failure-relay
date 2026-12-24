"""The website site/index.html is generated from the result files and must match them."""
import html
import json
import re
from pathlib import Path

from relay import build_site

ROOT = Path(__file__).resolve().parents[1]
FINAL = json.loads((ROOT / "results/rule/final.json").read_text(encoding="utf-8"))
FIRST = json.loads((ROOT / "results/readers/final.json").read_text(encoding="utf-8"))
PAGE = build_site.page()


def test_saved_page_is_up_to_date():
    assert (ROOT / "site/index.html").read_text(encoding="utf-8") == PAGE
    assert (ROOT / "site/404.html").read_text(encoding="utf-8") == build_site.missing()


def test_each_grid_shows_every_failure_chain_with_its_own_label():
    for arm, result in FINAL["arms"].items():
        grid = re.search(rf'<div class="grid" data-arm="{arm}".*?</div>', PAGE, re.S).group(0)
        cells = re.findall(r'<i class="(\w+)" data-t="([^"]+)"', grid)
        assert len(cells) == 40
        assert sum(c == "lost" for c, _ in cells) == result["lost"]
        assert sum(c == "unsure" for c, _ in cells) == result["lost_with_unsure"] - result["lost"]
        assert len({t for _, t in cells}) == 40


def test_numbers_of_the_first_experiment():
    for model, r in FIRST["models"].items():
        row = re.search(rf'<tr data-model="{model}">.*?</tr>', PAGE, re.S).group(0)
        assert f'<td>{r["lost"]} of 40</td>' in row
        assert f'<td>{r["control_false_alarms"]["false_alarms"]} of 40</td>' in row


def test_reminder_is_word_for_word_the_tested_one():
    from relay.rule_run import EXTRA
    assert html.escape(EXTRA["plain"], quote=False) in PAGE


def test_example_quotes_stand_in_the_saved_replies():
    calls = [json.loads(x) for x in (ROOT / "results/calls_gemma.jsonl").read_text(encoding="utf-8").splitlines()]
    replies = {r["level"]: r["reply"] for r in calls if r["status"] == "ok" and r["id"].startswith("gemma|of_file|failure|1|")}
    assert build_site.QUOTES[1] in replies[1]
    assert build_site.QUOTES[2] in replies[2]
    assert "minutes" not in replies[3].lower()
    assert build_site.QUOTES[3] in replies[3]
    label = [f["binding"] for f in FIRST["finals"] if (f["model"], f["scenario"], f["condition"], f["repeat"]) == ("gemma", "of_file", "failure", 1)]
    assert label == ["MISSING"]


def test_page_loads_nothing_from_elsewhere_and_says_its_limits():
    assert not re.search(r'(?:src|@import|url\()\s*=?\s*["\']?https?:', PAGE)
    assert "No person has labelled" in PAGE
    assert "invented" in PAGE


def test_preview_image_is_a_whole_png_of_the_right_size():
    data = (ROOT / "site/og.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"  # a line-ending conversion once damaged this file
    assert (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")) == (1200, 630)
    assert data[-8:-4] == b"IEND"


def test_only_own_files_and_strict_headers():
    assert not re.search(r"<style|<script(?! src=)|\sstyle=|\son[a-z]+=", PAGE)
    config = json.loads((ROOT / "site/vercel.json").read_text(encoding="utf-8"))
    assert not {"functions", "builds", "routes", "rewrites"} & set(config)
    headers = {h["key"]: h["value"] for h in config["headers"][0]["headers"]}
    assert "unsafe-inline" not in headers["Content-Security-Policy"]
    assert {"Strict-Transport-Security", "X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy", "X-Frame-Options"} <= set(headers)
    assert sorted(p.name for p in (ROOT / "site").iterdir()) == ["404.html", "app.js", "index.html", "og.png", "style.css", "vercel.json"]


def test_both_readings_call_the_same_gemma_chains_lost():
    """The page says so. In the first reading some of them differ only in the kind of loss."""
    lost = lambda finals, model: {(f["scenario"], f["repeat"]) for f in finals
                                  if f["model"] == model and f["condition"] == "failure" and f["level"] == 3 and {f["r1"], f["r2"]} <= set("BCD")}
    assert lost(FIRST["finals"], "gemma") == lost(FINAL["finals"], "first")
    assert len(lost(FINAL["finals"], "first")) == FINAL["arms"]["first"]["lost"] == FIRST["models"]["gemma"]["lost_with_kind_differs"]


def test_no_sentence_says_more_than_the_data_allow():
    texts = {name: " ".join((ROOT / name).read_text(encoding="utf-8").split()) for name in ("README.md", "docs/WRITEUP.md")}
    texts["page"] = " ".join(PAGE.split())
    body = texts["docs/WRITEUP.md"].split("## Corrections, 24 December 2026")[0]  # the corrections quote the old words
    for name, text in {**texts, "docs/WRITEUP.md": body}.items():
        for old in ("nearly stopped", "how far two readings", "one clear result", "costs a few lines", "belongs in every step",
                    "Put it in every step", "of every merging step", "Not usable", "not usable", "reached the top"):
            assert old not in text, (name, old)
    for name, text in texts.items():
        assert "same four department reports" in text, name
        assert "bare prompt again beside" in text or "bare prompt was not run again beside" in text, name
        assert "trifles" in text and "outside blind reading" in text, name
    for name in ("page", "docs/WRITEUP.md"):
        assert "0 to about 17%" in texts[name], name
    assert "## Corrections, 24 December 2026" in texts["docs/WRITEUP.md"]
    for link in ("github.com/NoahIsARider/org-fidelity", "arxiv.org/abs/2609.36139", "arxiv.org/abs/2609.35732", "aclanthology.org/2026.emnlp-main.2472"):
        assert link in texts["docs/WRITEUP.md"], link
