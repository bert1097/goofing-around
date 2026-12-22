from __future__ import annotations

import json
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

from edgar_catalyst import cli
from edgar_catalyst.client import EdgarBlockedError, EdgarClient, FilingRef
from edgar_catalyst.dossier import render_html, to_json, write_outputs
from edgar_catalyst.pipeline import PipelineConfig, build_watchlist_dossier

from .conftest import CIK, FIXTURES

AS_OF = date(2025, 12, 1)


class _Balance(HTMLParser):
    VOID = {"meta", "br", "hr", "img", "input", "link"}

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        assert self.stack and self.stack.pop() == tag, f"unbalanced </{tag}>"


def test_end_to_end_offline_dossier(offline_client: EdgarClient) -> None:
    dossier = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF)
    assert dossier["research_only"] is True and dossier["errors"] == []
    (company,) = dossier["companies"]
    assert (company["cik"], company["ticker"], company["name"]) == (CIK, "NWRB", "Northwind Robotics Corp")
    assert dossier["complete"] is True and company["gaps"] == []
    assert company["notes"] == ["Form 4/A 0001999001-25-000047 replaced 1 trade(s) from 0001999001-25-000045."]

    assert company["financials"]["revenue_yoy"] == pytest.approx(0.35)
    assert company["financials"]["net_debt"]["net_debt"] == 65_000_000

    diff = company["filing_diff"]
    assert diff["form"] == "10-Q"
    assert (diff["current"]["report_date"], diff["previous"]["report_date"]) == ("2025-09-30", "2025-06-30")
    by_section = {s["section"]: s for s in diff["sections"]}
    assert (by_section["risk_factors"]["added_count"], by_section["risk_factors"]["removed_count"]) == (1, 1)
    assert by_section["mdna"]["modified_count"] == 3

    insiders = company["insiders"]
    assert insiders["filings_parsed"] == 8
    (cluster,) = insiders["buy_clusters"]
    assert cluster["insider_count"] == 3 and cluster["total_value"] == pytest.approx(532_100)
    kinds = [t["kind"] for t in insiders["transactions"]]
    assert kinds.count("open_market_buy") == 4 and kinds.count("planned_sale_10b5_1") == 2

    assert [(e["filing_date"], [i["code"] for i in e["items"]]) for e in company["recent_8k"]] == [
        ("2025-11-04", ["2.02", "9.01"]),
        ("2025-08-18", ["5.02"]),
    ]
    categories = [s["category"] for s in company["signals"]]
    assert categories[0] == "insider_buy_cluster"
    assert {"risk_factors_changes", "revenue_growth", "share_count"} <= set(categories)
    assert offline_client.network_requests == 0


def test_output_is_deterministic_and_json_round_trips(offline_client: EdgarClient) -> None:
    first = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF)
    second = build_watchlist_dossier(EdgarClient(offline=True, fixture_dir=FIXTURES), [str(CIK)], AS_OF)
    second["companies"][0]["ticker"] = "NWRB"
    assert to_json(first) == to_json(second)
    assert render_html(first) == render_html(second)
    assert json.loads(to_json(first)) == first


def test_point_in_time_run_sees_only_earlier_filings(offline_client: EdgarClient) -> None:
    dossier = build_watchlist_dossier(offline_client, ["NWRB"], date(2025, 11, 1))
    (company,) = dossier["companies"]
    assert company["insiders"]["buy_clusters"] == []
    assert company["financials"]["period_end"] == "2025-06-30"
    # The Q2 10-Q is now the latest, and the Q1 10-Q document is not in the fixtures.
    assert company["filing_diff"] is None
    assert dossier["complete"] is False
    (gap,) = [g for g in company["gaps"] if g["severity"] == "failed"]
    assert "Filing comparison could not be loaded" in gap["text"]


def test_cluster_threshold_is_configurable(offline_client: EdgarClient) -> None:
    config = PipelineConfig(cluster_min_insiders=4)
    (company,) = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF, config)["companies"]
    assert company["insiders"]["buy_clusters"] == []
    short = PipelineConfig(form4_lookback_days=30)
    (company,) = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF, short)["companies"]
    assert {t["kind"] for t in company["insiders"]["transactions"]} == {"open_market_buy"}


def test_unknown_company_is_reported_not_fatal(offline_client: EdgarClient) -> None:
    dossier = build_watchlist_dossier(offline_client, ["ZZZZ", "NWRB", "AAPL"], AS_OF)
    assert [c["ticker"] for c in dossier["companies"]] == ["NWRB"]
    assert [e["identifier"] for e in dossier["errors"]] == ["ZZZZ", "AAPL"]
    assert "ZZZZ" in render_html(dossier)


def test_html_is_single_file_well_formed_and_complete(offline_client: EdgarClient) -> None:
    html = render_html(build_watchlist_dossier(offline_client, ["NWRB"], AS_OF))
    parser = _Balance()
    parser.feed(html)
    assert parser.stack == []
    assert not {"script", "link", "img", "iframe"} & set(parser.tags)
    assert "http://" not in html and "https://" not in html
    for expected in (
        "NWRB · Northwind Robotics Corp",
        "Open-market buy cluster:",
        "10b5-1 plan sale",
        "<del>38%</del>",
        "<ins>46%</ins>",
        "Department of Commerce",
        "+35.0%",
        "$65.0M",
        "Results of operations (earnings)",
        "Research only.",
    ):
        assert expected in html, expected


def test_html_escapes_filing_text(offline_client: EdgarClient) -> None:
    dossier = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF)
    company = dossier["companies"][0]
    company["name"] = "<script>alert(1)</script>"
    company["insiders"]["transactions"][0]["owner_name"] = '"><img src=x onerror=alert(1)>'
    company["filing_diff"]["sections"][0]["added"][0]["text"] = "<b>bold</b> & <i>risky</i>"
    html = render_html(dossier)
    assert "<script>" not in html and "<img" not in html and "<b>bold" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_cli_writes_json_and_html(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["NWRB", "--offline", "--fixtures", str(FIXTURES), "--as-of", "2025-12-01"]
    code = cli.main([*args, "--out", str(tmp_path / "out"), "--cache-dir", str(tmp_path / "cache")])
    assert code == 0
    data = json.loads((tmp_path / "out" / "dossier-2025-12-01.json").read_text())
    assert data["as_of"] == "2025-12-01" and len(data["companies"]) == 1
    assert (tmp_path / "out" / "dossier-2025-12-01.html").read_text().startswith("<!DOCTYPE html>")
    assert "Wrote" in capsys.readouterr().out


def test_cli_fails_cleanly_without_user_agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EDGAR_USER_AGENT", raising=False)
    with pytest.raises(SystemExit) as info:
        cli.main(["NWRB", "--out", str(tmp_path)])
    assert info.value.code == 2


def test_write_outputs_creates_directory(tmp_path: Path, offline_client: EdgarClient) -> None:
    dossier = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF)
    json_path, html_path = write_outputs(dossier, tmp_path / "a" / "b")
    assert json_path.is_file() and html_path.is_file()


# -- gaps in the data -------------------------------------------------------------


class _BlockedArchive(EdgarClient):
    """SEC serves the JSON indexes but refuses every filing document."""

    def filing_text(self, filing: FilingRef) -> str:
        raise EdgarBlockedError("SEC refused the request (HTTP 403)")

    def form4_xml(self, filing: FilingRef) -> bytes:
        raise EdgarBlockedError("SEC refused the request (HTTP 403)")


def test_failed_documents_are_never_reported_as_nothing_notable() -> None:
    dossier = build_watchlist_dossier(_BlockedArchive(offline=True, fixture_dir=FIXTURES), ["NWRB"], AS_OF)
    (company,) = dossier["companies"]
    assert dossier["complete"] is False
    assert (company["insiders"]["filings_parsed"], company["insiders"]["filings_failed"]) == (0, 8)
    assert [g["severity"] for g in company["gaps"]] == ["failed", "failed"]
    company["signals"] = []
    html = render_html(dossier)
    assert "Nothing notable" not in html and "some data could not be loaded" in html
    assert "8 of 8 Form 4 filings could not be read" in html


def test_trades_in_other_companies_are_not_counted(offline_client: EdgarClient, monkeypatch: pytest.MonkeyPatch) -> None:
    real = EdgarClient.form4_xml

    def other_issuer(self: EdgarClient, filing: FilingRef) -> bytes:
        return real(self, filing).replace(b"<issuerCik>0001999001", b"<issuerCik>0000000777")

    monkeypatch.setattr(EdgarClient, "form4_xml", other_issuer)
    (company,) = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF)["companies"]
    assert company["insiders"]["transactions"] == [] and company["insiders"]["buy_clusters"] == []
    assert any("other companies' stock" in n for n in company["notes"])


def test_stale_financials_are_flagged_and_give_no_signals(offline_client: EdgarClient) -> None:
    (company,) = build_watchlist_dossier(offline_client, ["NWRB"], date(2026, 9, 1))["companies"]
    assert any("Financial figures are old" in g["text"] for g in company["gaps"])
    assert not {"revenue_growth", "gross_margin", "share_count"} & {s["category"] for s in company["signals"]}


def test_malformed_company_data_does_not_lose_the_rest(
    offline_client: EdgarClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(EdgarClient, "company_facts", lambda self, cik: {"cik": cik, "facts": {"us-gaap": []}})
    dossier = build_watchlist_dossier(offline_client, ["NWRB"], AS_OF)
    assert dossier["complete"] is False and dossier["companies"][0]["insiders"]["buy_clusters"]


def test_cli_reports_gaps_and_exits_non_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["NWRB", "--offline", "--fixtures", str(FIXTURES), "--as-of", "2025-11-01", "--out", str(tmp_path)])
    assert code == 1
    assert "failed: NWRB: Filing comparison could not be loaded" in capsys.readouterr().err
