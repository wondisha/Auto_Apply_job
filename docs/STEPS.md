# Steps

## 1. Create the local environment

```powershell
Set-Location <repository-directory>
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Optional PDF generation support:

```powershell
pip install weasyprint
```

## 2. Install and validate Ollama

```powershell
ollama --version
ollama list
ollama pull qwen2.5:3b
```

If `ollama` is not on PATH yet, use:

```powershell
C:\Users\techp\AppData\Local\Programs\Ollama\ollama.exe --version
```

## 3. Prepare configuration

1. Copy `.env.example` to `.env`.
2. Set your first name, last name, email, phone, location, and sponsorship status in the `CANDIDATE_*` settings. LinkedIn and GitHub URLs are optional and should be blank if not applicable.
3. Set `GOOGLE_API_KEY` if you want Gemini as the primary model.
4. Keep `FALLBACK_LLM_PROVIDER=ollama` and `FALLBACK_LLM_MODEL=qwen2.5:3b` for free local fallback.
5. Upload a text-based PDF in Streamlit, or set `RESUME_PATH` for CLI use.
6. Add trusted companies to `VERIFIED_COMPANY_ALLOWLIST`.
7. Tune `PREFERRED_ROLE_KEYWORDS` and `PREFERRED_LOCATION_KEYWORDS` so the top-5 selector matches the jobs you actually want.

The Streamlit Candidate Profile Snapshot displays the profile configured in `.env`. The uploaded
resume does not replace that profile or saved screening answers: verify they belong to the same
person before generating or applying. Keep `.env` private and do not commit it.

## 4. Choose discovery mode or a manual job list

Automatic discovery from LinkedIn:

```powershell
python .\apply_agent.py --discover-only --job-search-query "data engineer" --job-search-location "Texas" --resume "resume.pdf"
```

This previews the highest-fit jobs with approved employer names without applying. Independently
check each URL and employer; a matching name does not prove a posting is legitimate.

For recent cross-source search in Streamlit, select **Recent search across sources** and
enter a profession and optional location. Leave LinkedIn selected, and optionally enter
employer boards as `ashby | Employer Name | board-slug`, `greenhouse | Employer Name | board-slug`,
or `lever | Employer Name | board-slug`, one per line. Obtain each slug from the employer's
official careers page. Only the listed boards are searched. Results require a posting date
in the last seven days; missing dates are excluded, failed sources are shown, and LinkedIn
uses only its first page. Board labels are user-supplied, not proof of employer identity.

For Indeed, Glassdoor, Mercor, and other job sites, paste public posting URLs in the
Streamlit **Discover** tab or put them in `jobs.txt` for `--job-urls-file`. Automatic
search does not support Indeed, Glassdoor or Mercor. When a
posting page exposes Schema.org `JobPosting` data, its employer and role are extracted for
review and allowlist matching.

If the preview looks good, run the same search without `--discover-only`:

```powershell
python .\apply_agent.py --job-search-query "data engineer" --job-search-location "Texas" --resume "resume.pdf"
```

Optional app mode:

```powershell
streamlit run .\streamlit_app.py
```

The app is unauthenticated and for a private single-user machine only. It binds to loopback;
do not expose it through a proxy or tunnel. It shows recent applications, discovery preview,
prep-pack generation, and reusable screening answers.

Optional backend scaffold:

```powershell
uvicorn app_backend.main:app --reload
```

This starts an experimental API scaffold, not needed by the local app. Its apply endpoint is not implemented.

Manual list mode:

Create `jobs.txt` with one URL per line.

Example:

```text
https://www.linkedin.com/jobs/view/4428723824/
https://www.linkedin.com/jobs/view/1234567890/
```

## 5. Validate before applying

Single posting:

```powershell
python .\apply_agent.py --preflight --job-url "https://www.linkedin.com/jobs/view/4428723824/" --resume "resume.pdf"
```

## 6. Generate materials only

```powershell
python .\apply_agent.py --generate-docs-only --job-url "https://www.linkedin.com/jobs/view/4428723824/" --resume "resume.pdf"
```

This creates:

- `job_context.json`
- `gap_analysis.md`
- `follow_up.md`
- `tailored_resume.html`
- `interview_prep.md`

## 7. Run batch applications

```powershell
python .\apply_agent.py --job-urls-file ".\jobs.txt" --resume "resume.pdf"
```

Behavior:

- can discover LinkedIn jobs from a search query before ranking
- skips employer names not on the allowlist when the filter is enabled
- ranks approved jobs before applying
- selects only the top jobs up to the daily target
- prepares per-job docs before applying
- records structured events to a local SQLite store
- saves reusable screening answers for future applications
- uploads the supplied resume; generated documents require review
- reserves a daily slot for each pending or confirmed attempt

After each run, check the employer's site or confirmation email and resolve the pending
attempt in the dashboard. The CLI logs its ID; resolve it with
`python .\apply_agent.py --resolve-attempt <ID> --outcome submitted` or `--outcome not-submitted`.
Do not mark an uncertain attempt as not submitted. Unresolved attempts block duplicate runs.

## 8. Review outputs

Artifacts are stored under:

```text
artifacts/YYYY-MM-DD/company-role/
```

Daily application state is stored in:

- `.application_data.sqlite3`
- `.question_memory.json`
- `.agent_status.json`

## 9. Push this project to GitHub

```powershell
git init
git branch -M main
git remote add origin https://github.com/wondisha/Auto_Apply_job.git
git add .
git commit -m "Initial automation workflow"
git push -u origin main
```

Before pushing, confirm that `.env`, resumes, and `artifacts/` are excluded by `.gitignore`.
