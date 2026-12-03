from pathlib import Path

from streamlit import config
from streamlit.testing.v1 import AppTest

import apply_agent
import streamlit_app


def test_dashboard_resolves_pending_attempt(monkeypatch, tmp_path):
    monkeypatch.setattr(apply_agent, "APPLICATION_DB_FILE", tmp_path / "applications.sqlite3")
    monkeypatch.setattr(apply_agent, "QUESTION_MEMORY_FILE", tmp_path / "memory.json")
    attempt = apply_agent.start_application_attempt(
        {"url": "https://example.org/job", "company_name": "Acme", "job_title": "Engineer"}, {}
    )
    old_address = config.get_option("server.address")
    try:
        config.set_option("server.address", "127.0.0.1")
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py")).run()
        assert not app.exception
        app.checkbox[0].check()
        next(button for button in app.button if button.label == "Save verified outcome").click().run()
        assert not app.exception
        assert apply_agent.count_successful_applications_today() == 1
        assert apply_agent.list_recent_application_events(user_id="local")[0]["id"] == attempt
    finally:
        config.set_option("server.address", old_address)


def test_discovery_tab_previews_pasted_portal_urls(monkeypatch, tmp_path):
    resume = tmp_path / "resume-fixture.pdf"
    resume.write_bytes(b"test")
    monkeypatch.setenv("RESUME_PATH", str(resume))
    monkeypatch.setattr(apply_agent, "get_candidate_profile", lambda: {})
    monkeypatch.setattr(
        apply_agent,
        "rank_job_urls",
        lambda urls, resume, profile: [
            {
                "url": url,
                "eligible": False,
                "score": -1,
                "job_context": {"company_name": "Acme", "job_title": "Engineer"},
                "reasons": ["employer is not on the user-approved allowlist"],
            }
            for url in urls
        ],
    )
    old_address = config.get_option("server.address")
    try:
        config.set_option("server.address", "127.0.0.1")
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py")).run()
        app.radio[0].set_value("Paste links from any job portal").run()
        app.text_area[0].input("https://www.indeed.com/viewjob?jk=abc\nhttps://www.mercor.com/jobs/123").run()
        next(button for button in app.button if button.label == "Preview ranked jobs").click().run()
        assert not app.exception
        assert app.dataframe
        assert app.warning and "No jobs qualified" in app.warning[-1].value
    finally:
        config.set_option("server.address", old_address)
