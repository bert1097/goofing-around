from __future__ import annotations

import json
import os
import urllib.error
from datetime import date
from pathlib import Path
from typing import Mapping

import pytest

from edgar_catalyst.client import (
    EdgarBlockedError,
    EdgarClient,
    EdgarError,
    EdgarHTTPError,
    EdgarNetworkError,
    HttpResponse,
    OfflineMissError,
    RateLimiter,
    validate_user_agent,
)

from .conftest import CIK, FIXTURES

UA = "Catalyst Research research-bot@catalyst-research.test"
FACTS_URL = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK:010d}.json"


class FakeClock:
    """Monotonic clock whose sleep() simply advances time."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeTransport:
    def __init__(self, responses: list[HttpResponse | Exception] | None = None) -> None:
        self.responses = responses or []
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, headers: Mapping[str, str]) -> HttpResponse:
        self.calls.append((url, dict(headers)))
        if self.responses:
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response
        return HttpResponse(200, json.dumps({"url": url}).encode(), {})


def make_client(tmp_path: Path, transport: FakeTransport, clock: FakeClock, **kwargs: object) -> EdgarClient:
    limiter = RateLimiter(8, clock=clock, sleep=clock.sleep)
    return EdgarClient(
        UA, cache_dir=tmp_path, transport=transport, rate_limiter=limiter, sleep=clock.sleep, **kwargs  # type: ignore[arg-type]
    )


# -- rate limiter -----------------------------------------------------------


def test_rate_limiter_never_exceeds_limit_in_any_one_second_window() -> None:
    clock = FakeClock()
    limiter = RateLimiter(8, clock=clock, sleep=clock.sleep)
    stamps = []
    for _ in range(100):
        limiter.acquire()
        stamps.append(clock.now)
    for i, start in enumerate(stamps):
        in_window = [t for t in stamps[i:] if t < start + 1.0 - 1e-9]
        assert len(in_window) <= 8
    assert stamps[-1] - stamps[0] == pytest.approx(99 / 8)


def test_rate_limiter_does_not_sleep_when_idle() -> None:
    clock = FakeClock()
    limiter = RateLimiter(8, clock=clock, sleep=clock.sleep)
    assert limiter.acquire() == 0.0
    clock.now += 5.0
    assert limiter.acquire() == 0.0
    assert clock.sleeps == []
    assert limiter.acquire() == pytest.approx(0.125)


def test_rate_limiter_only_waits_the_remainder() -> None:
    clock = FakeClock()
    limiter = RateLimiter(4, clock=clock, sleep=clock.sleep)
    limiter.acquire()
    clock.now += 0.1
    assert limiter.acquire() == pytest.approx(0.15)


@pytest.mark.parametrize("rate", [0, -1, 10.5, 50])
def test_rate_limiter_rejects_rates_outside_sec_limit(rate: float) -> None:
    with pytest.raises(ValueError):
        RateLimiter(rate)


def test_client_default_rate_is_eight_per_second() -> None:
    client = EdgarClient(UA)
    assert client._limiter.max_per_second == 8.0


# -- user agent ---------------------------------------------------------------


@pytest.mark.parametrize("ua", ["", "python-urllib/3.11", "Jane Doe jane@example.com", "solo@firm.com", "Your Name a@b.co"])
def test_user_agent_must_be_a_real_contact(ua: str) -> None:
    with pytest.raises(ValueError):
        validate_user_agent(ua)


def test_online_client_requires_user_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EDGAR_USER_AGENT", raising=False)
    with pytest.raises(ValueError):
        EdgarClient()
    monkeypatch.setenv("EDGAR_USER_AGENT", UA)
    assert EdgarClient().user_agent == UA


def test_user_agent_header_is_sent(tmp_path: Path) -> None:
    transport, clock = FakeTransport(), FakeClock()
    make_client(tmp_path, transport, clock).fetch(FACTS_URL)
    assert transport.calls[0][1]["User-Agent"] == UA


# -- caching, offline, retries ----------------------------------------------------


def test_second_fetch_is_served_from_disk_cache(tmp_path: Path) -> None:
    transport, clock = FakeTransport(), FakeClock()
    client = make_client(tmp_path, transport, clock)
    first = client.fetch(FACTS_URL)
    assert client.fetch(FACTS_URL) == first
    assert len(transport.calls) == 1 and client.network_requests == 1
    assert (tmp_path / "data.sec.gov/api/xbrl/companyfacts" / f"CIK{CIK:010d}.json").is_file()
    # A brand-new client on the same cache dir needs no network either.
    other = FakeTransport()
    assert make_client(tmp_path, other, clock).fetch(FACTS_URL) == first
    assert other.calls == []


def test_mutable_documents_expire_but_filings_do_not(tmp_path: Path) -> None:
    transport, clock = FakeTransport(), FakeClock()
    wall = [1_000_000.0]
    client = make_client(tmp_path, transport, clock, mutable_ttl_seconds=3600.0, wall_clock=lambda: wall[0])
    filing_url = f"https://www.sec.gov/Archives/edgar/data/{CIK}/000199900125000040/nwrb-20250930.htm"
    client.fetch(FACTS_URL, mutable=True)
    client.fetch(filing_url)
    for path in tmp_path.rglob("*.*"):
        os.utime(path, (wall[0], wall[0]))
    wall[0] += 1800
    client.fetch(FACTS_URL, mutable=True)
    assert len(transport.calls) == 2
    wall[0] += 7200
    client.fetch(FACTS_URL, mutable=True)
    client.fetch(filing_url)
    assert [url for url, _ in transport.calls] == [FACTS_URL, filing_url, FACTS_URL]


def test_offline_mode_reads_fixtures_and_never_calls_transport() -> None:
    transport = FakeTransport()
    client = EdgarClient(offline=True, fixture_dir=FIXTURES, transport=transport)
    assert client.company_facts(CIK)["entityName"] == "Northwind Robotics Corp"
    assert client.resolve_cik("nwrb") == CIK
    assert client.resolve_cik("0001999001") == CIK
    with pytest.raises(OfflineMissError):
        client.company_facts(42)
    with pytest.raises(EdgarError):
        client.resolve_cik("NOPE")
    assert transport.calls == [] and client.network_requests == 0


def test_retries_on_429_and_honours_retry_after(tmp_path: Path) -> None:
    clock = FakeClock()
    transport = FakeTransport(
        [HttpResponse(429, b"", {"retry-after": "7"}), HttpResponse(503, b"", {}), HttpResponse(200, b"{}", {})]
    )
    assert make_client(tmp_path, transport, clock).fetch(FACTS_URL) == b"{}"
    assert len(transport.calls) == 3
    assert 7.0 in clock.sleeps and 2.0 in clock.sleeps


def test_gives_up_after_max_retries_and_does_not_cache_errors(tmp_path: Path) -> None:
    clock = FakeClock()
    transport = FakeTransport([HttpResponse(503, b"", {})] * 4)
    client = make_client(tmp_path, transport, clock)
    with pytest.raises(EdgarHTTPError) as info:
        client.fetch(FACTS_URL)
    assert info.value.status == 503 and len(transport.calls) == 4
    assert not list(tmp_path.rglob("*.json"))


def test_a_missing_document_is_not_retried_and_does_not_stop_the_run(tmp_path: Path) -> None:
    denied = HttpResponse(403, b"<Error><Code>AccessDenied</Code></Error>", {})
    for response in (denied, HttpResponse(404, b"", {})):
        transport = FakeTransport([response])
        client = make_client(tmp_path / str(response.status), transport, FakeClock())
        with pytest.raises(EdgarHTTPError):
            client.fetch(FACTS_URL)
        assert len(transport.calls) == 1
        client.fetch(FACTS_URL)


@pytest.mark.parametrize(
    "responses",
    [
        [HttpResponse(403, b"", {})],
        [HttpResponse(200, b"<html>Your Request Originates from an Undeclared Automated Tool</html>", {})],
        [HttpResponse(429, b"", {"retry-after": "600"})],
        [HttpResponse(429, b"", {})] * 4,
    ],
)
def test_no_more_requests_once_sec_blocks_us(tmp_path: Path, responses: list[HttpResponse | Exception]) -> None:
    transport = FakeTransport(list(responses))
    client = make_client(tmp_path, transport, FakeClock())
    with pytest.raises(EdgarBlockedError):
        client.fetch(FACTS_URL)
    with pytest.raises(EdgarBlockedError):
        client.submissions(CIK)
    assert len(transport.calls) == len(responses)
    assert not list(tmp_path.rglob("*.json"))


def test_network_errors_are_retried_then_reported(tmp_path: Path) -> None:
    flaky = FakeTransport([urllib.error.URLError("reset"), TimeoutError(), HttpResponse(200, b"{}", {})])
    assert make_client(tmp_path / "a", flaky, FakeClock()).fetch(FACTS_URL) == b"{}"
    down = FakeTransport([ConnectionResetError()] * 4)
    with pytest.raises(EdgarNetworkError):
        make_client(tmp_path / "b", down, FakeClock()).fetch(FACTS_URL)
    assert len(down.calls) == 4


def test_retry_after_may_be_a_date(tmp_path: Path) -> None:
    clock = FakeClock()
    busy = HttpResponse(503, b"", {"retry-after": "Thu, 01 Jan 1970 00:00:30 GMT"})
    client = make_client(tmp_path, FakeTransport([busy]), clock, wall_clock=lambda: 10.0)
    client.fetch(FACTS_URL)
    assert 20.0 in clock.sleeps


def test_a_page_that_is_not_json_is_neither_cached_nor_reused(tmp_path: Path) -> None:
    transport = FakeTransport([HttpResponse(200, b"<html>maintenance</html>", {})])
    client = make_client(tmp_path, transport, FakeClock())
    with pytest.raises(EdgarError):
        client.company_facts(CIK)
    assert not list(tmp_path.rglob("*.json"))
    client.company_facts(CIK)
    (cached,) = tmp_path.rglob("*.json")
    cached.write_bytes(b"{trunc")
    assert client.company_facts(CIK)["url"] == FACTS_URL


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/data.json",
        "http://data.sec.gov/submissions/CIK0000000001.json",
        "https://www.sec.gov/Archives/../../etc/passwd",
        "https://www.sec.gov/files/a.json?x=1",
    ],
)
def test_refuses_non_sec_or_unsafe_urls(tmp_path: Path, url: str) -> None:
    transport = FakeTransport()
    with pytest.raises(EdgarError):
        make_client(tmp_path, transport, FakeClock()).fetch(url)
    assert transport.calls == []


def test_every_network_request_goes_through_the_rate_limiter(tmp_path: Path) -> None:
    transport, clock = FakeTransport(), FakeClock()
    client = make_client(tmp_path, transport, clock)
    start = clock.now
    for cik in range(1, 18):
        client.submissions(cik)
    assert len(transport.calls) == 17
    assert clock.now - start == pytest.approx(16 / 8)


# -- endpoints ------------------------------------------------------------------


def test_list_filings_is_newest_first_and_filterable(offline_client: EdgarClient) -> None:
    filings = offline_client.list_filings(CIK)
    assert [f.filing_date for f in filings] == sorted((f.filing_date for f in filings), reverse=True)
    ten_qs = offline_client.list_filings(CIK, {"10-Q"})
    assert [f.report_date for f in ten_qs] == [date(2025, 9, 30), date(2025, 6, 30), date(2025, 3, 31)]
    eight_k = offline_client.list_filings(CIK, {"8-K"})[0]
    assert eight_k.items == ("2.02", "9.01")


def test_form4_xml_strips_the_xsl_rendering_prefix(offline_client: EdgarClient) -> None:
    filing = next(f for f in offline_client.list_filings(CIK, {"4"}) if f.accession.endswith("000044"))
    assert filing.primary_document == "xslF345X05/form4.xml"
    assert offline_client.form4_xml(filing).startswith(b"<?xml")


def test_filing_document_rejects_bad_accession(offline_client: EdgarClient) -> None:
    with pytest.raises(EdgarError):
        offline_client.filing_document(CIK, "../../secrets", "x.htm")
