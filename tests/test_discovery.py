from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import pytest
import requests

from core import discovery
from core.errors import DiscoveryError


def test_build_linkedin_search_url():
    url = discovery.build_linkedin_search_url(" data engineer ", " Dallas, TX ")
    assert url == "https://www.linkedin.com/jobs/search/?keywords=data+engineer&location=Dallas%2C+TX"


def test_build_linkedin_search_url_without_location_and_with_start():
    assert discovery.build_linkedin_search_url("sql", "") == "https://www.linkedin.com/jobs/search/?keywords=sql"
    assert discovery.build_linkedin_search_url("sql", "  ", start=25).endswith("keywords=sql&start=25")


def test_build_linkedin_guest_search_url():
    base = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=sql"
    assert discovery.build_linkedin_guest_search_url("sql", "") == base
    assert discovery.build_linkedin_guest_search_url("sql", "Remote", start=50) == base + "&location=Remote&start=50"


def test_extract_job_urls_dedups_and_normalizes():
    html = (
        '<a href="/jobs/view/data-engineer-123?trk=abc">A</a>'
        '<a href="https://www.linkedin.com/jobs/view/data-engineer-123?refId=1">dup</a>'
        "<a href='https://www.linkedin.com/jobs/view/dba-456'>B</a>"
        '<a href="/jobs/view/data-engineer-123">dup2</a>'
    )
    assert discovery.extract_job_urls_from_search_html(html) == [
        "https://www.linkedin.com/jobs/view/data-engineer-123",
        "https://www.linkedin.com/jobs/view/dba-456",
    ]


def test_extract_job_urls_empty():
    assert discovery.extract_job_urls_from_search_html("<html></html>") == []


def test_parse_job_urls_accepts_multiple_portals_and_deduplicates():
    urls = discovery.parse_job_urls(
        "# from several job boards\n"
        "https://www.indeed.com/viewjob?jk=abc\n"
        "https://www.mercor.com/jobs/123\n"
        "https://www.indeed.com/viewjob?jk=abc\n"
        "https://www.glassdoor.com/job-listing/role-JV_IC1147401_KO0,4.htm\n"
    )
    assert len(urls) == 3
    assert "https://www.mercor.com/jobs/123" in urls


@pytest.mark.parametrize("value", ["", "not-a-url", "file:///tmp/job", "https://user:pass@example.com/job"])
def test_parse_job_urls_rejects_invalid_or_empty_input(value):
    with pytest.raises(ValueError):
        discovery.parse_job_urls(value)


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def test_discover_linkedin_job_urls_uses_mocked_requests(monkeypatch):
    calls = []

    def fake_get(url, headers=None, timeout=None):
        calls.append(url)
        return FakeResponse('<a href="/jobs/view/a-1"></a><a href="/jobs/view/b-2"></a>')

    monkeypatch.setattr(discovery.requests, "get", fake_get)
    urls = discovery.discover_linkedin_job_urls("sql", "", 50)
    assert urls == ["https://www.linkedin.com/jobs/view/a-1", "https://www.linkedin.com/jobs/view/b-2"]
    assert len(calls) == 2  # second page adds nothing new, so paging stops


def test_discover_linkedin_job_urls_respects_max_results(monkeypatch):
    monkeypatch.setattr(
        discovery.requests, "get",
        lambda *a, **k: FakeResponse('<a href="/jobs/view/a-1"></a><a href="/jobs/view/b-2"></a>'),
    )
    assert discovery.discover_linkedin_job_urls("sql", "", 1) == ["https://www.linkedin.com/jobs/view/a-1"]


def rate_limited_response(retry_after=None):
    response = requests.Response()
    response.status_code = 429
    response.url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    if retry_after is not None:
        response.headers["Retry-After"] = retry_after
    return response


@pytest.mark.parametrize("retry_after,expected_delay", [(None, 2), ("7", 7), ("bad", 2)])
def test_linkedin_rate_limit_retries_then_succeeds(monkeypatch, retry_after, expected_delay):
    responses = iter([rate_limited_response(retry_after), FakeResponse('<a href="/jobs/view/a-1"></a>')])
    sleeps = []
    monkeypatch.setattr(discovery.requests, "get", lambda *a, **k: next(responses))
    monkeypatch.setattr(discovery.time, "sleep", sleeps.append)

    assert discovery.discover_linkedin_job_urls("sql", "", 1) == ["https://www.linkedin.com/jobs/view/a-1"]
    assert sleeps == [expected_delay]


def test_linkedin_rate_limit_date_and_long_delay(monkeypatch):
    retry_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    response = rate_limited_response(format_datetime(retry_at, usegmt=True))
    calls = []
    monkeypatch.setattr(discovery.requests, "get", lambda *a, **k: calls.append(1) or response)
    monkeypatch.setattr(discovery.time, "sleep", lambda delay: pytest.fail("should not sleep"))

    with pytest.raises(DiscoveryError, match=r"rate-limited.*Wait at least .*job URLs") as exc:
        discovery.discover_linkedin_job_urls("sql", "", 1)
    assert isinstance(exc.value.__cause__, requests.HTTPError)
    assert len(calls) == 1


def test_linkedin_rate_limit_long_seconds_does_not_retry(monkeypatch):
    response = rate_limited_response("120")
    monkeypatch.setattr(discovery.requests, "get", lambda *a, **k: response)
    monkeypatch.setattr(discovery.time, "sleep", lambda delay: pytest.fail("should not sleep"))

    with pytest.raises(DiscoveryError, match="Wait at least 120 seconds"):
        discovery.discover_linkedin_job_urls("sql", "", 1)


def test_linkedin_rate_limit_exhaustion_on_later_page(monkeypatch):
    responses = iter([FakeResponse('<a href="/jobs/view/a-1"></a>')] + [rate_limited_response()] * 3)
    sleeps = []
    monkeypatch.setattr(discovery.requests, "get", lambda *a, **k: next(responses))
    monkeypatch.setattr(discovery.time, "sleep", sleeps.append)

    with pytest.raises(DiscoveryError, match="rate-limited"):
        discovery.discover_linkedin_job_urls("sql", "", 50)
    assert sleeps == [2, 4]


def test_linkedin_other_http_error_is_not_retried(monkeypatch):
    response = requests.Response()
    response.status_code = 403
    response.url = "https://www.linkedin.com/"
    calls = []
    monkeypatch.setattr(discovery.requests, "get", lambda *a, **k: calls.append(1) or response)
    monkeypatch.setattr(discovery.time, "sleep", lambda delay: pytest.fail("should not sleep"))

    with pytest.raises(DiscoveryError, match="403"):
        discovery.discover_linkedin_job_urls("sql", "", 1)
    assert len(calls) == 1


def test_discover_job_urls_validation(monkeypatch):
    with pytest.raises(ValueError, match="Unsupported job search portal"):
        discovery.discover_job_urls("sql", "", portal="indeed")
    with pytest.raises(ValueError, match="query is required"):
        discovery.discover_job_urls("  ", "", portal="linkedin")


def test_discover_job_urls_no_results_and_success(monkeypatch):
    monkeypatch.delenv("JOB_SEARCH_PORTAL", raising=False)
    monkeypatch.setattr(discovery, "discover_linkedin_job_urls", lambda *a: [])
    with pytest.raises(ValueError, match="No job postings were discovered for 'sql' in Dallas"):
        discovery.discover_job_urls("sql", "Dallas")
    monkeypatch.setattr(discovery, "discover_linkedin_job_urls", lambda q, l, n: ["u", n])
    assert discovery.discover_job_urls("sql", None, max_results=3) == ["u", 3]
