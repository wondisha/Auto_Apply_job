# Changelog

## Unreleased

- Pin OpenTelemetry API to the version compatible with FastAPI's telemetry middleware.
- Run a real browser against a local-only mock application form in CI, with synthetic data.
- Keep artifacts for different postings with the same company and role in separate folders,
  and do not report older resumes as newly generated in interview-prep-only mode.
- Validate the primary model configuration before application attempts and document how to
  run with Ollama as primary without Gemini credentials.
- Exercise posting approval and application confirmation against a controlled local HTTP
  site with a mocked browser agent.

## v0.2.0 - 2026-12-04

- Add the MIT license and clarify that the app is a self-hosted, single-user tool.
- Accept a PDF upload across the dashboard and allow arbitrary professions; confirm the local
  profile and saved answers match before generating or applying.
- Require manual resolution of browser runs; reserve pending attempts against the daily
  target and block retries of pending or confirmed jobs.
- Bind the unauthenticated Streamlit app to loopback and identify the API as experimental.
- Require an approved employer name instead of trusting page text; upload only the supplied
  resume and preserve configured browser profiles.
- Add pasted job-board URL preview and Schema.org JobPosting extraction; automatic search
  remains LinkedIn-only without authorized board APIs.
- Pin direct dependencies to a compatible browser-use version and add Windows/Python 3.13 CI.

## 2026-06-20

### Added

- Automatic LinkedIn job discovery from a search query
- `--discover-only` mode to preview ranked jobs without applying
- `JOB_SEARCH_PORTAL` and `JOB_SEARCH_RESULT_LIMIT` configuration options
- Runtime controls for agent LLM timeout, step timeout, thinking mode, and vision mode
- Interview-prep-only generation mode
- Skip-document-generation mode for live apply flows

### Changed

- LinkedIn discovery now uses the guest job postings endpoint and broader URL extraction
- Batch mode can auto-discover, rank, and select the top verified jobs from a search query
- Documentation now includes search-based discovery and preview examples
- Local fallback model behavior is more configurable for slower or non-vision setups

### Fixed

- Browser agent runtime compatibility by initializing missing task timing state
- Explicit discovery and configuration error handling for search-driven runs