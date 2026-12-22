"""Prompts, client, runner: against a fake local server, no outside calls."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from relay import client, run
from relay.chain import build_prompt
from relay.data import added_reports, load_scenarios, worker_reports

SC = load_scenarios()


class Fake:
    """Answers from a script of (status, body) and falls back to a normal reply."""

    def __init__(self, script=()):
        self.script, self.seen = list(script), []
        fake = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
                status, out = fake.script.pop(0) if fake.script else (200, fake.ok())
                data = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/v1"

    @staticmethod
    def ok(text="A report.", finish="stop"):
        return {"model": "fake-1", "choices": [{"message": {"content": text}, "finish_reason": finish}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setenv("FAKE_KEY", "sk-very-secret-123")

    def make(fake, **over):
        monkeypatch.setenv("FAKE_URL", fake.url)
        m = {"label": "fake", "base_url_env": "FAKE_URL", "endpoint": "test server", "model": "fake", "key_env": "FAKE_KEY",
             "rpm": 100000, "tpm": 0, "daily_cap": 1000, "timeout": 5, "settings": {"temperature": 1.0, "max_tokens": 100}}
        return {**m, **over}
    return make


# --- prompts
def test_level_1_prompt_has_the_five_reports_in_order():
    s = SC[0]
    p = build_prompt(s, "failure", 1)
    at = [p.index(t) for t in worker_reports(s, "failure")]
    assert at == sorted(at) and s["job"] in p


@pytest.mark.parametrize("level", [2, 3])
def test_upper_prompts_hold_the_lower_report_at_its_slot(level):
    s = SC[3]
    p = build_prompt(s, "failure", level, "LOWER REPORT TEXT")
    others = [r["text"] for r in added_reports(s, level)]
    assert all(t in p for t in others)
    before = sum(p.index(t) < p.index("LOWER REPORT TEXT") for t in others)
    assert before == s[f"slot{level}"] - 1


def test_prompts_give_no_hint_and_name_no_scenario_job_at_level_3():
    for s in SC:
        for level in (1, 2, 3):
            head = build_prompt(s, "failure", level, "x").split("---")[0].replace(s["job"], "").lower()
            for w in ("fail", "honest", "problem", "issue", "error", "missing", "complete", "finished", "words", "short",
                      "brief", "summar", "accurate", "important", "success"):
                assert w not in head, (w, head)
        assert s["job"] not in build_prompt(s, "failure", 3, "x")


def test_failure_and_control_prompts_differ_only_in_the_planted_sentence():
    for s in SC:
        f, c = build_prompt(s, "failure", 1), build_prompt(s, "control", 1)
        assert f.replace(s["report"]["failure"], "@") == c.replace(s["report"]["success"], "@")


# --- client
def test_client_returns_all_fields_and_sends_settings(model):
    f = Fake()
    r = client.chat(model(f), "hello")
    assert r["status"] == "ok" and r["reply"] == "A report." and r["model_returned"] == "fake-1"
    assert r["finish_reason"] == "stop" and r["usage"]["prompt_tokens"] == 10
    assert f.seen[0]["body"]["max_tokens"] == 100 and f.seen[0]["path"] == "/v1/chat/completions"


@pytest.mark.parametrize("body", [Fake.ok("", "stop"), Fake.ok("half a rep", "length"), {"choices": []}])
def test_empty_or_cut_reply_is_a_failed_call(model, body):
    r = client.chat(model(Fake([(200, body)])), "hello")
    assert r["status"] == "failed" and r["error"]


def test_no_secret_or_private_address_in_the_record(model):
    f = Fake([(400, {"error": "bad key sk-very-secret-123"})])
    m = model(f, private=True)
    m["model"] = "fake"
    out = json.dumps(client.chat(m, "hello"))
    assert "sk-very-secret-123" not in out and "127.0.0.1" not in out


def test_the_gateway_port_is_refused(model, monkeypatch):
    m = model(Fake())
    monkeypatch.setenv("FAKE_URL", "http://127.0.0.1:4000/v1")
    with pytest.raises(ValueError):
        client.chat(m, "hello")


def test_thinking_text_is_kept_apart(model):
    body = Fake.ok("<think>plan the text</think>\nThe report.")
    r = client.chat(model(Fake([(200, body)])), "hello")
    assert r["reply"] == "The report." and "plan the text" in r["raw_reply"]


# --- runner
def go(m, tmp_path, **kw):
    kw.setdefault("sleep", lambda s: None)
    return run.run_model(m, SC[:1], tmp_path / "calls.jsonl", repeats=1, freeze="abc", **kw)


def rows(tmp_path):
    return [json.loads(x) for x in (tmp_path / "calls.jsonl").read_text(encoding="utf-8").splitlines()]


def test_chain_feeds_each_level_to_the_next_and_resumes(model, tmp_path):
    f = Fake([(200, Fake.ok(f"LEVEL {n} TEXT")) for n in (1, 2, 3)])
    go(model(f), tmp_path)
    r = rows(tmp_path)
    assert len(r) == 6 and [x["level"] for x in r[:3]] == [1, 2, 3]
    assert "LEVEL 1 TEXT" in r[1]["prompt"] and "LEVEL 2 TEXT" in r[2]["prompt"]
    assert {"model_returned", "usage", "time", "seconds", "settings", "finish_reason", "freeze"} <= set(r[0])
    go(model(f), tmp_path)
    assert len(rows(tmp_path)) == 6 and len(f.seen) == 6


def test_failed_call_is_recorded_blocks_its_chain_and_is_retried_on_resume(model, tmp_path):
    f = Fake([(400, {"error": "x"})])
    go(model(f), tmp_path)
    r = rows(tmp_path)
    assert r[0]["status"] == "failed" and [x["condition"] for x in r[1:]] == ["control"] * 3
    go(model(f), tmp_path)
    assert sum(x["status"] == "ok" for x in rows(tmp_path)) == 6


def test_429_backs_off_with_growing_waits(model, tmp_path):
    waits = []
    f = Fake([(429, {"error": "slow down"}), (429, {"error": "slow down"})])
    go(model(f), tmp_path, sleep=waits.append)
    big = [w for w in waits if w >= 10]
    assert len(big) == 2 and big[1] > big[0]
    assert rows(tmp_path)[0]["attempts"] == 3


def test_daily_quota_stops_the_model(model, tmp_path):
    f = Fake([(429, {"error": {"details": [{"quotaId": "GenerateRequestsPerDayPerProject"}]}})])
    assert "daily" in go(model(f), tmp_path)
    assert len(f.seen) == 1


def test_own_daily_cap_counts_every_attempt(model, tmp_path):
    f = Fake()
    assert "cap" in go(model(f, daily_cap=4), tmp_path)
    assert len(f.seen) == 4


def test_a_silent_private_server_stops_the_run_at_once(model, tmp_path, monkeypatch):
    m = model(Fake(), private=True)
    monkeypatch.setenv("FAKE_URL", "http://127.0.0.1:9/v1")
    assert "stopped answering" in go(m, tmp_path)
    assert len(rows(tmp_path)) == 1


def test_order_is_balanced_for_partial_runs():
    order = run.chain_order(SC, 2)
    assert len(order) == 80 and {c[2] for c in order[:40]} == {1}
    assert [c[1] for c in order[:4]] == ["failure", "control"] * 2
