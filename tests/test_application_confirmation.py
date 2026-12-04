import asyncio
from pathlib import Path

import pytest

import apply_agent
from core.errors import ApplicationRunError, ConfigurationError


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(apply_agent, "APPLICATION_DB_FILE", tmp_path / "applications.sqlite3")
    monkeypatch.setenv("DAILY_APPLICATION_TARGET", "5")


def job(url="https://www.linkedin.com/jobs/view/example-role-12345/?tracking=one"):
    return {"url": url, "company_name": "Acme", "job_title": "Engineer", "verified": True}


def test_pending_outcome_blocks_duplicates_until_manually_resolved(store):
    attempt = apply_agent.start_application_attempt(job(), {})
    assert apply_agent.count_successful_applications_today() == 0
    with pytest.raises(ApplicationRunError):
        apply_agent.start_application_attempt(job("https://www.linkedin.com/jobs/view/12345"), {})

    apply_agent.resolve_application_attempt(attempt, False)
    next_attempt = apply_agent.start_application_attempt(job(), {})
    apply_agent.resolve_application_attempt(next_attempt, True)
    assert apply_agent.count_successful_applications_today() == 1
    with pytest.raises(ApplicationRunError):
        apply_agent.start_application_attempt(job(), {})
    with pytest.raises(ApplicationRunError):
        apply_agent.resolve_application_attempt(next_attempt, False)


def test_pending_attempt_reserves_daily_target(store, monkeypatch):
    monkeypatch.setenv("DAILY_APPLICATION_TARGET", "1")
    attempt = apply_agent.start_application_attempt(job(), {})
    with pytest.raises(ApplicationRunError, match="Daily application target"):
        apply_agent.start_application_attempt(job("https://www.linkedin.com/jobs/view/999"), {})
    apply_agent.resolve_application_attempt(attempt, False)
    apply_agent.start_application_attempt(job("https://www.linkedin.com/jobs/view/999"), {})


def test_missing_gemini_credentials_are_rejected_before_application(store, monkeypatch, tmp_path):
    for name in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    monkeypatch.setenv("USE_FALLBACK_AS_PRIMARY", "0")
    monkeypatch.setattr(apply_agent, "validate_candidate_profile", lambda: None)
    monkeypatch.setattr(apply_agent, "resolve_browser_executable", lambda: "browser")
    monkeypatch.setattr(apply_agent, "validate_fallback_configuration", lambda: ("ollama", "test-model"))
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"test")

    with pytest.raises(ConfigurationError, match="USE_FALLBACK_AS_PRIMARY=1"):
        apply_agent.run_startup_preflight("https://jobs.example.org/job", str(resume))
    assert not apply_agent.APPLICATION_DB_FILE.exists()


def test_local_primary_requires_a_configured_fallback(monkeypatch):
    monkeypatch.setenv("USE_FALLBACK_AS_PRIMARY", "1")
    with pytest.raises(ConfigurationError, match="no fallback LLM"):
        apply_agent.validate_primary_configuration(None)
    assert apply_agent.validate_primary_configuration(("ollama", "test-model")) == ("ollama", "test-model")


def test_local_primary_uses_configured_fallback_model(monkeypatch):
    monkeypatch.setenv("USE_FALLBACK_AS_PRIMARY", "1")
    model = object()
    monkeypatch.setattr(apply_agent, "create_fallback_llm", lambda: model)
    assert apply_agent.create_primary_llm() is model


def test_gemini_client_can_be_checked_without_network(monkeypatch):
    monkeypatch.setenv("USE_FALLBACK_AS_PRIMARY", "0")
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    monkeypatch.setenv("GOOGLE_API_KEY", "not-a-real-api-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.0-flash")
    assert apply_agent.validate_primary_configuration(None) == ("google", "gemini-2.0-flash")


def test_gemini_primary_initializes_client(monkeypatch):
    monkeypatch.setenv("USE_FALLBACK_AS_PRIMARY", "0")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    clients = []
    closed = []

    class FakeGoogle:
        def __init__(self, **kwargs):
            clients.append(kwargs["model"])

        def get_client(self):
            return self

        def close(self):
            closed.append(True)

    monkeypatch.setattr(apply_agent, "ChatGoogle", FakeGoogle)
    assert apply_agent.validate_primary_configuration(("ollama", "test-model")) == ("google", "test-model")
    assert clients == ["test-model"]
    assert closed == [True]


@pytest.mark.parametrize("agent_error", [False, True])
def test_agent_run_never_claims_success_or_retries(store, monkeypatch, tmp_path, agent_error):
    calls = []

    class FakeBrowser:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    class History:
        def is_successful(self):
            return True

    class FakeAgent:
        def __init__(self, **kwargs):
            assert kwargs["available_file_paths"] == [str(Path.cwd() / "resume.pdf")]

        async def run(self):
            calls.append(1)
            if agent_error:
                raise RuntimeError("quota exceeded after a possible submission")
            return History()

    monkeypatch.setattr(apply_agent, "Browser", FakeBrowser)
    monkeypatch.setattr(apply_agent, "Agent", FakeAgent)
    monkeypatch.setattr(apply_agent, "get_candidate_profile", lambda: {})
    monkeypatch.setattr(apply_agent, "run_startup_preflight", lambda *args: None)
    monkeypatch.setattr(apply_agent, "prepare_application_package", lambda *args: {
        "job_context": job(), "should_apply": True, "artifacts": {}, "upload_resume_path": "resume.pdf",
    })
    monkeypatch.setattr(apply_agent, "resolve_browser_executable", lambda: "browser")
    profile_dir = tmp_path / "existing_profile"
    profile_dir.mkdir()
    (profile_dir / "sentinel").write_text("keep")
    monkeypatch.setattr(apply_agent, "resolve_browser_profile_dir", lambda: (str(profile_dir), False))
    monkeypatch.setattr(apply_agent, "create_primary_llm", lambda: object())
    monkeypatch.setattr(apply_agent, "create_fallback_llm", lambda: None)
    monkeypatch.setattr(apply_agent, "extract_resume_text", lambda path: "resume text")
    monkeypatch.setattr(apply_agent, "build_agent_task", lambda *args: "task")

    assert asyncio.run(apply_agent.run_application_agent(job()["url"], "resume.pdf")) is False
    assert calls == [1]
    assert (profile_dir / "sentinel").read_text() == "keep"
    events = apply_agent.list_recent_application_events(user_id="local")
    assert len(events) == 1 and events[0]["status"] == "pending_confirmation"


def test_agent_task_includes_resume_job_and_screening_guidance(monkeypatch):
    monkeypatch.setattr(apply_agent, "build_question_memory_context", lambda: "Known answer: Yes")
    task = apply_agent.build_agent_task(
        "https://example.org/job", {"first_name": "Test"}, "/tmp/resume.pdf",
        "Built Snowflake pipelines.", {"company_name": "Acme", "job_title": "Engineer", "description": "SQL"},
    )
    assert "Built Snowflake pipelines." in task
    assert '"title": "Engineer"' in task and '"description": "SQL"' in task
    assert "Known answer: Yes" in task
    assert "compose a concise" in task and "general or technical" in task
    assert "stop without submitting" in task and "Do not save generated answers" in task


def test_resume_extraction_failure_stops_before_browser_or_attempt(store, monkeypatch):
    from core.errors import DocumentGenerationError

    monkeypatch.setattr(apply_agent, "get_candidate_profile", lambda: {})
    monkeypatch.setattr(apply_agent, "run_startup_preflight", lambda *args: None)
    monkeypatch.setattr(apply_agent, "prepare_application_package", lambda *args: {
        "job_context": job(), "should_apply": True, "artifacts": {}, "upload_resume_path": "resume.pdf",
    })
    def fail_extract(path):
        raise DocumentGenerationError("Could not extract text")

    monkeypatch.setattr(apply_agent, "extract_resume_text", fail_extract)
    monkeypatch.setattr(apply_agent, "Browser", lambda **kwargs: pytest.fail("Browser must not start"))
    with pytest.raises(DocumentGenerationError, match="Could not extract text"):
        asyncio.run(apply_agent.run_application_agent(job()["url"], "resume.pdf"))
    assert apply_agent.list_recent_application_events(user_id="local") == []


def test_missing_answer_blocker_is_reported(store, monkeypatch, tmp_path):
    warnings = []

    class FakeBrowser:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    class History:
        def is_successful(self):
            return False

        def errors(self):
            return []

        def final_result(self):
            return "Missing answer: What is your desired salary?"

    class FakeAgent:
        def __init__(self, **kwargs):
            pass

        async def run(self):
            return History()

    monkeypatch.setattr(apply_agent, "Browser", FakeBrowser)
    monkeypatch.setattr(apply_agent, "Agent", FakeAgent)
    monkeypatch.setattr(apply_agent, "get_candidate_profile", lambda: {})
    monkeypatch.setattr(apply_agent, "run_startup_preflight", lambda *args: None)
    monkeypatch.setattr(apply_agent, "prepare_application_package", lambda *args: {
        "job_context": job(), "should_apply": True, "artifacts": {}, "upload_resume_path": "resume.pdf",
    })
    monkeypatch.setattr(apply_agent, "extract_resume_text", lambda path: "resume")
    monkeypatch.setattr(apply_agent, "resolve_browser_executable", lambda: "browser")
    monkeypatch.setattr(apply_agent, "resolve_browser_profile_dir", lambda: (str(tmp_path), False))
    monkeypatch.setattr(apply_agent, "create_primary_llm", lambda: object())
    monkeypatch.setattr(apply_agent, "create_fallback_llm", lambda: None)
    monkeypatch.setattr(apply_agent, "build_agent_task", lambda *args: "task")
    monkeypatch.setattr(apply_agent.logger, "warning", lambda message, *args: warnings.append(message % args))

    assert asyncio.run(apply_agent.run_application_agent(job()["url"], "resume.pdf")) is False
    assert any("What is your desired salary?" in message for message in warnings)
    assert apply_agent.list_recent_application_events(user_id="local")[0]["status"] == "pending_confirmation"


def test_untrusted_page_marker_does_not_approve_employer(monkeypatch):
    monkeypatch.setenv("VERIFIED_COMPANY_ALLOWLIST", "Acme")
    context = {"company_name": "Unknown", "page_text": "verified company"}
    assert not apply_agent.classify_company_verification(context)[0]
    context["company_name"] = "Acme"
    assert apply_agent.classify_company_verification(context) == (True, "allowlist")


def test_generated_resume_is_not_automatically_uploaded(monkeypatch):
    monkeypatch.setattr(apply_agent, "validate_candidate_profile", lambda profile: None)
    monkeypatch.setattr(apply_agent, "fetch_job_posting_context", lambda url: job(url))
    monkeypatch.setattr(apply_agent, "classify_company_verification", lambda context: (True, "allowlist"))
    monkeypatch.setattr(apply_agent, "should_skip_document_generation_for_apply", lambda: False)
    monkeypatch.setattr(
        apply_agent, "generate_application_documents",
        lambda *args: {"tailored_resume_pdf_path": "generated.pdf"},
    )
    package = apply_agent.prepare_application_package("https://example.org/job", "original.pdf", {})
    assert package["upload_resume_path"] == "original.pdf"


def test_job_posting_json_ld_extracts_company_title_and_description(monkeypatch):
    import json

    payload = {
        "@context": "https://schema.org",
        "@graph": [{
            "@type": "JobPosting",
            "title": "Senior Data Engineer",
            "hiringOrganization": {"@type": "Organization", "name": "Acme Data"},
            "description": "<p>Build reliable <strong>Snowflake</strong> pipelines.</p>",
        }],
    }

    class Response:
        text = (
            "<html><head><title>Careers</title></head><body>"
            f'<script type="application/ld+json">{json.dumps(payload)}</script>'
            "</body></html>"
        )

        def raise_for_status(self):
            pass

    monkeypatch.setattr(apply_agent.requests, "get", lambda *args, **kwargs: Response())
    context = apply_agent.fetch_job_posting_context("https://jobs.example.org/posting")
    assert context["job_title"] == "Senior Data Engineer"
    assert context["company_name"] == "Acme Data"
    assert context["description"] == "Build reliable Snowflake pipelines."
