import asyncio
import json
import os
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest
from browser_use import Browser as BrowserSession
from browser_use.browser.watchdogs.local_browser_watchdog import LocalBrowserWatchdog

import apply_agent


pytestmark = pytest.mark.browser_e2e


class LocalApplicationSite:
    def __init__(self):
        self.submissions = []
        self.submitted = threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/posting":
                    posting = {
                        "@type": "JobPosting",
                        "title": "Test Engineer",
                        "hiringOrganization": {"@type": "Organization", "name": "Local Test Co"},
                        "description": "Complete the local test application.",
                    }
                    body = (
                        "<html><title>Local Test Co Careers</title>"
                        f'<script type="application/ld+json">{json.dumps(posting)}</script></html>'
                    ).encode()
                    self._respond(body)
                    return

                if self.path == "/apply":
                    body = b"""<!doctype html>
                    <html><body><h1>Local Test Application</h1>
                    <form method="post" action="/submit">
                      <label>First name <input name="first_name" required></label>
                      <label>Email <input name="email" type="email" required></label>
                      <button type="submit">Submit test application</button>
                    </form></body></html>"""
                    self._respond(body)
                    return

                self._respond(b"Not found", status=404)

            def do_POST(self):
                if self.path != "/submit":
                    self._respond(b"Not found", status=404)
                    return
                size = int(self.headers.get("Content-Length", "0"))
                owner.submissions.append(parse_qs(self.rfile.read(size).decode("utf-8")))
                owner.submitted.set()
                self._respond(b"Local test submission received")

            def _respond(self, body, status=200):
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()


@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_E2E") != "1",
    reason="Set RUN_BROWSER_E2E=1 to run the real local-browser integration test.",
)
def test_real_browser_submits_only_to_local_mock_site(monkeypatch, tmp_path):
    browser_executable = (
        shutil.which("google-chrome")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
        or shutil.which("chrome")
        or LocalBrowserWatchdog._find_installed_browser_path()
    )
    if not browser_executable:
        pytest.fail("Browser E2E requires Chrome or Chromium; install it before running this test.")

    with LocalApplicationSite() as site:
        for key, value in {
            "CANDIDATE_FIRST_NAME": "Test",
            "CANDIDATE_LAST_NAME": "Candidate",
            "CANDIDATE_EMAIL": "test@example.org",
            "CANDIDATE_PHONE": "555-0100",
            "CANDIDATE_LOCATION": "Local Test City",
            "CANDIDATE_SPONSORSHIP_NEEDED": "No",
            "CANDIDATE_LINKEDIN_URL": "",
            "CANDIDATE_GITHUB_URL": "",
            "REQUIRE_VERIFIED_COMPANY": "1",
            "VERIFIED_COMPANY_ALLOWLIST": "Local Test Co",
            "DAILY_APPLICATION_TARGET": "1",
            "SKIP_DOCUMENT_GENERATION_ON_APPLY": "1",
            "USE_FALLBACK_AS_PRIMARY": "1",
            "FALLBACK_LLM_PROVIDER": "ollama",
            "FALLBACK_LLM_MODEL": "test-model",
            "BROWSER_USE_DISABLE_EXTENSIONS": "1",
        }.items():
            monkeypatch.setenv(key, value)

        monkeypatch.setattr(
            apply_agent, "APPLICATION_DB_FILE", tmp_path / "applications.sqlite3"
        )
        monkeypatch.setattr(apply_agent, "STATUS_FILE", tmp_path / "status.json")
        monkeypatch.setattr(
            apply_agent, "QUESTION_MEMORY_FILE", tmp_path / "question-memory.json"
        )
        monkeypatch.setattr(apply_agent, "ARTIFACTS_ROOT", tmp_path / "artifacts")
        monkeypatch.setattr(apply_agent, "resolve_browser_executable", lambda: browser_executable)
        monkeypatch.setattr(
            apply_agent,
            "resolve_browser_profile_dir",
            lambda: (str(tmp_path / "browser-profile"), False),
        )
        monkeypatch.setattr(apply_agent, "validate_ollama_runtime", lambda model: None)
        monkeypatch.setattr(apply_agent, "create_primary_llm", lambda: object())
        monkeypatch.setattr(apply_agent, "extract_resume_text", lambda path: "Local test resume.")

        class LocalFormAgent:
            def __init__(self, **kwargs):
                self.browser = kwargs["browser"]

            async def run(self):
                await self.browser.start()
                await self.browser.navigate_to(f"{site.base_url}/apply")
                page = await self.browser.get_current_page()
                assert page is not None
                first_name = await page.get_elements_by_css_selector(
                    'input[name="first_name"]'
                )
                email = await page.get_elements_by_css_selector('input[name="email"]')
                submit = await page.get_elements_by_css_selector('button[type="submit"]')
                assert len(first_name) == len(email) == len(submit) == 1
                await first_name[0].fill("Test")
                await email[0].fill("test@example.org")
                await submit[0].click()
                assert await asyncio.to_thread(site.submitted.wait, 5), (
                    "The local browser did not submit the mock application."
                )
                class SuccessfulHistory:
                    def is_successful(self):
                        return True

                return SuccessfulHistory()

        def real_browser(**kwargs):
            return BrowserSession(
                **kwargs,
                chromium_sandbox=False,
                enable_default_extensions=False,
                allowed_domains=["127.0.0.1"],
            )

        monkeypatch.setattr(apply_agent, "Browser", real_browser)
        monkeypatch.setattr(apply_agent, "Agent", LocalFormAgent)
        monkeypatch.setattr(apply_agent, "create_fallback_llm", lambda: None)

        resume_path = tmp_path / "synthetic-resume.pdf"
        resume_path.write_bytes(b"synthetic test resume")
        result = asyncio.run(
            apply_agent.run_application_agent(
                f"{site.base_url}/posting", str(resume_path)
            )
        )

        assert result is False
        assert site.submissions == [
            {"first_name": ["Test"], "email": ["test@example.org"]}
        ]
        events = apply_agent.list_recent_application_events(user_id="local")
        assert len(events) == 1
        assert events[0]["status"] == "pending_confirmation"
        assert events[0]["url"] == f"{site.base_url}/posting"
