import math
import os
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlparse

import requests

from core.config import get_search_result_limit
from core.errors import ConfigurationError, DiscoveryError
from core.logging_config import get_logger

logger = get_logger(__name__)

SUPPORTED_SEARCH_PORTALS = {"linkedin"}
LINKEDIN_MAX_RATE_LIMIT_RETRIES = 2
LINKEDIN_MAX_RETRY_DELAY = 30


def parse_job_urls(raw_urls):
    """Parse newline-separated job posting URLs from any job board."""
    urls = []
    seen = set()
    for line_number, raw_line in enumerate(raw_urls.splitlines(), start=1):
        url = raw_line.strip()
        if not url or url.startswith("#"):
            continue
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ConfigurationError(f"Invalid job URL on line {line_number}; use a full http(s) URL.")
        if url not in seen:
            urls.append(url)
            seen.add(url)
    if not urls:
        raise ConfigurationError("Paste at least one job URL, one per line.")
    return urls


def build_linkedin_search_url(search_query, search_location, start=0):
    keyword_value = quote_plus(search_query.strip())
    location_value = quote_plus(search_location.strip()) if search_location.strip() else ""
    url = f"https://www.linkedin.com/jobs/search/?keywords={keyword_value}"
    if location_value:
        url += f"&location={location_value}"
    if start > 0:
        url += f"&start={start}"
    return url


def build_linkedin_guest_search_url(search_query, search_location, start=0):
    keyword_value = quote_plus(search_query.strip())
    location_value = quote_plus(search_location.strip()) if search_location.strip() else ""
    url = f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords={keyword_value}"
    if location_value:
        url += f"&location={location_value}"
    if start > 0:
        url += f"&start={start}"
    return url


def extract_job_urls_from_search_html(html_text):
    matches = re.findall(
        r'https://www\.linkedin\.com/jobs/view/[^\"\'\s?]+|/jobs/view/[^\"\'\s?]+',
        html_text,
        flags=re.IGNORECASE,
    )
    discovered = []
    seen = set()
    for match in matches:
        normalized = match if match.startswith("http") else f"https://www.linkedin.com{match}"
        normalized = normalized.split("?", 1)[0]
        if normalized not in seen:
            discovered.append(normalized)
            seen.add(normalized)
    return discovered


def _linkedin_retry_delay(response, attempt):
    delay = 2 ** (attempt + 1)
    retry_after = response.headers.get("Retry-After", "").strip()
    if retry_after.isascii() and retry_after.isdigit():
        return max(delay, int(retry_after))
    if retry_after:
        try:
            retry_at = parsedate_to_datetime(retry_after)
            if retry_at.tzinfo is not None:
                delay = max(delay, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            pass
    return delay


def _fetch_linkedin_search_page(search_url, headers):
    for attempt in range(LINKEDIN_MAX_RATE_LIMIT_RETRIES + 1):
        try:
            response = requests.get(search_url, headers=headers, timeout=30)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            response = exc.response
            if response is None or response.status_code != 429:
                raise DiscoveryError(f"LinkedIn job search request failed: {exc}") from exc

            delay = _linkedin_retry_delay(response, attempt)
            if attempt == LINKEDIN_MAX_RATE_LIMIT_RETRIES or delay > LINKEDIN_MAX_RETRY_DELAY:
                raise DiscoveryError(
                    "LinkedIn rate-limited the job search (HTTP 429). "
                    f"Wait at least {math.ceil(delay)} seconds before trying again, "
                    "or use manually collected job URLs instead."
                ) from exc
            logger.warning("LinkedIn rate-limited job search; retrying in %.1f seconds", delay)
            time.sleep(delay)


def discover_linkedin_job_urls(search_query, search_location, max_results):
    discovered = []
    seen = set()
    headers = {"User-Agent": "Mozilla/5.0"}

    page_size = 25
    for start in range(0, max_results, page_size):
        search_url = build_linkedin_guest_search_url(search_query, search_location, start=start)
        logger.debug("Fetching LinkedIn search page start=%s", start)
        html = _fetch_linkedin_search_page(search_url, headers)
        page_urls = extract_job_urls_from_search_html(html)
        if not page_urls:
            break

        new_on_page = 0
        for url in page_urls:
            if url in seen:
                continue
            discovered.append(url)
            seen.add(url)
            new_on_page += 1
            if len(discovered) >= max_results:
                return discovered

        if new_on_page == 0:
            break

    return discovered


def discover_job_urls(search_query, search_location, portal=None, max_results=None):
    portal_name = (portal or os.getenv("JOB_SEARCH_PORTAL", "linkedin")).strip().lower()
    if portal_name not in SUPPORTED_SEARCH_PORTALS:
        supported = ", ".join(sorted(SUPPORTED_SEARCH_PORTALS))
        raise ConfigurationError(f"Unsupported job search portal '{portal_name}'. Supported values: {supported}")

    if not search_query or not search_query.strip():
        raise ConfigurationError("Job search query is required for automatic discovery.")

    result_limit = max_results or get_search_result_limit()
    if portal_name == "linkedin":
        job_urls = discover_linkedin_job_urls(search_query, search_location or "", result_limit)
    else:
        job_urls = []

    if not job_urls:
        location_text = f" in {search_location}" if search_location else ""
        raise DiscoveryError(f"No job postings were discovered for '{search_query}'{location_text} on {portal_name}.")

    return job_urls
