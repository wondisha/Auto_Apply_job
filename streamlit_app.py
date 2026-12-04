from contextlib import contextmanager
import subprocess
import sys
import tempfile
from pathlib import Path

import streamlit as st

from apply_agent import (
    ARTIFACTS_ROOT,
    get_candidate_profile,
    list_recent_application_events,
    load_question_memory,
    load_job_urls,
    extract_resume_text,
    resolve_application_attempt,
    rank_job_contexts,
    rank_job_urls,
    save_question_memory,
)
from core.discovery import parse_job_urls
from core.config import get_search_result_limit
from core.errors import ConfigurationError
from core.recent_discovery import discover_recent, parse_boards


st.set_page_config(page_title="Auto Apply Job", layout="wide")

if st.get_option("server.address") not in {"127.0.0.1", "::1"}:
    st.error("This single-user app must bind to a loopback address. Run it from the repository directory.")
    st.stop()


APP_ROOT = Path(__file__).resolve().parent
MAX_RESUME_BYTES = 20 * 1024 * 1024


@contextmanager
def temporary_resume(uploaded_resume):
    if uploaded_resume is None:
        raise ConfigurationError("Upload a PDF resume before running this action.")
    content = uploaded_resume.getvalue()
    if len(content) > MAX_RESUME_BYTES:
        raise ConfigurationError("The PDF resume must be 20 MB or smaller.")
    if not content or not content.startswith(b"%PDF-"):
        raise ConfigurationError("The uploaded file must be a valid PDF resume.")
    with tempfile.TemporaryDirectory(prefix="auto-apply-resume-") as directory:
        path = Path(directory) / "resume.pdf"
        path.write_bytes(content)
        try:
            extract_resume_text(path)
        except Exception as exc:
            raise ConfigurationError("Could not read text from the uploaded PDF. Use an unencrypted, text-based PDF.") from exc
        yield str(path)


def run_with_resume(arguments):
    if not st.session_state.get("profile_matches_resume", False):
        raise ConfigurationError("Confirm that the candidate profile and saved screening answers belong to this resume.")
    with temporary_resume(st.session_state.get("candidate_resume")) as resume_path:
        return run_cli_command([*arguments, "--resume", resume_path])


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
    source = st.radio(
        "Job source", ["Recent search across sources", "LinkedIn search", "Paste links from any job portal"],
        horizontal=True,
    )
    query = st.text_input("Job search query / profession", placeholder="For example: nurse, accountant, data engineer")
    if source != "Paste links from any job portal":
        location = st.text_input("Location", placeholder="City, region, or Remote")
        raw_urls = None
        if source == "Recent search across sources":
            include_linkedin = st.checkbox("Include LinkedIn", value=True)
            st.caption(
                "Optional: add employer boards, one per line as provider | employer name | board slug. "
                "Providers: ashby, greenhouse, lever. Use the slug from the employer's careers URL."
            )
            board_text = st.text_area("Employer boards", placeholder="ashby | Example Company | example")
    else:
        st.caption(
            "Paste public job-posting URLs from Indeed, Glassdoor, Mercor, company career sites, "
            "or another portal, one per line. This does not scrape portal search pages."
        )
        raw_urls = st.text_area("Job posting URLs", placeholder="https://example.com/jobs/123\nhttps://example.org/careers/456")
    if st.button("Preview ranked jobs", key="preview_jobs"):
        try:
            recent = source == "Recent search across sources"
            if recent:
                boards = parse_boards(board_text)
                with temporary_resume(st.session_state.get("candidate_resume")) as resume_path:
                    jobs, warnings, undated = discover_recent(query, location, boards, include_linkedin)
                    for warning in warnings:
                        st.warning(warning)
                    if undated:
                        st.info(f"Excluded {undated} matching postings without a usable posting date.")
                    limit = get_search_result_limit()
                    if len(jobs) > limit:
                        st.info(f"Showing the {limit} newest matches; increase JOB_SEARCH_RESULT_LIMIT to see more.")
                    jobs = jobs[:limit]
                    if not jobs:
                        st.warning("No dated matches found in the last seven days. Check sources and search terms.")
                        return
                    metadata = {job["url"]: job for job in jobs}
                    linkedin_urls = [job["url"] for job in jobs if job["source"] == "LinkedIn"]
                    board_contexts = [job for job in jobs if job["source"] != "LinkedIn"]
                    profile = get_candidate_profile()
                    ranked_jobs = rank_job_contexts(board_contexts, resume_path, profile, search_query=query)
                    if linkedin_urls:
                        ranked_jobs.extend(rank_job_urls(linkedin_urls, resume_path, profile, search_query=query))
                ranked_jobs.sort(key=lambda item: (item["eligible"], item["score"], metadata[item["url"]]["posted_at"]), reverse=True)
                st.caption(
                    "Read-only preview. Employer names for boards are user-supplied; an allowlist match "
                    "does not verify a job. LinkedIn scans its first result page and date-only values are treated as midnight UTC."
                )
            elif raw_urls is None:
                job_urls = load_job_urls(
                    None, None, job_search_query=query, job_search_location=location,
                    job_search_portal="linkedin",
                )
            else:
                job_urls = parse_job_urls(raw_urls)
            if not recent:
                with temporary_resume(st.session_state.get("candidate_resume")) as resume_path:
                    ranked_jobs = rank_job_urls(job_urls, resume_path, get_candidate_profile(), search_query=query)
            st.dataframe(
                [
                    {
                        **({"Posted (UTC)": metadata[item["url"]]["posted_at"].isoformat(), "Source": metadata[item["url"]]["source"]} if recent else {}),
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
    job_url = st.text_input("Job URL", placeholder="https://example.com/job")

    if st.button("Generate artifacts"):
        try:
            result, command = run_with_resume(["--generate-docs-only", "--job-url", job_url])
            render_command_result(result, command)
            st.caption(f"Artifacts root: {ARTIFACTS_ROOT}")
        except Exception as exc:
            st.error(str(exc))


def render_run_controls():
    st.subheader("Run Application Flows")
    single_job_url = st.text_input(
        "Single job URL",
        placeholder="https://example.com/job",
    )
    batch_file = st.text_input("Batch file path", value=str((APP_ROOT / "jobs.txt").resolve()))
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Run preflight"):
            try:
                result, command = run_with_resume(["--preflight", "--job-url", single_job_url])
                render_command_result(result, command)
            except ConfigurationError as exc:
                st.error(str(exc))
    with col2:
        if st.button("Apply single job"):
            try:
                result, command = run_with_resume(["--job-url", single_job_url])
                render_command_result(result, command)
            except ConfigurationError as exc:
                st.error(str(exc))
    with col3:
        if st.button("Run batch apply"):
            try:
                result, command = run_with_resume(["--job-urls-file", batch_file])
                render_command_result(result, command)
            except ConfigurationError as exc:
                st.error(str(exc))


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


def reset_profile_confirmation():
    st.session_state["profile_matches_resume"] = False


st.title("Auto Apply Job App")
st.caption("Lightweight dashboard for discovery, prep generation, application history, and screening-answer memory.")
st.file_uploader(
    "Upload your resume (PDF)", type=["pdf"], key="candidate_resume",
    on_change=reset_profile_confirmation,
)
st.caption("The upload is shared across tabs for this session. A temporary copy is removed after each action.")
st.checkbox(
    "I confirm the candidate profile and saved screening answers belong to this resume.",
    key="profile_matches_resume",
)
st.caption("This is a single-candidate app: profile and saved answers come from your local configuration and history.")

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