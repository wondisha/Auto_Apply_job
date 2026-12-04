from datetime import datetime, timedelta, timezone

import pytest
import requests

from core import recent_discovery as recent
from core.errors import ConfigurationError

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def test_board_configuration_rejects_bad_slugs_and_duplicates():
    assert recent.parse_boards("ashby | Acme Inc | acme\nlever | Beta | beta") == [
        ("ashby", "Acme Inc", "acme"), ("lever", "Beta", "beta"),
    ]
    for text in ("ashby | Acme | ../acme", "other | Acme | slug", "ashby | Acme | a\nashby | Another | A"):
        with pytest.raises(ConfigurationError):
            recent.parse_boards(text)


@pytest.mark.parametrize("provider,entry", [
    ("ashby", {"title": "Data Engineer", "location": "Texas", "jobUrl": "https://jobs.ashbyhq.com/acme/1", "publishedAt": "2026-11-27T12:00:00Z"}),
    ("greenhouse", {"title": "Data Engineer", "location": {"name": "Texas"}, "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/1", "first_published": "2026-11-27T12:00:00Z"}),
    ("lever", {"text": "Data Engineer", "categories": {"location": "Texas"}, "hostedUrl": "https://jobs.lever.co/acme/1", "createdAt": int((NOW - timedelta(days=7)).timestamp() * 1000)}),
])
def test_all_boards_include_exact_7_day_boundary_and_exclude_missing_dates(monkeypatch, provider, entry):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            date_field = {"ashby": "publishedAt", "greenhouse": "first_published", "lever": "createdAt"}[provider]
            undated = {key: value for key, value in entry.items() if key != date_field}
            old = dict(entry, **{date_field: "2026-11-27T11:59:59Z"})
            other = dict(entry, **{("text" if provider == "lever" else "title"): "Nurse"})
            future = dict(entry, **{date_field: "2026-12-04T12:00:01Z"})
            items = [entry, undated, old, future, other]
            return items if provider == "lever" else {"jobs": items}

    monkeypatch.setattr(recent.requests, "get", lambda *args, **kwargs: Response())
    matches, undated = recent.discover_board(provider, "Acme", "acme", "data engineer", "texas", NOW)
    assert len(matches) == 1
    assert matches[0]["posted_at"] == NOW - timedelta(days=7)
    assert matches[0]["company_name"] == "Acme"
    assert undated == 1


def test_greenhouse_updated_date_is_not_treated_as_posted(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"jobs": [{
                "title": "Nurse", "location": {"name": "Texas"},
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
                "updated_at": NOW.isoformat(),
            }]}

    monkeypatch.setattr(recent.requests, "get", lambda *args, **kwargs: Response())
    assert recent.discover_board("greenhouse", "Acme", "acme", "nurse", "", NOW) == ([], 1)


@pytest.mark.parametrize("provider,entry", [
    ("ashby", {"title": "Nurse", "location": "Texas", "secondaryLocations": None,
               "jobUrl": "https://jobs.ashbyhq.com/acme/1"}),
    ("lever", {"text": "Nurse", "categories": {"location": "Texas", "allLocations": None},
               "hostedUrl": "https://jobs.lever.co/acme/1"}),
])
def test_optional_locations_can_be_null(provider, entry):
    assert recent._job(provider, "Acme", entry)["location"] == "Texas"


def test_linkedin_parses_cards_and_excludes_older_or_undated(monkeypatch):
    class Response:
        text = """
        <li><a href="https://www.linkedin.com/jobs/view/nurse-123?trk=abc">job</a><time datetime="2026-12-01"></time></li>
        <li><a href="https://www.linkedin.com/jobs/view/nurse-456">old</a><time datetime="2026-11-20"></time></li>
        <li><a href="https://www.linkedin.com/jobs/view/nurse-789">undated</a></li>
        """

        def raise_for_status(self):
            pass

    calls = []
    monkeypatch.setattr(recent.requests, "get", lambda url, **kwargs: (calls.append(url) or Response()))
    jobs, undated = recent.discover_recent_linkedin("nurse", "Texas", NOW)
    assert [job["url"] for job in jobs] == ["https://www.linkedin.com/jobs/view/nurse-123"]
    assert jobs[0]["posted_at"].isoformat() == "2026-12-01T00:00:00+00:00"
    assert undated == 1 and "f_TPR=r604800" in calls[0]


def test_partial_failures_and_dedup_are_visible(monkeypatch):
    monkeypatch.setattr(recent, "discover_recent_linkedin", lambda *args: (_ for _ in ()).throw(recent.DiscoveryError("blocked")))
    job = {"url": "https://jobs.ashbyhq.com/acme/1", "posted_at": NOW}
    monkeypatch.setattr(recent, "discover_board", lambda *args: ([job, job], 2))
    jobs, warnings, undated = recent.discover_recent("nurse", "", [("ashby", "Acme", "acme")], now=NOW)
    assert jobs == [job] and undated == 2 and "blocked" in warnings[0]


def test_unavailable_board_fails_explicitly(monkeypatch):
    monkeypatch.setattr(recent.requests, "get", lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("unavailable")))
    jobs, warnings, _ = recent.discover_recent("nurse", "", [("lever", "Acme", "acme")], False, NOW)
    assert not jobs and "unavailable" in warnings[0]
