from __future__ import annotations

import copy
import json
from datetime import date
from typing import Any

import pytest

from edgar_catalyst.financials import build_snapshot

from .conftest import CIK, FIXTURES

M = 1_000_000


@pytest.fixture(scope="module")
def facts() -> dict[str, Any]:
    path = FIXTURES / "data.sec.gov/api/xbrl/companyfacts" / f"CIK{CIK:010d}.json"
    data: dict[str, Any] = json.loads(path.read_text())
    return data


def gaap(facts: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = facts["facts"]["us-gaap"]
    return out


def test_quarterly_revenue_including_derived_q4_and_tag_switch(facts: dict[str, Any]) -> None:
    snap = build_snapshot(facts)
    assert snap.entity_name == "Northwind Robotics Corp" and snap.cik == CIK
    assert snap.period_end == date(2025, 9, 30)
    assert [(q.period_end.isoformat(), q.revenue) for q in snap.quarters] == [
        ("2024-03-31", 100 * M),  # only under the old `Revenues` tag
        ("2024-06-30", 110 * M),
        ("2024-09-30", 120 * M),  # restated from 119 by the later filing
        ("2024-12-31", 131 * M),  # never reported: FY 460 - nine-month 329, both as filed at the time
        ("2025-03-31", 125 * M),
        ("2025-06-30", 143 * M),
        ("2025-09-30", 162 * M),
    ]


def test_revenue_growth(facts: dict[str, Any]) -> None:
    snap = build_snapshot(facts)
    assert snap.revenue_yoy == pytest.approx(162 / 120 - 1, abs=1e-6)
    assert snap.revenue_qoq == pytest.approx(162 / 143 - 1, abs=1e-6)
    by_end = {q.period_end.isoformat(): q for q in snap.quarters}
    assert by_end["2025-03-31"].revenue_yoy == pytest.approx(0.25)
    assert by_end["2025-06-30"].revenue_yoy == pytest.approx(0.30)
    assert by_end["2024-12-31"].revenue_yoy is None  # no year-ago quarter on file
    assert by_end["2025-03-31"].revenue_qoq == pytest.approx(125 / 131 - 1, abs=1e-6)


def test_margins_and_trend(facts: dict[str, Any]) -> None:
    snap = build_snapshot(facts)
    assert snap.gross_margin == pytest.approx(0.45)  # (162 - 89.1) / 162, gross profit derived from cost
    assert snap.gross_margin_change_yoy_pp == pytest.approx((0.45 - 50 / 120) * 100, abs=1e-3)
    assert snap.gross_margin_trend == "expanding"
    assert snap.operating_margin == pytest.approx(0.15)
    assert snap.operating_margin_change_yoy_pp == pytest.approx(2.5, abs=1e-3)
    assert snap.operating_margin_trend == "expanding"
    assert snap.quarters[-1].gross_profit == pytest.approx(72.9 * M)


def test_free_cash_flow_from_year_to_date_cash_flows(facts: dict[str, Any]) -> None:
    snap = build_snapshot(facts)
    fcf = [(q.operating_cash_flow, q.capex, q.free_cash_flow) for q in snap.quarters]
    assert fcf == [
        (12 * M, 4 * M, 8 * M),
        (15 * M, 5 * M, 10 * M),
        (18 * M, 6 * M, 12 * M),
        (21 * M, 7 * M, 14 * M),
        (16 * M, 5 * M, 11 * M),
        (22 * M, 6 * M, 16 * M),
        (26 * M, 7 * M, 19 * M),
    ]
    assert snap.free_cash_flow == 19 * M
    assert snap.free_cash_flow_ttm == (14 + 11 + 16 + 19) * M
    assert snap.fcf_margin_ttm == pytest.approx(60 / (131 + 125 + 143 + 162), abs=1e-6)


def test_dilution_compares_like_for_like_quarters(facts: dict[str, Any]) -> None:
    snap = build_snapshot(facts)
    # Year-to-date weighted averages (52.0M for nine months) must not be used or differenced.
    assert snap.diluted_shares == 52.5 * M and snap.diluted_shares_basis == "quarter"
    assert snap.share_dilution_yoy == pytest.approx(0.05)


def test_net_debt(facts: dict[str, Any]) -> None:
    nd = build_snapshot(facts).net_debt
    assert nd is not None and nd.as_of == date(2025, 9, 30)
    assert (nd.cash, nd.short_term_investments) == (80 * M, 20 * M)
    assert nd.debt_components == {
        "LongTermDebtNoncurrent": 150 * M,
        "LongTermDebtCurrent": 10 * M,
        "CommercialPaper": 5 * M,
    }
    assert nd.total_debt == 165 * M and nd.net_debt == 65 * M


def test_point_in_time_ignores_later_filings_and_restatements(facts: dict[str, Any]) -> None:
    snap = build_snapshot(facts, as_of=date(2025, 1, 15))
    assert snap.period_end == date(2024, 9, 30)
    assert snap.quarters[-1].revenue == 119 * M  # as originally reported
    assert snap.revenue_yoy is None
    assert snap.free_cash_flow_ttm is None  # only three quarters known

    after_10k = build_snapshot(facts, as_of=date(2025, 3, 1))
    assert after_10k.period_end == date(2024, 12, 31)
    assert after_10k.quarters[-1].revenue == (460 - 329) * M  # FY less nine-month as then reported
    assert after_10k.free_cash_flow_ttm == (8 + 10 + 12 + 14) * M
    # No Q4-only share count exists, so the full-year figure is used.
    assert after_10k.diluted_shares == 49.8 * M and after_10k.diluted_shares_basis == "fiscal_year"
    assert after_10k.share_dilution_yoy is None
    assert after_10k.net_debt is not None and after_10k.net_debt.net_debt == (160 - 70 - 15) * M


def test_gross_profit_tag_wins_over_derivation(facts: dict[str, Any]) -> None:
    data = copy.deepcopy(facts)
    gaap(data)["GrossProfit"] = {
        "units": {
            "USD": [
                {"start": "2025-07-01", "end": "2025-09-30", "val": 81 * M, "accn": "x", "fy": 2025, "fp": "Q3", "form": "10-Q", "filed": "2025-11-05"}
            ]
        }
    }
    assert build_snapshot(data).gross_margin == pytest.approx(0.5)


def test_debt_current_is_not_double_counted(facts: dict[str, Any]) -> None:
    data = copy.deepcopy(facts)
    row = {"end": "2025-09-30", "val": 15 * M, "accn": "x", "fy": 2025, "fp": "Q3", "form": "10-Q", "filed": "2025-11-05"}
    gaap(data)["DebtCurrent"] = {"units": {"USD": [row]}}
    nd = build_snapshot(data).net_debt
    assert nd is not None and nd.total_debt == 165 * M
    assert set(nd.debt_components) == {"LongTermDebtNoncurrent", "DebtCurrent"}


def test_contracting_margin_and_missing_capex(facts: dict[str, Any]) -> None:
    data = copy.deepcopy(facts)
    del gaap(data)["PaymentsToAcquirePropertyPlantAndEquipment"]
    for row in gaap(data)["OperatingIncomeLoss"]["units"]["USD"]:
        if row["end"] == "2025-09-30":
            row["val"] = row["val"] // 3
    snap = build_snapshot(data)
    assert snap.operating_margin_trend == "contracting"
    # Operating cash flow alone is not free cash flow.
    assert snap.free_cash_flow is None and snap.free_cash_flow_ttm is None
    assert any("capital spending" in note for note in snap.notes)


def test_no_usable_facts() -> None:
    snap = build_snapshot({"cik": 5, "entityName": "Empty Co", "facts": {}})
    assert snap.period_end is None and snap.quarters == () and snap.net_debt is None
    assert snap.revenue_yoy is None and snap.notes


def test_negative_or_zero_base_gives_no_growth_or_margin() -> None:
    def q(start: str, end: str, val: float) -> dict[str, Any]:
        return {"start": start, "end": end, "val": val, "filed": "2025-11-01", "form": "10-Q", "accn": "a"}

    data = {
        "cik": 6,
        "entityName": "Pre-revenue Co",
        "facts": {
            "us-gaap": {
                "Revenues": {"units": {"USD": [q("2024-07-01", "2024-09-30", 0), q("2025-07-01", "2025-09-30", 5 * M)]}},
                "OperatingIncomeLoss": {"units": {"USD": [q("2024-07-01", "2024-09-30", -3 * M)]}},
            }
        },
    }
    snap = build_snapshot(data)
    assert snap.revenue_yoy is None
    assert snap.quarters[0].operating_margin is None


# -- reporting basis, staleness and missing data ------------------------------------


def fact(start: str | None, end: str, val: float, filed: str) -> dict[str, Any]:
    row = {"end": end, "val": val * M, "filed": filed, "form": "10-Q", "accn": filed}
    return row if start is None else {"start": start, **row}


def company(**tags: list[dict[str, Any]]) -> dict[str, Any]:
    return {"cik": 7, "entityName": "Test Co", "facts": {"us-gaap": {t: {"units": {"USD": r}} for t, r in tags.items()}}}


def year(scale: float = 1.0, filed: str = "2025-02-20") -> list[dict[str, Any]]:
    """2024 as filed at the time: quarters of 100, 100 and 100, then a full year of 400."""
    return [
        fact("2024-01-01", "2024-03-31", 100 * scale, "2024-05-01"),
        fact("2024-04-01", "2024-06-30", 100 * scale, "2024-08-01"),
        fact("2024-07-01", "2024-09-30", 100 * scale, "2024-11-01"),
        fact("2024-01-01", "2024-09-30", 300 * scale, "2024-11-01"),
        fact("2024-01-01", "2024-12-31", 400 * scale, filed),
    ]


def revenue_by_end(data: dict[str, Any], as_of: date | None = None) -> dict[str, float | None]:
    return {q.period_end.isoformat(): q.revenue for q in build_snapshot(data, as_of=as_of).quarters}


def test_later_recast_of_nine_months_does_not_change_derived_q4() -> None:
    # In 2025 a business was sold and the 2024 nine months were refiled as 180.
    recast = [
        fact("2024-01-01", "2024-09-30", 180, "2025-11-01"),
        fact("2024-07-01", "2024-09-30", 60, "2025-11-01"),
        fact("2025-07-01", "2025-09-30", 66, "2025-11-01"),
    ]
    assert revenue_by_end(company(Revenues=[*year(), *recast]))["2024-12-31"] == 100 * M


def test_q4_is_unknown_when_the_annual_report_recast_the_year() -> None:
    # The 10-K reports the year without the sold business, and shows Q3 as 60 instead of 100.
    rows = [*year()[:4], fact("2024-01-01", "2024-12-31", 240, "2025-02-20"), fact("2024-07-01", "2024-09-30", 60, "2025-02-20")]
    data = company(Revenues=rows)
    assert "2024-12-31" not in revenue_by_end(data)
    assert any("2024-12-31" in n and "recast" in n for n in build_snapshot(data).notes)


def test_unchanged_refiling_in_between_does_not_hide_a_recast() -> None:
    # The nine months of 2023 were refiled unchanged in 2024; the 2025 annual report then recast
    # 2023 and 2024. Q4 2023 must come from the filings of the time (400 - 300), not 360 - 300.
    rows = [
        fact("2023-01-01", "2023-09-30", 300, "2023-11-01"),
        fact("2023-01-01", "2023-12-31", 400, "2024-02-20"),
        fact("2023-01-01", "2023-09-30", 300, "2024-11-01"),
        fact("2024-07-01", "2024-09-30", 110, "2024-11-01"),
        fact("2024-07-01", "2024-09-30", 99, "2026-02-20"),
        fact("2023-01-01", "2023-12-31", 360, "2026-02-20"),
    ]
    assert revenue_by_end(company(Revenues=rows))["2023-12-31"] == 100 * M


def test_growth_is_not_computed_across_a_recast() -> None:
    rows = [
        *year(),
        fact("2025-01-01", "2025-03-31", 110, "2025-05-01"),
        fact("2024-01-01", "2024-03-31", 100, "2025-05-01"),
        # The Q2 report is on the new basis: H1 2025 is 130, although Q1 alone was filed as 110.
        fact("2025-04-01", "2025-06-30", 66, "2025-08-01"),
        fact("2025-01-01", "2025-06-30", 130, "2025-08-01"),
        fact("2024-04-01", "2024-06-30", 60, "2025-08-01"),
    ]
    latest = build_snapshot(company(Revenues=rows)).quarters[-1]
    assert latest.revenue_yoy == pytest.approx(0.10)  # against the recast 60
    assert latest.revenue_qoq is None  # 66 on the new basis against 110 on the old one


def test_different_tags_are_not_subtracted_from_each_other() -> None:
    contract = [fact("2024-01-01", "2024-09-30", 180, "2024-11-01"), fact("2024-07-01", "2024-09-30", 60, "2024-11-01")]
    total = [fact("2024-01-01", "2024-12-31", 400, "2025-02-20")]
    data = company(RevenueFromContractWithCustomerExcludingAssessedTax=contract, Revenues=total)
    assert "2024-12-31" not in revenue_by_end(data)


def test_sixteen_week_quarter_is_kept_but_not_compared_with_a_twelve_week_one() -> None:
    rows = [
        fact("2025-02-17", "2025-05-11", 63, "2025-06-01"),  # 12 weeks
        fact("2025-05-12", "2025-08-31", 86, "2025-10-01"),  # 16 weeks
        fact("2024-05-13", "2024-09-01", 80, "2024-10-01"),
    ]
    latest = build_snapshot(company(Revenues=rows)).quarters[-1]
    assert latest.revenue == 86 * M
    assert latest.revenue_yoy == pytest.approx(86 / 80 - 1, abs=1e-6)
    assert latest.revenue_qoq is None


def test_old_figures_are_flagged_as_stale() -> None:
    data = company(Revenues=year())
    assert not build_snapshot(data, as_of=date(2025, 6, 1)).stale
    assert build_snapshot(data, as_of=date(2026, 6, 1)).stale


def test_missing_debt_tag_means_unknown_not_debt_free() -> None:
    cash = [fact(None, "2024-12-31", 50, "2025-02-20")]
    snap = build_snapshot(company(Revenues=year(), CashAndCashEquivalentsAtCarryingValue=cash))
    assert snap.net_debt is not None and snap.net_debt.cash == 50 * M
    assert snap.net_debt.total_debt is None and snap.net_debt.net_debt is None
    assert any("No long-term debt figure" in n for n in snap.notes)


@pytest.mark.parametrize(
    "tag",
    ["ConvertibleLongTermNotesPayable", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebt", "LongTermNotesPayable"],
)
def test_other_long_term_debt_tags_are_counted(tag: str) -> None:
    cash = [fact(None, "2024-12-31", 50, "2025-02-20")]
    debt = {tag: [fact(None, "2024-12-31", 400, "2025-02-20")]}
    nd = build_snapshot(company(Revenues=year(), CashAndCashEquivalentsAtCarryingValue=cash, **debt)).net_debt
    assert nd is not None and nd.net_debt == 350 * M


def test_abandoned_cash_tag_does_not_supply_an_old_balance() -> None:
    cash = [fact(None, "2018-12-31", 50, "2019-02-20")]
    snap = build_snapshot(company(Revenues=year(), CashAndCashEquivalentsAtCarryingValue=cash))
    assert snap.net_debt is None and any("No current cash balance" in n for n in snap.notes)
