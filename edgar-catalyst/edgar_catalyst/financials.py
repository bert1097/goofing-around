"""Financial quality snapshot from SEC XBRL `companyfacts` JSON.

All figures come straight from reported us-gaap facts. Quarters that a company never
reports on their own (Q4, and every cash-flow quarter, which is filed year-to-date) are
derived by subtracting consecutive year-to-date figures.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Sequence

REVENUE_TAGS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
)
COST_TAGS = ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")
GROSS_PROFIT_TAGS = ("GrossProfit",)
OPERATING_INCOME_TAGS = ("OperatingIncomeLoss",)
OCF_TAGS = (
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
)
CAPEX_TAGS = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")
DILUTED_SHARES_TAGS = ("WeightedAverageNumberOfDilutedSharesOutstanding",)
CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue",)
SHORT_TERM_INVESTMENT_TAGS = ("ShortTermInvestments", "MarketableSecuritiesCurrent")

_QUARTER_DAYS = (80, 100)
_YEAR_DAYS = (350, 380)
MARGIN_TREND_THRESHOLD_PP = 0.5


@dataclass(frozen=True)
class _Fact:
    start: date | None
    end: date
    val: float
    filed: date
    priority: int
    tag: str


@dataclass(frozen=True)
class QuarterMetrics:
    period_end: date
    revenue: float | None
    revenue_yoy: float | None
    revenue_qoq: float | None
    gross_profit: float | None
    gross_margin: float | None
    operating_income: float | None
    operating_margin: float | None
    operating_cash_flow: float | None
    capex: float | None
    free_cash_flow: float | None


@dataclass(frozen=True)
class NetDebt:
    as_of: date
    cash: float
    short_term_investments: float
    total_debt: float
    net_debt: float
    debt_components: dict[str, float]


@dataclass(frozen=True)
class FinancialSnapshot:
    cik: int
    entity_name: str
    period_end: date | None
    quarters: tuple[QuarterMetrics, ...]  # oldest first
    revenue_yoy: float | None
    revenue_qoq: float | None
    gross_margin: float | None
    gross_margin_change_yoy_pp: float | None
    gross_margin_trend: str | None  # expanding | contracting | stable
    operating_margin: float | None
    operating_margin_change_yoy_pp: float | None
    operating_margin_trend: str | None
    free_cash_flow: float | None
    free_cash_flow_ttm: float | None
    fcf_margin_ttm: float | None
    diluted_shares: float | None
    diluted_shares_basis: str | None  # quarter | fiscal_year
    share_dilution_yoy: float | None
    net_debt: NetDebt | None
    notes: tuple[str, ...] = field(default=())


def _collect(
    companyfacts: Mapping[str, Any], tags: Sequence[str], unit: str, as_of: date | None
) -> list[_Fact]:
    gaap = companyfacts.get("facts", {}).get("us-gaap", {})
    out: list[_Fact] = []
    for priority, tag in enumerate(tags):
        for row in gaap.get(tag, {}).get("units", {}).get(unit, []):
            filed = date.fromisoformat(row["filed"])
            if as_of is not None and filed > as_of:
                continue
            start = row.get("start")
            out.append(
                _Fact(
                    start=date.fromisoformat(start) if start else None,
                    end=date.fromisoformat(row["end"]),
                    val=float(row["val"]),
                    filed=filed,
                    priority=priority,
                    tag=tag,
                )
            )
    return out


def _latest(a: _Fact | None, b: _Fact) -> _Fact:
    """Most recently filed wins (picks up restatements); ties go to the earlier-listed tag."""
    if a is None or (b.filed, -b.priority) > (a.filed, -a.priority):
        return b
    return a


def _durations(facts: Sequence[_Fact]) -> dict[tuple[date, date], _Fact]:
    table: dict[tuple[date, date], _Fact] = {}
    for f in facts:
        if f.start is not None:
            table[(f.start, f.end)] = _latest(table.get((f.start, f.end)), f)
    return table


def _instants(facts: Sequence[_Fact]) -> dict[date, _Fact]:
    table: dict[date, _Fact] = {}
    for f in facts:
        if f.start is None:
            table[f.end] = _latest(table.get(f.end), f)
    return table


def _days(start: date, end: date) -> int:
    return (end - start).days + 1


def _within(days: int, bounds: tuple[int, int]) -> bool:
    return bounds[0] <= days <= bounds[1]


def quarterly_series(facts: Sequence[_Fact]) -> dict[date, float]:
    """Quarter-end -> single-quarter value, for additive (flow) concepts."""
    table = _durations(facts)
    quarters: dict[date, float] = {}
    by_start: dict[date, list[tuple[date, float]]] = defaultdict(list)
    for (start, end), fact in table.items():
        if _within(_days(start, end), _QUARTER_DAYS):
            quarters[end] = fact.val
        by_start[start].append((end, fact.val))
    # Derive e.g. Q4 = FY - 9M, Q2 = H1 - Q1 from year-to-date figures sharing a start date.
    for periods in by_start.values():
        periods.sort()
        for idx, (end, val) in enumerate(periods):
            if end in quarters:
                continue
            for prev_end, prev_val in reversed(periods[:idx]):
                if _within((end - prev_end).days, _QUARTER_DAYS):
                    quarters[end] = val - prev_val
                    break
    return quarters


def _lookback(series: Mapping[date, float], end: date, bounds: tuple[int, int]) -> float | None:
    target = (bounds[0] + bounds[1]) / 2
    matches = [e for e in series if _within((end - e).days, bounds)]
    if not matches:
        return None
    return series[min(matches, key=lambda e: (abs((end - e).days - target), e))]


def _growth(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous <= 0:
        return None
    return round(current / previous - 1.0, 6)


def _margin(numerator: float | None, revenue: float | None) -> float | None:
    if numerator is None or revenue is None or revenue <= 0:
        return None
    return round(numerator / revenue, 6)


def _trend(change_pp: float | None) -> str | None:
    if change_pp is None:
        return None
    if change_pp > MARGIN_TREND_THRESHOLD_PP:
        return "expanding"
    if change_pp < -MARGIN_TREND_THRESHOLD_PP:
        return "contracting"
    return "stable"


def _net_debt(companyfacts: Mapping[str, Any], as_of: date | None) -> NetDebt | None:
    def instants(*tags: str) -> dict[date, _Fact]:
        return _instants(_collect(companyfacts, tags, "USD", as_of))

    cash = instants(*CASH_TAGS)
    if not cash:
        return None
    when = max(cash)

    def at(*tags: str) -> float | None:
        fact = instants(*tags).get(when)
        return fact.val if fact else None

    components: dict[str, float] = {}

    def take(tag: str) -> bool:
        value = at(tag)
        if value is not None:
            components[tag] = value
        return value is not None

    # Avoid double counting: DebtCurrent already contains current LTD and short-term
    # borrowings; LongTermDebt already contains the current portion.
    if take("LongTermDebtNoncurrent"):
        if not take("DebtCurrent"):
            take("LongTermDebtCurrent")
            if not take("ShortTermBorrowings"):
                take("CommercialPaper")
    elif take("LongTermDebt"):
        if not take("ShortTermBorrowings"):
            take("CommercialPaper")
    else:
        if not take("DebtCurrent"):
            take("LongTermDebtCurrent")
            if not take("ShortTermBorrowings"):
                take("CommercialPaper")
    investments = at(*SHORT_TERM_INVESTMENT_TAGS) or 0.0
    total_debt = sum(components.values())
    return NetDebt(
        as_of=when,
        cash=cash[when].val,
        short_term_investments=investments,
        total_debt=total_debt,
        net_debt=total_debt - cash[when].val - investments,
        debt_components=components,
    )


def build_snapshot(
    companyfacts: Mapping[str, Any], *, as_of: date | None = None, max_quarters: int = 8
) -> FinancialSnapshot:
    """Compute the snapshot using only facts filed on or before `as_of` (point in time)."""
    notes: list[str] = []

    def flow(tags: Sequence[str]) -> dict[date, float]:
        return quarterly_series(_collect(companyfacts, tags, "USD", as_of))

    revenue = flow(REVENUE_TAGS)
    cost = flow(COST_TAGS)
    gross = flow(GROSS_PROFIT_TAGS)
    opinc = flow(OPERATING_INCOME_TAGS)
    ocf = flow(OCF_TAGS)
    capex = flow(CAPEX_TAGS)

    gross_profit: dict[date, float] = {}
    for end, rev in revenue.items():
        if end in gross:
            gross_profit[end] = gross[end]
        elif end in cost:
            gross_profit[end] = rev - cost[end]
    fcf = {end: ocf[end] - capex.get(end, 0.0) for end in ocf}
    if ocf and not capex:
        notes.append("No capex tag found; free cash flow equals operating cash flow.")
    gm = {e: m for e in revenue if (m := _margin(gross_profit.get(e), revenue[e])) is not None}
    om = {e: m for e in revenue if (m := _margin(opinc.get(e), revenue[e])) is not None}

    ends = sorted(revenue)
    quarters = tuple(
        QuarterMetrics(
            period_end=e,
            revenue=revenue[e],
            revenue_yoy=_growth(revenue[e], _lookback(revenue, e, _YEAR_DAYS)),
            revenue_qoq=_growth(revenue[e], _lookback(revenue, e, _QUARTER_DAYS)),
            gross_profit=gross_profit.get(e),
            gross_margin=gm.get(e),
            operating_income=opinc.get(e),
            operating_margin=om.get(e),
            operating_cash_flow=ocf.get(e),
            capex=capex.get(e),
            free_cash_flow=fcf.get(e),
        )
        for e in ends[-max_quarters:]
    )
    latest = ends[-1] if ends else None
    if latest is None:
        notes.append("No quarterly us-gaap revenue facts found (foreign/IFRS filers are not covered).")

    def change_pp(series: Mapping[date, float]) -> float | None:
        if latest is None or latest not in series:
            return None
        prior = _lookback(series, latest, _YEAR_DAYS)
        return None if prior is None else round((series[latest] - prior) * 100.0, 4)

    # Trailing twelve months: the latest quarter plus the three before it, with no gaps.
    ttm_fcf: float | None = None
    ttm_revenue: float | None = None
    if latest is not None:
        chain = [latest]
        while len(chain) < 4:
            prev = [e for e in ends if _within((chain[-1] - e).days, _QUARTER_DAYS)]
            if not prev:
                break
            chain.append(max(prev))
        if len(chain) == 4 and all(e in fcf for e in chain):
            ttm_fcf = sum(fcf[e] for e in chain)
            ttm_revenue = sum(revenue[e] for e in chain)

    # Weighted-average share counts are not additive, so only like-for-like periods compare.
    shares: float | None = None
    basis: str | None = None
    dilution: float | None = None
    if latest is not None:
        share_table = _durations(_collect(companyfacts, DILUTED_SHARES_TAGS, "shares", as_of))
        for label, bounds in (("quarter", _QUARTER_DAYS), ("fiscal_year", _YEAR_DAYS)):
            series = {end: f.val for (start, end), f in share_table.items() if _within(_days(start, end), bounds)}
            if latest in series:
                shares, basis = series[latest], label
                dilution = _growth(shares, _lookback(series, latest, _YEAR_DAYS))
                break

    gm_change, om_change = change_pp(gm), change_pp(om)
    last = quarters[-1] if quarters else None
    return FinancialSnapshot(
        cik=int(companyfacts.get("cik", 0)),
        entity_name=str(companyfacts.get("entityName", "")),
        period_end=latest,
        quarters=quarters,
        revenue_yoy=last.revenue_yoy if last else None,
        revenue_qoq=last.revenue_qoq if last else None,
        gross_margin=last.gross_margin if last else None,
        gross_margin_change_yoy_pp=gm_change,
        gross_margin_trend=_trend(gm_change),
        operating_margin=last.operating_margin if last else None,
        operating_margin_change_yoy_pp=om_change,
        operating_margin_trend=_trend(om_change),
        free_cash_flow=last.free_cash_flow if last else None,
        free_cash_flow_ttm=ttm_fcf,
        fcf_margin_ttm=_margin(ttm_fcf, ttm_revenue),
        diluted_shares=shares,
        diluted_shares_basis=basis,
        share_dilution_yoy=dilution,
        net_debt=_net_debt(companyfacts, as_of),
        notes=tuple(notes),
    )
