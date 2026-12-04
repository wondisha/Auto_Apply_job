import apply_agent


def job(url):
    return {
        "url": url,
        "company_name": "Acme",
        "job_title": "Engineer",
        "description": "Build systems.",
        "page_text": "Build systems.",
    }


def test_different_postings_do_not_overwrite_artifacts(monkeypatch, tmp_path):
    monkeypatch.setattr(apply_agent, "ARTIFACTS_ROOT", tmp_path)
    first = apply_agent.build_artifact_paths(job("https://jobs.example.org/1"))
    legacy = first["artifact_dir"].parent / "acme-engineer"
    legacy.mkdir()
    (legacy / "tailored_resume.html").write_text("legacy", encoding="utf-8")
    first["tailored_resume_html_path"].write_text("first", encoding="utf-8")

    second = apply_agent.build_artifact_paths(job("https://jobs.example.org/2"))
    second["tailored_resume_html_path"].write_text("second", encoding="utf-8")

    assert first["artifact_dir"] != second["artifact_dir"]
    assert first["tailored_resume_html_path"].read_text(encoding="utf-8") == "first"
    assert second["tailored_resume_html_path"].read_text(encoding="utf-8") == "second"
    assert (legacy / "tailored_resume.html").read_text(encoding="utf-8") == "legacy"


def test_linkedin_variants_share_artifact_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(apply_agent, "ARTIFACTS_ROOT", tmp_path)
    first = apply_agent.build_artifact_paths(
        job("https://www.linkedin.com/jobs/view/engineer-12345/?tracking=one")
    )
    second = apply_agent.build_artifact_paths(job("https://www.linkedin.com/jobs/view/12345"))
    assert first["artifact_dir"] == second["artifact_dir"]


def test_interview_only_does_not_report_old_resume_as_new(monkeypatch, tmp_path):
    monkeypatch.setattr(apply_agent, "ARTIFACTS_ROOT", tmp_path)
    monkeypatch.setattr(apply_agent, "extract_resume_text", lambda path: "resume")
    monkeypatch.setattr(apply_agent, "analyze_resume_gaps", lambda *args: {})
    monkeypatch.setattr(apply_agent, "render_gap_analysis_markdown", lambda *args: "gaps")
    monkeypatch.setattr(apply_agent, "render_follow_up_markdown", lambda *args: "follow up")
    monkeypatch.setattr(apply_agent, "generate_ollama_text", lambda *args, **kwargs: "interview notes")
    monkeypatch.setattr(apply_agent, "should_generate_interview_prep_only", lambda: True)
    context = job("https://jobs.example.org/1")
    paths = apply_agent.build_artifact_paths(context)
    paths["tailored_resume_html_path"].write_text("old resume", encoding="utf-8")

    result = apply_agent.generate_application_documents(context, tmp_path / "resume.pdf", {})

    assert result["tailored_resume_html_path"] is None
    assert result["tailored_resume_pdf_path"] is None
    assert paths["tailored_resume_html_path"].read_text(encoding="utf-8") == "old resume"
    assert paths["interview_prep_path"].read_text(encoding="utf-8") == "interview notes"
