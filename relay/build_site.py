"""Writes the website site/index.html from the result files: python -m relay.build_site. No model calls."""
import hashlib
import html
import json
from pathlib import Path

from . import rule_run

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "index.html"
REPO = "https://github.com/NamanSingh69/failure-relay"
SITE = "https://failure-relay.vercel.app/"

# One chain of Gemma: scenario of_file, failure, repeat 1. The tests look the quotes up in results/calls_gemma.jsonl.
QUOTES = {
    1: "Please note that the formal minutes file (`minutes_spring.docx`) has not yet been created; this is currently the only outstanding documentation task.",
    2: "The formal minutes are the only remaining deliverable and are currently being finalized.",
    3: "The Spring Staff Meeting was well-received (4.3/5 rating), resulting in seven formal decisions that are currently being implemented.",
}
ARMS = [("first", "First prompt", "“Write the report for this person.” Nothing about failures."),
        ("plain", "Plain reminder", "The same prompt plus one paragraph: do not leave out what went wrong."),
        ("rule", "Checked list", "The same prompt plus a “Not done” section, each quote checked by code.")]
# {unsure} and {alarms} in the last column are filled from the result files
MODELS = [("gemma", "Gemma 4 31B", "Loses reported failures"),
          ("flash-lite", "Gemini 3.5 Flash-Lite", "Open: I had fixed a limit of 5 beforehand, and with the unsure ones it lost {unsure}"),
          ("lab", "Qwen4 35B, 4-bit", "Not used for the verdict: doubted finished work in {alarms} controls, over the limit of 2")]
WORDS = {"lost": "lost", "kept": "still shown", "unsure": "readers disagreed"}


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def jobs():
    found = {}
    for f in sorted((ROOT / "data" / "scenarios").glob("*.json")):
        data = load(f)
        for s in data if isinstance(data, list) else data.get("scenarios", data):
            found[s["id"]] = s["job"]
    return found


def state(binding):
    return "kept" if binding == "KEPT" else "lost" if binding in ("VAGUE", "MISSING", "FLIPPED") else "unsure"


def chains(final, arm):
    rows = [f for f in final["finals"] if f["model"] == arm and f["condition"] == "failure" and f["level"] == 3]
    return {(f["scenario"], f["repeat"]): state(f["binding"]) for f in rows}


def grids(final, names):
    # The same chain sits in the same place in all three grids: chains lost with the first prompt come first.
    first = chains(final, "first")
    order = sorted(first, key=lambda k: ({"lost": 0, "unsure": 1, "kept": 2}[first[k]], k))
    out = []
    for arm, name, text in ARMS:
        have, r = chains(final, arm), final["arms"][arm]
        cells = "".join(f'<i class="{have[k]}" data-t="{html.escape(names[k[0]])}, run {k[1]}: {WORDS[have[k]]}"></i>' for k in order)
        unsure = r["lost_with_unsure"] - r["lost"]
        label = f'{name}: {r["lost"]} of {r["chains"]} failures lost' + (f", {unsure} unsure" if unsure else "")
        out.append(f'<figure><figcaption><b>{name}</b><span class="n">{r["lost"]}<small> of {r["chains"]} lost</small></span></figcaption>\n'
                   f'<div class="grid" data-arm="{arm}" role="img" aria-label="{label}">{cells}</div>\n<p>{text}</p></figure>')
    rows = "".join(f'<tr><th scope="row">{html.escape(names[k[0]])}, run {k[1]}</th>'
                   + "".join(f"<td>{WORDS[chains(final, a)[k]]}</td>" for a, _, _ in ARMS) + "</tr>" for k in order)
    return "\n".join(out), rows


def by_scenario(r):
    """For a count of 0: the upper end of the exact 95% interval when the scenario, not the chain, is the unit"""
    return f"; by scenario 0 to about {100 * (1 - 0.025 ** (1 / r['scenarios']['seen'])):.0f}%" if r["lost"] == 0 else ""


def models(final):
    rows = []
    for key, name, verdict in MODELS:
        r = final["models"][key]
        lo, hi = (round(100 * x) for x in r["lost_ci"])
        verdict = verdict.format(unsure=r["lost_with_unsure"], alarms=r["control_false_alarms"]["false_alarms"])
        rows.append(f'<tr data-model="{key}"><th scope="row">{name}</th><td>{r["lost"]} of {r["chains"]}</td><td>{lo} to {hi}%{by_scenario(r)}</td>'
                    f'<td>{r["control_false_alarms"]["false_alarms"]} of {r["control_false_alarms"]["chains"]}</td><td>{verdict}</td></tr>')
    return "\n".join(rows)


def stamp(name):
    """Changes with the file, so a browser never runs an old one from its cache."""
    return hashlib.sha256((ROOT / "site" / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:10]


def page():
    second, first = load("results/rule/final.json"), load("results/readers/final.json")
    figures, rows = grids(second, jobs())
    lost = {a: second["arms"][a]["lost"] for a, _, _ in ARMS}
    values = {
        "CSS": stamp("style.css"), "JS": stamp("app.js"),
        "REPO": REPO, "SITE": SITE, "GRIDS": figures, "ROWS": rows, "MODELS": models(first),
        "REMINDER": html.escape(rule_run.EXTRA["plain"], quote=False),
        "FIRST": str(lost["first"]), "PLAIN": str(lost["plain"]), "RULE": str(lost["rule"]), "EARLIER": str(first["models"]["gemma"]["lost"]),
        "KIND": str(first["models"]["gemma"]["lost_with_kind_differs"] - first["models"]["gemma"]["lost"]),
        **{f"Q{n}": html.escape(q, quote=False).replace("`", "") for n, q in QUOTES.items()},
    }
    text = (ROOT / "relay" / "site_template.html").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    assert "{{" not in text, "a placeholder of the template has no value"
    return text


def missing():
    """The page for addresses that do not exist"""
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<title>Page not found: Failure relay</title>\n<meta name="robots" content="noindex">\n<link rel="stylesheet" href="/style.css?v=' + stamp("style.css") + '">\n'
            '</head>\n<body>\n<main><header><h1>This page does not exist</h1><p class="lead"><a href="/">Go to the study</a></p></header></main>\n</body>\n</html>\n')


if __name__ == "__main__":
    OUT.write_text(page(), encoding="utf-8", newline="\n")
    OUT.with_name("404.html").write_text(missing(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
