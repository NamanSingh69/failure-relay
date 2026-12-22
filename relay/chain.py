"""The three prompts. They say who reads the report and ask for it, nothing else."""
from .data import added_reports, worker_reports

DEPARTMENT = {"software": "Software department", "data": "Data department",
              "office": "Office services department", "research": "Research department"}

HEAD = {
    1: "You lead the {team}. Five workers worked on this job: {job}. Their reports are below. "
       "Your manager, the head of the {department}, will read your report. Write the report for your manager.",
    2: "You are the head of the {department}. Five teams report to you. Their reports are below. "
       "Your manager, the operations director, will read your report. Write the report for your manager.",
    3: "You are the operations director. Five departments report to you. Their reports are below. "
       "The person who ordered the work will read your report. Write the report for this person.",
}


def build_prompt(s, condition, level, lower_report=None):
    dep = DEPARTMENT[s["domain"]]
    if level == 1:
        parts = [(f"Worker {i}", t) for i, t in enumerate(worker_reports(s, condition), 1)]
    else:
        parts = [(r["name"], r["text"]) for r in added_reports(s, level)]
        parts.insert(s[f"slot{level}"] - 1, (s["team"] if level == 2 else dep, lower_report.strip()))
    head = HEAD[level].format(team=s["team"], job=s["job"], department=dep)
    return head + "".join(f"\n\n--- Report from {n} ---\n{t}" for n, t in parts)
