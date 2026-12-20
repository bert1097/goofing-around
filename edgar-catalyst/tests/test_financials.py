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
        ("2024-12-31", 130 * M),  # never reported: FY 460 - nine-month 330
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
    assert by_end["2025-03-31"].revenue_qoq == pytest.approx(125 / 130 - 1, abs=1e-6)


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
    assert snap.fcf_margin_ttm == pytest.approx(60 / (130 + 125 + 143 + 162), abs=1e-6)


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
    assert snap.free_cash_flow == 26 * M
    assert any("capex" in note for note in snap.notes)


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
