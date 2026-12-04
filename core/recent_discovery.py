"""Read-only recent-job discovery from public employer boards and LinkedIn."""
import html
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urlparse

import requests

from core.discovery import build_linkedin_guest_search_url
from core.errors import ConfigurationError, DiscoveryError

BOARD_APIS = {
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
}


def parse_boards(text):
    boards = []
    seen = set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3 or parts[0].lower() not in BOARD_APIS or not parts[1] or not re.fullmatch(r"[A-Za-z0-9_-]+", parts[2]):
            raise ConfigurationError(f"Board line {number}: use provider | employer name | board slug.")
        provider, company, slug = parts[0].lower(), parts[1], parts[2]
        key = (provider, slug.lower())
        if key in seen:
            raise ConfigurationError(f"Board line {number}: duplicate provider and slug.")
        seen.add(key)
        boards.append((provider, company, slug))
    if len(boards) > 20:
        raise ConfigurationError("Search at most 20 employer boards at a time.")
    return boards


def parse_posted(value):
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
        if isinstance(value, str) and value.strip():
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return None


def is_recent(posted, now):
    return posted is not None and now - timedelta(days=7) <= posted <= now


def _safe_url(url, hosts):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and parsed.hostname in hosts and not parsed.username and not parsed.password
    except ValueError:
        return False


def _matches(title, location, query, requested_location):
    return query.casefold() in title.casefold() and (
        not requested_location or requested_location.casefold() in location.casefold()
    )


def _job(provider, company, item):
    if provider == "ashby":
        title, location, date, url = item.get("title"), item.get("location"), item.get("publishedAt"), item.get("jobUrl")
        description = item.get("descriptionPlain") or item.get("descriptionHtml") or ""
        hosts = {"jobs.ashbyhq.com"}
        locations = item.get("secondaryLocations") or []
        location = " ".join(value for value in [location, *[x.get("location") for x in locations if isinstance(x, dict)]] if isinstance(value, str))
    elif provider == "lever":
        categories = item.get("categories") or {}
        title, location, date, url = item.get("text"), categories.get("location"), item.get("createdAt"), item.get("hostedUrl")
        description = item.get("descriptionPlain") or item.get("description") or ""
        hosts = {"jobs.lever.co", "jobs.eu.lever.co"}
        location = " ".join(value for value in [location, *(categories.get("allLocations") or [])] if isinstance(value, str))
    else:
        title, date, url = item.get("title"), item.get("first_published"), item.get("absolute_url")
        location = (item.get("location") or {}).get("name", "")
        description = item.get("content") or ""
        hosts = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
    if not isinstance(title, str) or not _safe_url(url, hosts):
        return None
    description = re.sub(r"<[^>]*>", " ", html.unescape(str(description)))
    posted = parse_posted(date)
    return {
        "url": url, "posted_at": posted, "source": provider.title(),
        "company_name": company, "job_title": title, "location": str(location or ""),
        "page_title": title, "description": description,
        "page_text": f"{title}\n{location or ''}\n{description}", "page_html": "",
    }


def discover_board(provider, company, slug, query, location, now):
    url = BOARD_APIS[provider].format(slug=slug)
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise DiscoveryError(f"{provider} board {slug} could not be read: {exc}") from exc
    jobs = payload if provider == "lever" else payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(jobs, list):
        raise DiscoveryError(f"{provider} board {slug} returned an unexpected response.")
    matches, undated = [], 0
    for item in jobs:
        if not isinstance(item, dict):
            continue
        try:
            job = _job(provider, company, item)
        except (TypeError, AttributeError, ValueError) as exc:
            raise DiscoveryError(f"{provider} board {slug} returned a malformed job entry.") from exc
        if not job or not _matches(job["job_title"], job["location"], query, location):
            continue
        if job["posted_at"] is None:
            undated += 1
        elif is_recent(job["posted_at"], now):
            matches.append(job)
    return matches, undated


class _LinkedInCards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.url = None
        self.posted = None
        self.cards = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "li":
            self.depth += 1
            if self.depth == 1:
                self.url = self.posted = None
        if not self.depth:
            return
        if tag == "a" and _safe_url(attrs.get("href"), {"www.linkedin.com", "linkedin.com"}):
            url = attrs["href"].split("?", 1)[0]
            if urlparse(url).path.startswith("/jobs/view/"):
                self.url = url
        if tag == "time" and attrs.get("datetime"):
            self.posted = attrs["datetime"]

    def handle_endtag(self, tag):
        if tag == "li" and self.depth:
            self.depth -= 1
            if not self.depth and self.url:
                self.cards.append((self.url, self.posted))


def discover_recent_linkedin(query, location, now):
    url = build_linkedin_guest_search_url(query, location) + "&f_TPR=r604800"
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise DiscoveryError(f"LinkedIn search failed: {exc}") from exc
    parser = _LinkedInCards()
    parser.feed(response.text)
    if response.text.strip() and not parser.cards:
        raise DiscoveryError("LinkedIn returned no recognizable job cards; the page may be blocked or its format changed.")
    jobs, undated = [], 0
    for url, raw_date in parser.cards:
        posted = parse_posted(raw_date)
        if posted is None:
            undated += 1
        elif is_recent(posted, now):
            jobs.append({"url": url, "posted_at": posted, "source": "LinkedIn"})
    return jobs, undated


def discover_recent(query, location, boards, include_linkedin=True, now=None):
    query, location = query.strip(), location.strip()
    if not query:
        raise ConfigurationError("Enter a job search query / profession.")
    if not include_linkedin and not boards:
        raise ConfigurationError("Select LinkedIn or enter at least one employer board.")
    now = now or datetime.now(timezone.utc)
    jobs, warnings, undated = [], [], 0
    sources = ([("LinkedIn", lambda: discover_recent_linkedin(query, location, now))] if include_linkedin else [])
    for provider, company, slug in boards:
        sources.append((f"{provider} / {company}", lambda p=provider, c=company, s=slug: discover_board(p, c, s, query, location, now)))
    for source, fetch in sources:
        try:
            found, missing_dates = fetch()
            jobs.extend(found)
            undated += missing_dates
            if missing_dates:
                warnings.append(f"{source}: {missing_dates} matching postings had no usable posting date.")
        except DiscoveryError as exc:
            warnings.append(f"{source}: {exc}")
    jobs.sort(key=lambda job: job["posted_at"], reverse=True)
    unique = {}
    for job in jobs:
        unique.setdefault(job["url"], job)
    return list(unique.values()), warnings, undated
