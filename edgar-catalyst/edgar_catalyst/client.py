"""Polite SEC EDGAR client: compliant User-Agent, rate limiting, disk cache, offline mode."""

from __future__ import annotations

import gzip
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import urlsplit

SEC_MAX_RPS = 10.0  # SEC fair-access ceiling; we refuse to be configured above it.
DEFAULT_RPS = 8.0
ALLOWED_HOSTS = frozenset({"data.sec.gov", "www.sec.gov"})
USER_AGENT_ENV = "EDGAR_USER_AGENT"

_EMAIL_RE = re.compile(r"[^@\s<>]+@[^@\s<>]+\.[A-Za-z0-9-]+")
_PLACEHOLDER_RE = re.compile(r"@example\.(com|org|net)\b|your[-_. ]?(name|email|company)", re.I)
_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_ACCESSION_RE = re.compile(r"^\d{10}-\d{2}-\d{6}$")
_XSL_PREFIX_RE = re.compile(r"^xsl[A-Za-z0-9_]+/")
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_NETWORK_ERRORS = (OSError, http.client.HTTPException, EOFError, zlib.error)  # OSError covers URLError, timeouts
_MAX_WAIT_SECONDS = 120.0  # a longer Retry-After ends the run instead of being cut short
_BLOCK_PAGE_RE = re.compile(rb"Request Rate Threshold Exceeded|Undeclared Automated Tool", re.I)


class EdgarError(Exception):
    """Base error for this package."""


class OfflineMissError(EdgarError):
    """Offline mode was asked for a document that is not in the fixtures or cache."""


class EdgarHTTPError(EdgarError):
    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"HTTP {status} for {url}")
        self.status = status
        self.url = url


class EdgarNetworkError(EdgarError):
    """The connection failed on every attempt (timeout, reset, DNS, truncated body)."""


class EdgarBlockedError(EdgarError):
    """SEC is refusing this client. Asking again extends the block, so no more requests are sent."""


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes
    headers: Mapping[str, str]


Transport = Callable[[str, Mapping[str, str]], HttpResponse]


@dataclass(frozen=True)
class FilingRef:
    cik: int
    accession: str
    form: str
    filing_date: date
    report_date: date | None
    primary_document: str
    items: tuple[str, ...] = ()


def validate_user_agent(user_agent: str) -> str:
    """SEC requires a descriptive User-Agent with a real contact email."""
    ua = " ".join(user_agent.split())
    match = _EMAIL_RE.search(ua)
    if not match:
        raise ValueError("User-Agent must include a contact email, e.g. 'Jane Doe jane@firm.com'")
    if _PLACEHOLDER_RE.search(ua):
        raise ValueError("User-Agent looks like a placeholder; use your real name and email")
    if not ua.replace(match.group(0), "").strip():
        raise ValueError("User-Agent must name the person or app as well as the email")
    return ua


class RateLimiter:
    """Evenly spaces calls so no more than `max_per_second` start in any one-second span."""

    def __init__(
        self,
        max_per_second: float = DEFAULT_RPS,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not 0 < max_per_second <= SEC_MAX_RPS:
            raise ValueError(f"max_per_second must be in (0, {SEC_MAX_RPS:g}]")
        self.max_per_second = max_per_second
        self._interval = 1.0 / max_per_second
        self._clock = clock
        self._sleep = sleep
        self._next_allowed: float | None = None
        self._lock = threading.Lock()

    def acquire(self) -> float:
        """Block until the next slot; returns the seconds waited."""
        with self._lock:
            now = self._clock()
            waited = 0.0
            if self._next_allowed is not None and now < self._next_allowed:
                waited = self._next_allowed - now
                self._sleep(waited)
                now = max(self._clock(), self._next_allowed)
            self._next_allowed = now + self._interval
            return waited


def urllib_transport(url: str, headers: Mapping[str, str]) -> HttpResponse:
    request = urllib.request.Request(url, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            status, body, raw_headers = resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as exc:
        status, body, raw_headers = exc.code, exc.read(), exc.headers
    lowered = {k.lower(): v for k, v in raw_headers.items()}
    if lowered.get("content-encoding", "").lower() == "gzip":
        body = gzip.decompress(body)
    return HttpResponse(status, body, lowered)


def _relative_path(url: str) -> Path:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise EdgarError(f"Refusing non-SEC URL: {url}")
    if parts.query or parts.fragment:
        raise EdgarError(f"Unsupported URL (query/fragment): {url}")
    segments = [s for s in parts.path.split("/") if s]
    if not segments or any(not _SEGMENT_RE.match(s) or s in {".", ".."} for s in segments):
        raise EdgarError(f"Unsafe URL path: {url}")
    return Path(parts.hostname, *segments)


def _usable(body: bytes, check: Callable[[bytes], object] | None) -> bool:
    if check is None:
        return True
    try:
        check(body)
    except ValueError:
        return False
    return True


class EdgarClient:
    """Fetches EDGAR documents. Lookup order: fixtures, disk cache, then the network.

    In offline mode the network is never used; a miss raises OfflineMissError.
    """

    def __init__(
        self,
        user_agent: str | None = None,
        *,
        cache_dir: str | Path | None = None,
        fixture_dir: str | Path | None = None,
        offline: bool = False,
        max_requests_per_second: float = DEFAULT_RPS,
        transport: Transport | None = None,
        rate_limiter: RateLimiter | None = None,
        max_retries: int = 3,
        mutable_ttl_seconds: float | None = 21_600.0,
        sleep: Callable[[float], None] = time.sleep,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self.offline = offline
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.fixture_dir = Path(fixture_dir) if fixture_dir is not None else None
        self.user_agent = ""
        if not offline:
            raw = user_agent or os.environ.get(USER_AGENT_ENV, "")
            if not raw:
                raise ValueError(f"A User-Agent is required (argument or ${USER_AGENT_ENV})")
            self.user_agent = validate_user_agent(raw)
        self._transport = transport or urllib_transport
        self._limiter = rate_limiter or RateLimiter(max_requests_per_second, sleep=sleep)
        self._max_retries = max_retries
        self._mutable_ttl = mutable_ttl_seconds
        self._sleep = sleep
        self._wall_clock = wall_clock
        self.network_requests = 0
        self.blocked_reason = ""  # set once SEC refuses us; cached documents still work

    # -- raw fetch ---------------------------------------------------------

    def fetch(self, url: str, *, mutable: bool = False, check: Callable[[bytes], object] | None = None) -> bytes:
        """Return the document at `url`. `mutable` documents expire from the cache.

        `check` raises ValueError for an unusable body, which is then neither cached nor reused.
        """
        rel = _relative_path(url)
        if self.fixture_dir is not None and (self.fixture_dir / rel).is_file():
            return (self.fixture_dir / rel).read_bytes()
        cached = self.cache_dir / rel if self.cache_dir is not None else None
        if cached is not None and cached.is_file() and (self.offline or self._fresh(cached, mutable)):
            body = cached.read_bytes()
            if self.offline or _usable(body, check):
                return body
        if self.offline:
            raise OfflineMissError(f"Offline and not in fixtures/cache: {url}")
        body = self._download(url)
        if not _usable(body, check):
            raise EdgarError(f"SEC returned an unreadable document for {url}")
        if cached is not None:
            cached.parent.mkdir(parents=True, exist_ok=True)
            tmp = cached.with_name(cached.name + ".tmp")
            tmp.write_bytes(body)
            tmp.replace(cached)
        return body

    def _fresh(self, path: Path, mutable: bool) -> bool:
        if not mutable or self._mutable_ttl is None:
            return True
        return self._wall_clock() - path.stat().st_mtime < self._mutable_ttl

    def _download(self, url: str) -> bytes:
        headers = {
            "User-Agent": self.user_agent,
            "Accept-Encoding": "gzip",
            "Host": urlsplit(url).hostname or "",
        }
        if self.blocked_reason:
            raise EdgarBlockedError(self.blocked_reason)
        for attempt in range(self._max_retries + 1):
            last = attempt == self._max_retries
            self._limiter.acquire()
            self.network_requests += 1
            try:
                response = self._transport(url, headers)
            except _NETWORK_ERRORS as exc:
                if last:
                    raise EdgarNetworkError(f"No response from {url} after {attempt + 1} attempts: {exc}") from exc
                self._sleep(float(2**attempt))
                continue
            if _BLOCK_PAGE_RE.search(response.body[:4096]):
                raise self._block("SEC is rate-limiting this address or rejecting its User-Agent")
            if response.status == 200:
                return response.body
            if response.status in _RETRY_STATUSES and not last:
                delay = self._retry_delay(response, attempt)
                if delay > _MAX_WAIT_SECONDS:
                    raise self._block(f"SEC asked for a {delay:,.0f}-second pause (HTTP {response.status})")
                self._sleep(delay)
                continue
            if response.status == 429:
                raise self._block("SEC is still rate-limiting after every retry (HTTP 429)")
            # The archive answers 403 AccessDenied for a single missing file; any other 403 is a block.
            if response.status == 403 and b"<Code>AccessDenied</Code>" not in response.body:
                raise self._block("SEC refused the request (HTTP 403); check the User-Agent and request rate")
            raise EdgarHTTPError(response.status, url)
        raise AssertionError("unreachable")

    def _block(self, reason: str) -> EdgarBlockedError:
        self.blocked_reason = f"{reason}. No further requests were sent; wait at least 10 minutes."
        return EdgarBlockedError(self.blocked_reason)

    def _retry_delay(self, response: HttpResponse, attempt: int) -> float:
        """Seconds to wait: Retry-After as seconds or an HTTP date, else exponential backoff."""
        raw = response.headers.get("retry-after", "").strip()
        backoff = float(2**attempt)
        if raw.isascii() and raw.isdigit():
            return float(raw)
        try:
            when: datetime = parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return backoff
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(when.timestamp() - self._wall_clock(), backoff)

    def fetch_json(self, url: str, *, mutable: bool = False) -> dict[str, Any]:
        try:
            data = json.loads(self.fetch(url, mutable=mutable, check=json.loads))
        except ValueError as exc:
            raise EdgarError(f"Expected JSON from {url}: {exc}") from exc
        if not isinstance(data, dict):
            raise EdgarError(f"Expected a JSON object from {url}")
        return data

    # -- EDGAR endpoints ---------------------------------------------------

    def company_facts(self, cik: int) -> dict[str, Any]:
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
        return self.fetch_json(url, mutable=True)

    def submissions(self, cik: int) -> dict[str, Any]:
        return self.fetch_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", mutable=True)

    def ticker_map(self) -> dict[str, int]:
        data = self.fetch_json("https://www.sec.gov/files/company_tickers.json", mutable=True)
        return {str(row["ticker"]).upper(): int(row["cik_str"]) for row in data.values()}

    def resolve_cik(self, identifier: str) -> int:
        """Accept a CIK (digits) or a ticker symbol."""
        ident = identifier.strip()
        if ident.isdigit():
            return int(ident)
        try:
            return self.ticker_map()[ident.upper()]
        except KeyError:
            raise EdgarError(f"Unknown ticker: {identifier}") from None

    def list_filings(self, cik: int, forms: Iterable[str] | None = None) -> list[FilingRef]:
        """Recent filings, newest first, from the submissions index."""
        return parse_filing_index(cik, self.submissions(cik), forms)

    def filing_document(self, cik: int, accession: str, document: str) -> bytes:
        if not _ACCESSION_RE.match(accession):
            raise EdgarError(f"Bad accession number: {accession}")
        folder = accession.replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{document}"
        return self.fetch(url)

    def filing_text(self, filing: FilingRef) -> str:
        raw = self.filing_document(filing.cik, filing.accession, filing.primary_document)
        return raw.decode("utf-8", errors="replace")

    def form4_xml(self, filing: FilingRef) -> bytes:
        """Raw ownership XML. The index lists the XSL-rendered path; strip that prefix."""
        document = _XSL_PREFIX_RE.sub("", filing.primary_document)
        return self.filing_document(filing.cik, filing.accession, document)


def parse_filing_index(
    cik: int, submissions: Mapping[str, Any], forms: Iterable[str] | None = None
) -> list[FilingRef]:
    recent = submissions.get("filings", {}).get("recent", {})
    wanted = set(forms) if forms is not None else None
    accessions = recent.get("accessionNumber", [])
    items_col = recent.get("items", [""] * len(accessions))
    out: list[FilingRef] = []
    for i, accession in enumerate(accessions):
        form = recent["form"][i]
        if wanted is not None and form not in wanted:
            continue
        report = recent["reportDate"][i]
        out.append(
            FilingRef(
                cik=cik,
                accession=accession,
                form=form,
                filing_date=date.fromisoformat(recent["filingDate"][i]),
                report_date=date.fromisoformat(report) if report else None,
                primary_document=recent["primaryDocument"][i],
                items=tuple(s.strip() for s in str(items_col[i]).split(",") if s.strip()),
            )
        )
    out.sort(key=lambda f: (f.filing_date, f.accession), reverse=True)
    return out
