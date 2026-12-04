from pathlib import Path
from io import BytesIO

import pytest
import streamlit as st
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
        next(checkbox for checkbox in app.checkbox if checkbox.label.startswith("I checked")).check()
        next(button for button in app.button if button.label == "Save verified outcome").click().run()
        assert not app.exception
        assert apply_agent.count_successful_applications_today() == 1
        assert apply_agent.list_recent_application_events(user_id="local")[0]["id"] == attempt
    finally:
        config.set_option("server.address", old_address)


def test_discovery_tab_previews_pasted_portal_urls(monkeypatch, tmp_path):
    seen = []
    def legacy_uploader(label, type, key, on_change):
        return st.session_state.setdefault(key, BytesIO(b"%PDF-1.4 test"))

    monkeypatch.setattr(st, "file_uploader", legacy_uploader)
    monkeypatch.setattr(apply_agent, "extract_resume_text", lambda path: "resume")
    monkeypatch.setattr(apply_agent, "get_candidate_profile", lambda: {})
    def rank(urls, resume, profile, search_query=None):
        seen.append((Path(resume).read_bytes(), search_query))
        return [
            {
                "url": url,
                "eligible": False,
                "score": -1,
                "job_context": {"company_name": "Acme", "job_title": "Engineer"},
                "reasons": ["employer is not on the user-approved allowlist"],
            }
            for url in urls
        ]
    monkeypatch.setattr(apply_agent, "rank_job_urls", rank)
    old_address = config.get_option("server.address")
    try:
        config.set_option("server.address", "127.0.0.1")
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py")).run()
        app.radio[0].set_value("Paste links from any job portal").run()
        next(field for field in app.text_input if field.label == "Job search query / profession").input("nurse").run()
        app.text_area[0].input("https://www.indeed.com/viewjob?jk=abc\nhttps://www.mercor.com/jobs/123").run()
        next(button for button in app.button if button.label == "Preview ranked jobs").click().run()
        assert not app.exception
        assert app.dataframe
        assert app.warning and "No jobs qualified" in app.warning[-1].value
        assert seen == [(b"%PDF-1.4 test", "nurse")]
    finally:
        config.set_option("server.address", old_address)


def test_temporary_resume_validation_and_cleanup(monkeypatch):
    seen = []
    monkeypatch.setattr(streamlit_app, "extract_resume_text", lambda path: seen.append(path.read_bytes()))
    with streamlit_app.temporary_resume(BytesIO(b"%PDF-1.4 sample")) as resume:
        assert Path(resume).is_file()
    assert not Path(resume).exists()
    assert seen == [b"%PDF-1.4 sample"]
    with pytest.raises(ValueError, match="Upload a PDF"):
        with streamlit_app.temporary_resume(None):
            pass
    with pytest.raises(ValueError, match="valid PDF"):
        with streamlit_app.temporary_resume(BytesIO(b"not pdf")):
            pass
    with pytest.raises(ValueError, match="20 MB"):
        with streamlit_app.temporary_resume(BytesIO(b"%PDF-" + b"x" * streamlit_app.MAX_RESUME_BYTES)):
            pass


def test_temporary_resume_cleans_up_on_error(monkeypatch):
    monkeypatch.setattr(streamlit_app, "extract_resume_text", lambda path: "resume")
    with pytest.raises(RuntimeError):
        with streamlit_app.temporary_resume(BytesIO(b"%PDF-1.4 sample")) as resume:
            raise RuntimeError("error while using resume")
    assert not Path(resume).exists()


def test_run_uses_uploaded_resume_and_requires_matching_profile(monkeypatch):
    session = {"candidate_resume": BytesIO(b"%PDF-1.4 example"), "profile_matches_resume": False}
    monkeypatch.setattr(streamlit_app.st, "session_state", session)
    monkeypatch.setattr(streamlit_app, "extract_resume_text", lambda path: "resume")
    seen = []

    def run(arguments):
        resume_path = Path(arguments[-1])
        assert resume_path.read_bytes() == b"%PDF-1.4 example"
        seen.append(resume_path)
        return "result", arguments

    monkeypatch.setattr(streamlit_app, "run_cli_command", run)
    with pytest.raises(ValueError, match="candidate profile"):
        streamlit_app.run_with_resume(["--job-url", "https://example.org/job"])
    assert not seen
    session["profile_matches_resume"] = True
    result, command = streamlit_app.run_with_resume(["--job-url", "https://example.org/job"])
    assert result == "result" and command[-2] == "--resume"
    assert not seen[0].exists()
