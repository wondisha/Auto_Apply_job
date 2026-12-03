from pathlib import Path

from streamlit import config
from streamlit.testing.v1 import AppTest

import apply_agent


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
