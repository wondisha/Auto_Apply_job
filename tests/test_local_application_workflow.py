import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import apply_agent
from core.errors import ApplicationRunError


@pytest.fixture
def job_site():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            company = "Acme" if self.path == "/approved" else "Other Company"
            posting = {
                "@type": "JobPosting",
                "title": "Engineer",
                "hiringOrganization": {"name": company},
                "description": "Build reliable systems.",
            }
            body = (
                "<html><title>Careers</title>"
                f'<script type="application/ld+json">{json.dumps(posting)}</script></html>'
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture
def local_workflow(monkeypatch, tmp_path):
    for key, value in {
        "CANDIDATE_FIRST_NAME": "Test",
        "CANDIDATE_LAST_NAME": "Candidate",
        "CANDIDATE_EMAIL": "test@example.org",
        "CANDIDATE_PHONE": "555-0100",
        "CANDIDATE_LOCATION": "Test City",
        "CANDIDATE_SPONSORSHIP_NEEDED": "No",
        "CANDIDATE_LINKEDIN_URL": "",
        "CANDIDATE_GITHUB_URL": "",
        "REQUIRE_VERIFIED_COMPANY": "1",
        "VERIFIED_COMPANY_ALLOWLIST": "Acme",
        "DAILY_APPLICATION_TARGET": "5",
        "SKIP_DOCUMENT_GENERATION_ON_APPLY": "1",
        "USE_FALLBACK_AS_PRIMARY": "1",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(apply_agent, "APPLICATION_DB_FILE", tmp_path / "applications.sqlite3")
    monkeypatch.setattr(apply_agent, "STATUS_FILE", tmp_path / "status.json")
    monkeypatch.setattr(apply_agent, "QUESTION_MEMORY_FILE", tmp_path / "answers.json")
    monkeypatch.setattr(apply_agent, "resolve_browser_executable", lambda: "fake-browser")
    monkeypatch.setattr(apply_agent, "resolve_browser_profile_dir", lambda: (str(tmp_path), False))
    monkeypatch.setattr(apply_agent, "validate_fallback_configuration", lambda: ("ollama", "test-model"))
    monkeypatch.setattr(apply_agent, "create_primary_llm", lambda: object())
    monkeypatch.setattr(apply_agent, "extract_resume_text", lambda path: "Built reliable systems with Python.")
    def unexpected_fallback():
        pytest.fail("The primary model must not also be configured as its own fallback")

    monkeypatch.setattr(apply_agent, "create_fallback_llm", unexpected_fallback)

    class FakeBrowser:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    monkeypatch.setattr(apply_agent, "Browser", FakeBrowser)
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"test resume; documents are not generated")
    return resume


@pytest.mark.parametrize("agent_fails", [False, True])
def test_local_posting_attempt_requires_confirmation_and_blocks_retry(
    job_site, local_workflow, monkeypatch, agent_fails
):
    calls = []

    class History:
        def is_successful(self):
            return True

    class FakeAgent:
        def __init__(self, **kwargs):
            assert kwargs["available_file_paths"] == [str(local_workflow)]
            assert kwargs["fallback_llm"] is None
            assert "Built reliable systems with Python." in kwargs["task"]
            assert "Build reliable systems." in kwargs["task"]

        async def run(self):
            events = apply_agent.list_recent_application_events(user_id="local")
            assert len(events) == 1 and events[0]["status"] == "pending_confirmation"
            calls.append(1)
            if agent_fails:
                raise RuntimeError("The outcome of this simulated run is unknown")
            return History()

    monkeypatch.setattr(apply_agent, "Agent", FakeAgent)
    url = f"{job_site}/approved"
    assert asyncio.run(apply_agent.run_application_agent(url, str(local_workflow))) is False
    event = apply_agent.list_recent_application_events(user_id="local")[0]
    assert (event["company_name"], event["job_title"], event["status"]) == (
        "Acme", "Engineer", "pending_confirmation"
    )
    with pytest.raises(ApplicationRunError, match="confirmed or unresolved"):
        asyncio.run(apply_agent.run_application_agent(url, str(local_workflow)))
    assert calls == [1]
    apply_agent.resolve_application_attempt(event["id"], submitted=True)
    assert apply_agent.count_successful_applications_today() == 1
    with pytest.raises(ApplicationRunError, match="confirmed or unresolved"):
        asyncio.run(apply_agent.run_application_agent(url, str(local_workflow)))
    assert calls == [1]


def test_local_unapproved_employer_is_not_sent_to_agent(job_site, local_workflow, monkeypatch):
    def unexpected_agent(**kwargs):
        pytest.fail("An unapproved employer must not reach the application agent")

    monkeypatch.setattr(apply_agent, "Agent", unexpected_agent)
    assert asyncio.run(
        apply_agent.run_application_agent(f"{job_site}/unapproved", str(local_workflow))
    ) is False
    events = apply_agent.list_recent_application_events(user_id="local")
    assert len(events) == 1
    assert (events[0]["company_name"], events[0]["status"]) == ("Other Company", "skipped")
    assert apply_agent.count_daily_attempts(("pending_confirmation", "success")) == 0
