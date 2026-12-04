#  Auto Apply Job

Automates job-application prep and browser submission with local fallback LLM support.

**License:** MIT; see [LICENSE](LICENSE).

**Scope:** local, single-user use only. The dashboard is unauthenticated and is not suitable
for hosting, shared machines, or exposure through a proxy or tunnel. This repository is a
self-hosted tool, not a hosted service. Browser automation can make mistakes; check every
posting and application on the employer's site.

## What's New

- Automatic LinkedIn job discovery from a search query
- Paste-in URL preview for Indeed, Glassdoor, Mercor, company career pages, and other boards
- Ranked preview mode with `--discover-only`
- Improved LinkedIn guest result extraction and ranking flow
- Better local-model runtime controls for timeout, thinking, and vision behavior
- Optional interview-prep-only generation and skip-doc-generation apply mode
- Structured application tracking, reusable screening answers, and a lightweight app UI
- Streamlit run controls and a FastAPI backend scaffold for a fuller app architecture

See [CHANGELOG.md](CHANGELOG.md) for release details.

The project is designed for a single candidate workflow:

- validate a real job posting URL
- require an explicitly approved employer name by default
- generate a tailored resume artifact from the job post
- generate interview preparation notes for each job
- use Gemini as the primary model and automatically fall back to Ollama when Gemini quota is exhausted
- track progress toward a daily application target

## Current capabilities

- Browser preflight for Chrome or Edge
- Native `browser_use.Agent` fallback LLM support
- Local Ollama fallback using `qwen2.5:3b`
- Employer-name allowlist
- Automatic LinkedIn job discovery from a search query
- Ranking verified jobs and selecting the top 5 by fit
- Batch processing from a job URL list file
- Per-job artifacts:
  - `job_context.json`
  - `gap_analysis.md`
  - `follow_up.md`
  - `tailored_resume.html`
  - `interview_prep.md`

## Repository layout

```text
apply_agent.py              CLI entrypoint and workflow orchestration
core/config.py              Env parsing helpers and runtime setting accessors
core/profile.py             Candidate profile loading and validation
core/discovery.py           LinkedIn search URL building and job URL discovery
core/ranking.py             Scoring, keyword extraction, and ranking helpers
streamlit_app.py            Lightweight operator dashboard
app_backend/                FastAPI backend scaffold
.env.example                Safe environment template
jobs.example.txt            Example batch input file
docs/STEPS.md               Setup and operating steps
artifacts/                  Generated per-job outputs (ignored by git)
```

## Requirements

- Windows with PowerShell
- Python 3.13
- Chrome or Edge installed
- Ollama installed locally
- `qwen2.5:3b` pulled in Ollama
- Optional Gemini API key for primary model

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Optional if you want tailored resume PDF rendering instead of HTML-only output:

```powershell
pip install weasyprint
```

## Configure

1. Copy `.env.example` to `.env`.
2. Set `CANDIDATE_FIRST_NAME`, `CANDIDATE_LAST_NAME`, `CANDIDATE_EMAIL`, `CANDIDATE_PHONE`, `CANDIDATE_LOCATION`, and `CANDIDATE_SPONSORSHIP_NEEDED` (`Yes` or `No`). LinkedIn and GitHub URLs are optional; leave them blank if not applicable.
3. Set your real API keys and local paths. For Ollama-only use, set
   `USE_FALLBACK_AS_PRIMARY=1`; otherwise set `GOOGLE_API_KEY` for Gemini.
4. Add employer names you have independently checked to `VERIFIED_COMPANY_ALLOWLIST`.
5. Upload a text-based PDF resume in Streamlit. For the CLI, set `RESUME_PATH` or pass `--resume`.

The profile is loaded from `.env` and shown in the Streamlit **Candidate Profile Snapshot**. Uploading a resume does not change it or the shared screening answers. Before generating or applying, confirm both belong to the person whose resume is uploaded. This remains a local, single-candidate app, not a multi-user service. Do not commit `.env` or share it.

The uploaded PDF stays in the Streamlit session; each action writes a temporary local copy for the duration of that action and normally removes it afterward. A crash may leave temporary files behind. Generated artifacts, screening answers, browser state and application history can persist separately; protect and remove them when appropriate.

## Typical commands

Preflight one posting:

```powershell
python .\apply_agent.py --preflight --job-url "https://www.linkedin.com/jobs/view/4428723824/" --resume "resume.pdf"
```

Generate tailored resume and interview-prep documents only:

```powershell
python .\apply_agent.py --generate-docs-only --job-url "https://www.linkedin.com/jobs/view/4428723824/" --resume "resume.pdf"
```

Apply to one posting:

```powershell
python .\apply_agent.py --job-url "https://www.linkedin.com/jobs/view/4428723824/" --resume "resume.pdf"
```

Apply in batch from a file:

```powershell
python .\apply_agent.py --job-urls-file ".\jobs.txt" --resume "resume.pdf"
```

Discover matching jobs from LinkedIn and preview the best fits without applying:

```powershell
python .\apply_agent.py --discover-only --job-search-query "registered nurse" --job-search-location "Boston" --resume "resume.pdf"
```

For other job boards, paste public posting URLs into the Streamlit **Discover** tab or put
them one per line in `jobs.txt` and pass `--job-urls-file`. The dashboard extracts employer,
role, and description from Schema.org `JobPosting` data when a posting page provides it.
Portal search-page scraping is not implemented for Indeed, Glassdoor, or Mercor; this project
does not currently integrate their official search APIs or feeds. LinkedIn search uses its
public guest endpoint and may stop working if LinkedIn changes it. If LinkedIn returns HTTP 429,
discovery retries briefly, respecting its `Retry-After` header when present. If the limit persists,
wait before trying again or supply job URLs manually; retries cannot guarantee access.
Some portals restrict automated access to individual postings; use a public listing URL or
the employer's own careers page if the portal blocks the preview request.

Discover matching jobs from LinkedIn and feed them directly into the verified top-5 apply flow:

```powershell
python .\apply_agent.py --job-search-query "registered nurse" --job-search-location "Boston" --resume "resume.pdf"
```

Launch the lightweight app dashboard:

```powershell
cd <repository-directory>
streamlit run .\streamlit_app.py
```

The app binds to `127.0.0.1` using `.streamlit/config.toml` and refuses to run on other
addresses. Loopback is not user authentication: other users or processes on the same
machine may access it. Do not expose it through a proxy, remote desktop, or tunnel.

Start the experimental backend scaffold (not required for the local app):

```powershell
uvicorn app_backend.main:app --reload
```

In batch mode, the script now:

- screens every URL first
- can auto-discover LinkedIn job URLs from a search query
- accepts manually pasted or file-provided job URLs from other portals
- filters out non-verified postings when verified-only mode is on
- scores verified postings against preferred roles, locations, and resume overlap
- selects only the highest-ranked jobs up to `DAILY_APPLICATION_TARGET`
- records structured application events in a local SQLite store
- reuses saved screening answers when they are available

During a live application, the browser AI can compose screening answers using the original
resume, candidate profile, saved answers, and job details; it can also answer general
technical questions. It is instructed not to invent personal facts and to stop if a required
answer needs missing or conflicting information. Add those facts in **Question Memory**
before trying another application, and resolve any pending attempt only after checking the
employer's site. Generated answers are not automatically saved. Model
responses are not guaranteed accurate; review applications and verify the outcome.
The resume text, profile, and saved answers are sent to the configured browser model provider,
including any configured fallback. Use a local model if you do not want to send them to a
remote provider. Browser-agent logs may contain this context and generated answers; protect
the logs and avoid sharing them. Live application mode requires a text-extractable PDF even
when document generation is skipped.

## Verified-company policy

The script defaults to `REQUIRE_VERIFIED_COMPANY=1`.

Only a parsed employer name in `VERIFIED_COMPANY_ALLOWLIST` is accepted. Text such as
“verified company” on a page is not proof. An allowlist match is **not identity
verification**: a fake posting can use a real name. Independently check the URL, employer
and job before running the agent. Setting `REQUIRE_VERIFIED_COMPANY=0` disables this filter.

## Daily target behavior

- `DAILY_APPLICATION_TARGET` defaults to `5`
- Events are stored in `.application_data.sqlite3`; older SQLite success records retain their original status and may need manual review.
- Before browser actions, an attempt is recorded as `pending_confirmation`. Agent success, errors,
  interruptions and quota failures do not prove whether a submission happened and are never automatically retried.
- Check the employer's site or confirmation email, then resolve the attempt in **Recent Applications**.
  Alternatively use `python .\apply_agent.py --resolve-attempt <ID> --outcome submitted` or
  `--outcome not-submitted`. Only mark it not submitted when you have verified that fact.
- Pending attempts reserve a daily slot, and pending or confirmed jobs block another attempt.
  LinkedIn job IDs are normalized to catch common URL variants; other sites require checking for duplicates manually.
- Live runs exit nonzero while awaiting confirmation. A batch stops at the daily target, including pending attempts.

## Ranking behavior

The ranking step is deterministic and currently uses:

- the search query when entered, otherwise preferred role keywords from `PREFERRED_ROLE_KEYWORDS`
- preferred location keywords from `PREFERRED_LOCATION_KEYWORDS`
- overlap between the posting text and extracted resume keywords
- eligibility wording such as `green card` or `no sponsorship`
- verification status

If you want better ranking for your search, tune these two settings in `.env`:

- `PREFERRED_ROLE_KEYWORDS`
- `PREFERRED_LOCATION_KEYWORDS`

For automatic discovery, you can also tune:

- `JOB_SEARCH_PORTAL` which currently supports `linkedin`
- `JOB_SEARCH_RESULT_LIMIT` to cap how many public search results are screened before ranking

## Logging and troubleshooting

Logs are written to stderr through a central logger (`core/logging_config.py`) as key/value lines (`ts=... level=... module=... msg="..."`).

- `LOG_LEVEL` sets verbosity: `DEBUG`, `INFO` (default), `WARNING`, `ERROR`. Invalid values fall back to `INFO`.
- `LOG_FORMAT=json` switches to JSON lines.
- Emails, phone numbers, API keys, and home-directory paths are redacted from log output. The full candidate profile and environment are never logged.

Errors are grouped into categories (`core/errors.py`). The CLI prints `<Category> error: <message>` and exits with a mapped code:

| Category | Meaning | Exit code |
| --- | --- | --- |
| Configuration | Missing/invalid env settings, files, or inputs | 1 |
| Discovery | Job search failed or returned nothing | 3 |
| Verification | Company/job verification failed | 4 |
| Document generation | Tailored documents could not be produced | 5 |
| Application run | Browser/LLM application run failed | 6 |
| Persistence | Local history/state could not be read or written | 7 |

Troubleshooting: re-run with `LOG_LEVEL=DEBUG` and look for `level=ERROR`/`level=WARNING` lines; the `module=` field shows which component reported them.

## Running tests

The standard test suite covers core helpers, backend auth, and application confirmation,
including a controlled local HTTP posting site with a mocked browser agent. These tests make
no browser, employer-site, or LLM calls. CI includes Windows/Python 3.13; passing tests does
not establish that a live submission works.

CI also runs a separate real-browser test against a local mock application form. It fills
synthetic data and submits only to the loopback test server; it does not contact employers
or use an LLM.

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

To run the real-browser test locally, install Chrome or Chromium and set the opt-in flag.
In PowerShell:

```powershell
$env:RUN_BROWSER_E2E = "1"
python -m pytest -q -m browser_e2e
Remove-Item Env:RUN_BROWSER_E2E
```

This test submits synthetic data only to its local mock server.

## Generated artifacts

Per-job outputs are written under:

```text
artifacts/YYYY-MM-DD/company-role-job-id/
```

The job ID is derived from the posting URL to keep different jobs with the same company
and role separate. Regenerating the same job on the same day overwrites files generated
again. Interview-prep-only runs leave any older resume files in place but do not report
them as newly generated. Existing artifact folders are not moved or deleted.

Typical files:

- `job_context.json`
- `gap_analysis.md`
- `follow_up.md`
- `tailored_resume.html`
- `tailored_resume.pdf` when `weasyprint` is available
- `interview_prep.md`

## App mode

The Streamlit app provides:

- a dashboard of recent application events
- LinkedIn discovery preview from a search query
- one-click prep-pack generation for a job URL
- reusable screening-answer memory management
- a candidate profile snapshot for quick review

Run it with:

```powershell
streamlit run .\streamlit_app.py
```

## Backend scaffold

The FastAPI backend under `app_backend/` is experimental and separate from the local CLI
and dashboard. Its profile is not used by the CLI, and `/jobs/apply` returns HTTP 501.
It is not a production or multi-user deployment.

Start it with:

```powershell
uvicorn app_backend.main:app --reload
```

Architecture notes are in [docs/APP_ARCHITECTURE.md](docs/APP_ARCHITECTURE.md).

## Notes

- `.env`, local resumes, artifacts, and runtime state are ignored by git.
- The browser uploads the supplied resume, not the generated PDF. Review generated content for accuracy before using it.
- Small local Ollama models can be slow; `DOCUMENT_RESUME_CHAR_LIMIT`, `DOCUMENT_JOB_CHAR_LIMIT`, and `DOCUMENT_MAX_TOKENS` exist to keep local generation bounded.
- Candidate data may be sent to configured model providers and stored locally in artifacts and browser state. Protect and delete these files when no longer needed.

## Next operational file

Detailed run steps are in [docs/STEPS.md](docs/STEPS.md).
