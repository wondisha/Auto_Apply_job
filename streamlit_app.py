import os
import subprocess
import sys
from pathlib import Path

import streamlit as st

from apply_agent import (
    ARTIFACTS_ROOT,
    get_candidate_profile,
    list_recent_application_events,
    load_question_memory,
    load_job_urls,
    resolve_application_attempt,
    rank_job_urls,
    save_question_memory,
)
from core.discovery import parse_job_urls


st.set_page_config(page_title="Auto Apply Job", layout="wide")

if st.get_option("server.address") not in {"127.0.0.1", "::1"}:
    st.error("This single-user app must bind to a loopback address. Run it from the repository directory.")
    st.stop()


APP_ROOT = Path(__file__).resolve().parent


def get_default_resume_path():
    resume_path = Path(os.getenv("RESUME_PATH", "wondi.pdf")).expanduser()
    return str(resume_path if resume_path.is_absolute() else APP_ROOT / resume_path)


def run_cli_command(arguments):
    command = [sys.executable, str(APP_ROOT / "apply_agent.py"), *arguments]
    completed = subprocess.run(
        command,
        cwd=str(APP_ROOT),
        capture_output=True,
        text=True,
    )
    return completed, command


def render_command_result(result, command):
    st.code(" ".join(command), language="powershell")
    if result.returncode == 0:
        st.success("Command completed successfully.")
    else:
        st.warning(
            f"Command exited with code {result.returncode}. Application runs remain unconfirmed until "
            "you review the outcome in Recent Applications."
        )

    if result.stdout.strip():
        st.text_area("Standard output", result.stdout, height=240)
    if result.stderr.strip():
        st.text_area("Standard error", result.stderr, height=180)


def render_dashboard():
    st.subheader("Recent Applications")
    events = list_recent_application_events(limit=50)
    if not events:
        st.info("No structured application events recorded yet.")
        return

    table_rows = []
    for event in events:
        table_rows.append(
            {
                "ID": event["id"],
                "Timestamp": event["timestamp"],
                "Status": event["status"],
                "Company": event["company_name"],
                "Role": event["job_title"],
                "URL": event["url"],
                "Name approved": "Yes" if event["verified"] else "No",
                "Reason": event["reason"] or "",
            }
        )
    st.dataframe(table_rows, use_container_width=True)
    pending = list_recent_application_events(limit=1000, user_id="local", status="pending_confirmation")
    if pending:
        st.subheader("Resolve pending applications")
        st.warning("Check the employer's site or confirmation email first. Do not retry an uncertain submission.")
        choices = {item["id"]: item for item in pending}
        with st.form("resolve_application"):
            attempt_id = st.selectbox(
                "Application attempt",
                choices,
                format_func=lambda value: (
                    f"{value}: {choices[value]['company_name']} / {choices[value]['job_title']} "
                    f"({choices[value]['url']})"
                ),
            )
            outcome = st.radio("Verified outcome", ["Submitted", "Not submitted"])
            checked = st.checkbox("I checked the employer's application status or confirmation.")
            if st.form_submit_button("Save verified outcome"):
                if not checked:
                    st.error("Check the employer's status before resolving this attempt.")
                else:
                    resolve_application_attempt(attempt_id, outcome == "Submitted")
                    st.rerun()


def render_discovery():
    st.subheader("Discover and Rank Jobs")
    default_resume = get_default_resume_path()
    source = st.radio("Job source", ["LinkedIn search", "Paste links from any job portal"], horizontal=True)
    if source == "LinkedIn search":
        query = st.text_input("Job search query", value="data engineer")
        location = st.text_input("Location", value="Texas")
        raw_urls = None
    else:
        st.caption(
            "Paste public job-posting URLs from Indeed, Glassdoor, Mercor, company career sites, "
            "or another portal, one per line. This does not scrape portal search pages."
        )
        raw_urls = st.text_area("Job posting URLs", placeholder="https://example.com/jobs/123\nhttps://example.org/careers/456")
    resume_path = st.text_input("Resume path", value=default_resume)

    if st.button("Preview ranked jobs", key="preview_jobs"):
        try:
            if raw_urls is None:
                job_urls = load_job_urls(
                    None, None, job_search_query=query, job_search_location=location,
                    job_search_portal="linkedin",
                )
            else:
                job_urls = parse_job_urls(raw_urls)
            ranked_jobs = rank_job_urls(job_urls, resume_path, get_candidate_profile())
            st.dataframe(
                [
                    {
                        "Eligible": "Yes" if item["eligible"] else "No",
                        "Score": item["score"],
                        "Company": item["job_context"].get("company_name", "Unknown Company"),
                        "Role": item["job_context"].get("job_title", item["url"]),
                        "Reason": "; ".join(item["reasons"]),
                        "URL": item["url"],
                    }
                    for item in ranked_jobs
                ],
                use_container_width=True,
            )
            eligible = sum(item["eligible"] for item in ranked_jobs)
            if eligible:
                st.success(f"{eligible} of {len(ranked_jobs)} jobs qualified.")
            else:
                st.warning(
                    "No jobs qualified. Check each row's reason. Add independently checked employer names "
                    "to VERIFIED_COMPANY_ALLOWLIST in .env, or confirm the posting page is accessible."
                )
        except Exception as exc:
            st.error(str(exc))


def render_documents():
    st.subheader("Generate Prep Pack")
    default_resume = get_default_resume_path()
    job_url = st.text_input("Job URL", value="https://www.linkedin.com/jobs/view/senior-data-engineer-at-hcltech-4414046431")
    resume_path = st.text_input("Resume path", value=default_resume, key="docs_resume_path")

    if st.button("Generate artifacts"):
        try:
            result, command = run_cli_command(["--generate-docs-only", "--job-url", job_url, "--resume", resume_path])
            render_command_result(result, command)
            st.caption(f"Artifacts root: {ARTIFACTS_ROOT}")
        except Exception as exc:
            st.error(str(exc))


def render_run_controls():
    st.subheader("Run Application Flows")
    default_resume = get_default_resume_path()
    single_job_url = st.text_input(
        "Single job URL",
        value="https://www.linkedin.com/jobs/view/senior-data-engineer-at-hcltech-4414046431",
    )
    batch_file = st.text_input("Batch file path", value=str((APP_ROOT / "jobs.txt").resolve()))
    resume_path = st.text_input("Resume path", value=default_resume, key="run_resume_path")

    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Run preflight"):
            result, command = run_cli_command(["--preflight", "--job-url", single_job_url, "--resume", resume_path])
            render_command_result(result, command)
    with col2:
        if st.button("Apply single job"):
            result, command = run_cli_command(["--job-url", single_job_url, "--resume", resume_path])
            render_command_result(result, command)
    with col3:
        if st.button("Run batch apply"):
            result, command = run_cli_command(["--job-urls-file", batch_file, "--resume", resume_path])
            render_command_result(result, command)


def render_question_memory():
    st.subheader("Screening Answer Memory")
    current_memory = load_question_memory()
    if current_memory:
        st.dataframe(
            [
                {"Question": item["question"], "Answer": item["answer"], "Source": item["source"], "Updated": item["updated_at"]}
                for item in sorted(current_memory.values(), key=lambda entry: entry["question"].lower())
            ],
            use_container_width=True,
        )
    else:
        st.info("No saved screening answers yet.")

    with st.form("question_memory_form"):
        question = st.text_input("Question")
        answer = st.text_input("Answer")
        submitted = st.form_submit_button("Save answer")
        if submitted:
            if not question.strip() or not answer.strip():
                st.error("Question and answer are required.")
            else:
                save_question_memory(question, answer, source="streamlit-app")
                st.success("Saved screening answer.")


def render_candidate_profile():
    st.subheader("Candidate Profile Snapshot")
    st.json(get_candidate_profile())


st.title("Auto Apply Job App")
st.caption("Lightweight dashboard for discovery, prep generation, application history, and screening-answer memory.")

dashboard_tab, discovery_tab, docs_tab, run_tab, memory_tab, profile_tab = st.tabs(
    ["Dashboard", "Discover", "Prep Pack", "Run", "Question Memory", "Profile"]
)

with dashboard_tab:
    render_dashboard()

with discovery_tab:
    render_discovery()

with docs_tab:
    render_documents()

with run_tab:
    render_run_controls()

with memory_tab:
    render_question_memory()

with profile_tab:
    render_candidate_profile()