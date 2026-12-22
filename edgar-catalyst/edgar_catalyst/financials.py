"""Financial quality snapshot from SEC XBRL `companyfacts` JSON.

All figures come straight from reported us-gaap facts. Quarters that a company never
reports on their own (Q4, and every cash-flow quarter, which is filed year-to-date) are
derived by subtracting consecutive year-to-date figures.

Companies recast old periods (spin-offs, discontinued operations, accounting changes), so two
figures are only subtracted, divided or compared when the filings they come from are on the same
reporting basis. When that cannot be shown to hold, the result is None plus a note, never a guess.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Iterable, Mapping, Sequence

BANK_REVENUE_TAG = "RevenuesNetOfInterestExpense"
REVENUE_TAGS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
    BANK_REVENUE_TAG,
)
COST_TAGS = ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")
GROSS_PROFIT_TAGS = ("GrossProfit",)
OPERATING_INCOME_TAGS = ("OperatingIncomeLoss",)
OCF_TAGS = (
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
)
CAPEX_TAGS = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")
DILUTED_SHARES_TAGS = (
    "WeightedAverageNumberOfDilutedSharesOutstanding",
    "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",  # common for loss-making companies
)
CASH_TAG = "CashAndCashEquivalentsAtCarryingValue"
RESTRICTED_CASH_TAG = "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
SHORT_TERM_INVESTMENT_TAGS = (
    "ShortTermInvestments",
    "MarketableSecuritiesCurrent",
    "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
)
# Long-term debt split over instrument-specific lines, used when no overall line is tagged.
LONG_TERM_DEBT_PARTS = (
    "ConvertibleLongTermNotesPayable",
    "ConvertibleDebtNoncurrent",
    "LongTermNotesPayable",
    "SeniorLongTermNotes",
    "SecuredLongTermDebt",
    "UnsecuredLongTermDebt",
    "LongTermLineOfCredit",
    "LongTermLoansPayable",
    "OtherLongTermDebtNoncurrent",
)
CURRENT_DEBT_PARTS = (
    "ConvertibleNotesPayableCurrent",
    "ConvertibleDebtCurrent",
    "NotesPayableCurrent",
    "LinesOfCreditCurrent",
    "LoansPayableCurrent",
)

# 12 to 17 weeks: some filers (Costco, Kroger, PepsiCo) have one 16- or 17-week quarter a year.
_QUARTER_DAYS = (80, 125)
_YEAR_DAYS = (350, 380)
_SAME_LENGTH_DAYS = 10  # a 13- and a 14-week quarter compare; a 12- and a 16-week quarter do not
_RECAST_TOLERANCE = 0.02  # a period refiled with a value this different was recast
STALE_AFTER_DAYS = 200  # longest normal wait: a Q3 10-Q until a late 10-K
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
class _Point:
    """One quarter's value and the filing date that fixes which reporting basis it is on."""

    start: date
    end: date
    val: float
    filed: date
    tag: str

    @property
    def days(self) -> int:
        return _days(self.start, self.end)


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
    total_debt: float | None  # None when no usable long-term debt figure is tagged
    net_debt: float | None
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
    stale: bool = False  # the newest quarter is too old to describe the company as of this date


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


def _differs(a: float, b: float, tolerance: float = _RECAST_TOLERANCE) -> bool:
    return abs(a - b) > tolerance * max(abs(a), abs(b))


class _History:
    """Every version of every period of one concept, to tell when a company recast its past."""

    def __init__(self, facts: Iterable[_Fact]) -> None:
        # (start, end, tag) -> filing date -> value
        self._versions: dict[tuple[date, date, str], dict[date, float]] = defaultdict(dict)
        for f in facts:
            if f.start is not None:
                self._versions[(f.start, f.end, f.tag)].setdefault(f.filed, f.val)
        self._memo: dict[tuple[date, date], bool | None] = {}

    def recast_between(self, a: date, b: date) -> bool | None:
        """Did the basis change between the filings made on `a` and `b`? None means no evidence."""
        first, second = min(a, b), max(a, b)
        if first == second:
            return False
        if (first, second) not in self._memo:
            self._memo[(first, second)] = self._compare(first, second)
        return self._memo[(first, second)]

    def _compare(self, first: date, second: date) -> bool | None:
        seen = False
        for (start, end, tag), versions in self._versions.items():
            window = sorted(d for d in versions if first <= d <= second)
            if any(_differs(versions[a], versions[b]) for a, b in zip(window, window[1:])):
                return True  # recast at some point between the two filings
            if first in versions and second in versions:
                seen = True  # the same period, unchanged, in both filings
            if second not in versions:
                continue
            # Year-to-date less the latest quarter, both from the later filing, gives the earlier
            # year-to-date figure on the later basis. Compare it with what was filed at the time.
            for (q_start, q_end, q_tag), q_versions in self._versions.items():
                if q_end != end or q_tag != tag or q_start <= start or second not in q_versions:
                    continue
                before = self._versions.get((start, q_start - timedelta(days=1), tag), {})
                if first in before:
                    seen = True
                    if _differs(before[first], versions[second] - q_versions[second]):
                        return True
        if seen:
            return False
        # No shared period: see whether the later filing changed its prior-year comparatives
        # while the earlier filing had left its own alone.
        later_changed = self._changed_comparatives(second, before=first)
        if later_changed and self._changed_comparatives(first, before=first) is False:
            return True
        return False if later_changed is False else None

    def _changed_comparatives(self, filed: date, *, before: date) -> bool | None:
        result: bool | None = None
        for versions in self._versions.values():
            earlier = [d for d in versions if d < before]
            if filed in versions and earlier:
                if _differs(versions[filed], versions[max(earlier)]):
                    return True
                result = False
        return result


class _Concept:
    """Quarterly values of one flow concept, derived only within a single reporting basis."""

    def __init__(self, facts: Sequence[_Fact], revenue: _History | None = None) -> None:
        self.history = _History(facts)
        self._revenue = revenue if revenue is not None else self.history
        self.unresolved: dict[date, str] = {}  # quarter end -> why it could not be derived
        self.points: dict[date, _Point] = self._build([f for f in facts if f.start is not None])

    def comparable(self, a: date, b: date) -> bool:
        """The concept's own evidence decides; without any, whether revenue was recast."""
        recast = self.history.recast_between(a, b)
        if recast is None:
            recast = self._revenue.recast_between(a, b)
        return not recast

    def _build(self, facts: list[_Fact]) -> dict[date, _Point]:
        chosen: dict[date, _Fact] = {}
        for f in facts:
            if f.start is not None and _within(_days(f.start, f.end), _QUARTER_DAYS):
                chosen[f.end] = _latest(chosen.get(f.end), f)
        points = {
            end: _Point(f.start, end, f.val, f.filed, f.tag) for end, f in chosen.items() if f.start is not None
        }
        by_start: dict[date, dict[date, list[_Fact]]] = defaultdict(lambda: defaultdict(list))
        for f in facts:
            if f.start is not None:
                by_start[f.start][f.end].append(f)
        # Derive e.g. Q4 = FY - 9M, Q2 = H1 - Q1 from year-to-date figures sharing a start date.
        for periods in by_start.values():
            for end, versions in periods.items():
                earlier = [e for e in periods if _within((end - e).days, _QUARTER_DAYS)]
                if end in points or not earlier:
                    continue
                derived = self._derive(versions, periods[max(earlier)])
                if isinstance(derived, _Point):
                    points[end] = derived
                    self.unresolved.pop(end, None)
                else:
                    self.unresolved[end] = derived
        return points

    def _derive(self, totals: list[_Fact], priors: list[_Fact]) -> _Point | str:
        """Newest total whose earlier year-to-date figure is on the same basis; else the reason."""
        reason = "it was reported under different tags that do not match"
        for total in sorted(totals, key=lambda f: (f.filed, -f.priority), reverse=True):
            usable = [p for p in priors if p.tag == total.tag or self._tags_agree(p.tag, total.tag)]
            # Prefer what was on file when the total was published, then later refilings.
            usable.sort(key=lambda p: (p.tag != total.tag, p.filed > total.filed, abs((total.filed - p.filed).days)))
            for prior in usable:
                if self.comparable(prior.filed, total.filed):
                    start = prior.end + timedelta(days=1)
                    return _Point(start, total.end, total.val - prior.val, total.filed, total.tag)
                reason = "the company recast its figures between filings"
        return reason

    def _tags_agree(self, a: str, b: str) -> bool:
        """Two tags are interchangeable if every period reported under both has the same value."""
        values: dict[str, dict[tuple[date, date], float]] = {a: {}, b: {}}
        for (start, end, tag), versions in self.history._versions.items():
            if tag in values:
                values[tag][(start, end)] = versions[max(versions)]
        shared = values[a].keys() & values[b].keys()
        return bool(shared) and not any(_differs(values[a][k], values[b][k], 0.005) for k in shared)


def _lookback(series: Mapping[date, float], end: date, bounds: tuple[int, int]) -> float | None:
    found = _nearest(series, end, bounds)
    return None if found is None else series[found]


def _nearest(ends: Iterable[date], end: date, bounds: tuple[int, int]) -> date | None:
    target = (bounds[0] + bounds[1]) / 2
    matches = [e for e in ends if _within((end - e).days, bounds)]
    return min(matches, key=lambda e: (abs((end - e).days - target), e)) if matches else None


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


def _net_debt(
    companyfacts: Mapping[str, Any], as_of: date | None, period_end: date | None, notes: list[str]
) -> NetDebt | None:
    def instants(*tags: str) -> dict[date, _Fact]:
        return _instants(_collect(companyfacts, tags, "USD", as_of))

    # A tag the company stopped using years ago must not supply today's balance.
    oldest = period_end - timedelta(days=45) if period_end else None
    when: date | None = None
    cash = 0.0
    for tag in (CASH_TAG, RESTRICTED_CASH_TAG):
        balances = instants(tag)
        if balances and (oldest is None or max(balances) >= oldest):
            when = max(balances)
            cash = balances[when].val
            if tag == RESTRICTED_CASH_TAG:
                notes.append("Cash includes restricted cash; the company does not tag cash on its own.")
            break
    if when is None:
        notes.append("No current cash balance is tagged; net debt not computed.")
        return None

    def at(*tags: str) -> float | None:
        fact = instants(*tags).get(when)
        return fact.val if fact else None

    components: dict[str, float] = {}

    def take(tag: str) -> bool:
        value = at(tag)
        if value is not None:
            components[tag] = value
        return value is not None

    def take_parts(tags: Sequence[str]) -> bool:
        return any([take(tag) for tag in tags])

    # Avoid double counting: DebtCurrent already contains current LTD and short-term borrowings;
    # LongTermDebt and the "IncludingCurrentMaturities" tag already contain the current portion.
    includes_current = False
    long_term = take("LongTermDebtNoncurrent")
    if not long_term:
        includes_current = take("LongTermDebt") or (
            at("LongTermDebtAndCapitalLeaseObligations") is None
            and take("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities")
        )
        long_term = includes_current or take("LongTermDebtAndCapitalLeaseObligations")
    if not long_term:
        long_term = take_parts(LONG_TERM_DEBT_PARTS)
    combined = None if long_term else at("DebtLongtermAndShorttermCombinedAmount")
    if combined is not None:
        components["DebtLongtermAndShorttermCombinedAmount"] = combined
        long_term = True
    else:
        if includes_current or not take("DebtCurrent"):
            if not includes_current and not take("LongTermDebtCurrent"):
                if not take("LongTermDebtAndCapitalLeaseObligationsCurrent"):
                    take_parts(CURRENT_DEBT_PARTS)
            if not take("ShortTermBorrowings"):
                take("CommercialPaper")
    total_debt: float | None = sum(components.values())
    if not long_term:
        # Short-term debt alone is only the whole story if the debt footnote total agrees.
        carrying = at("DebtInstrumentCarryingAmount")
        if not components or carrying is None or _differs(carrying, sum(components.values()), 0.05):
            total_debt = None
            notes.append(
                "No long-term debt figure is tagged at this date; net debt not computed "
                "(the company may be debt-free or may use its own tags)."
            )
    investments = at(*SHORT_TERM_INVESTMENT_TAGS) or 0.0
    return NetDebt(
        as_of=when,
        cash=cash,
        short_term_investments=investments,
        total_debt=total_debt,
        net_debt=None if total_debt is None else total_debt - cash - investments,
        debt_components=components,
    )


def build_snapshot(
    companyfacts: Mapping[str, Any], *, as_of: date | None = None, max_quarters: int = 8
) -> FinancialSnapshot:
    """Compute the snapshot using only facts filed on or before `as_of` (point in time)."""
    notes: list[str] = []

    revenue_concept = _Concept(_collect(companyfacts, REVENUE_TAGS, "USD", as_of))

    def flow(tags: Sequence[str]) -> _Concept:
        return _Concept(_collect(companyfacts, tags, "USD", as_of), revenue_concept.history)

    cost, gross, opinc = flow(COST_TAGS), flow(GROSS_PROFIT_TAGS), flow(OPERATING_INCOME_TAGS)
    ocf, capex = flow(OCF_TAGS), flow(CAPEX_TAGS)
    revenue = revenue_concept.points
    same_basis = revenue_concept.comparable

    gross_profit: dict[date, float] = {}
    operating_income: dict[date, float] = {}
    for end, rev in revenue.items():
        options: list[tuple[date, float]] = []
        if end in gross.points:
            options.append((gross.points[end].filed, gross.points[end].val))
        if end in cost.points:
            options.append((cost.points[end].filed, rev.val - cost.points[end].val))
        # Same filing as revenue first, then any filing on the same basis.
        options.sort(key=lambda o: o[0] != rev.filed)
        for filed, value in options:
            if same_basis(filed, rev.filed):
                gross_profit[end] = value
                break
        if end in opinc.points and same_basis(opinc.points[end].filed, rev.filed):
            operating_income[end] = opinc.points[end].val
    fcf = {
        end: point.val - capex.points[end].val
        for end, point in ocf.points.items()
        if end in capex.points and ocf.comparable(point.filed, capex.points[end].filed)
    }
    gm = {e: m for e in revenue if (m := _margin(gross_profit.get(e), revenue[e].val)) is not None}
    om = {e: m for e in revenue if (m := _margin(operating_income.get(e), revenue[e].val)) is not None}

    def year_ago(end: date) -> date | None:
        """The same quarter a year earlier, if it is as long and on the same basis."""
        prior = _nearest(revenue, end, _YEAR_DAYS)
        if prior is None or abs(revenue[prior].days - revenue[end].days) > _SAME_LENGTH_DAYS:
            return None
        return prior if same_basis(revenue[prior].filed, revenue[end].filed) else None

    def quarter_before(end: date) -> date | None:
        expected = revenue[end].start - timedelta(days=1)
        near = [e for e in revenue if abs((e - expected).days) <= 6]
        return min(near, key=lambda e: abs((e - expected).days)) if near else None

    def revenue_growth(end: date, prior: date | None) -> float | None:
        if prior is None or abs(revenue[prior].days - revenue[end].days) > _SAME_LENGTH_DAYS:
            return None
        if not same_basis(revenue[prior].filed, revenue[end].filed):
            return None
        return _growth(revenue[end].val, revenue[prior].val)

    ends = sorted(revenue)
    quarters = tuple(
        QuarterMetrics(
            period_end=e,
            revenue=revenue[e].val,
            revenue_yoy=revenue_growth(e, year_ago(e)),
            revenue_qoq=revenue_growth(e, quarter_before(e)),
            gross_profit=gross_profit.get(e),
            gross_margin=gm.get(e),
            operating_income=operating_income.get(e),
            operating_margin=om.get(e),
            operating_cash_flow=ocf.points[e].val if e in ocf.points else None,
            capex=capex.points[e].val if e in capex.points else None,
            free_cash_flow=fcf.get(e),
        )
        for e in ends[-max_quarters:]
    )
    latest = ends[-1] if ends else None
    stale = False
    if latest is None:
        notes.append("No quarterly us-gaap revenue facts found (foreign/IFRS filers are not covered).")
    else:
        stale = as_of is not None and (as_of - latest).days > STALE_AFTER_DAYS
        recent = latest - timedelta(days=400)
        for label, concept in (
            ("revenue", revenue_concept),
            ("operating income", opinc),
            ("operating cash flow", ocf),
            ("capital spending", capex),
        ):
            for end, reason in sorted(concept.unresolved.items()):
                if recent <= end and end not in concept.points:
                    notes.append(f"Quarter ended {end}: {label} not derived because {reason}.")
        if ocf.points and not capex.points and not capex.unresolved:
            notes.append("No capital spending figure is tagged; free cash flow not computed.")

    def change_pp(series: Mapping[date, float]) -> float | None:
        if latest is None or latest not in series:
            return None
        prior = year_ago(latest)
        if prior is None or prior not in series:
            return None
        return round((series[latest] - series[prior]) * 100.0, 4)

    # Trailing twelve months: the latest quarter plus the three before it, with no gaps.
    ttm_fcf: float | None = None
    ttm_revenue: float | None = None
    if latest is not None:
        chain = [latest]
        while len(chain) < 4 and (previous := quarter_before(chain[-1])) is not None:
            chain.append(previous)
        if len(chain) == 4 and all(e in fcf for e in chain):
            sources = sorted({revenue[e].filed for e in chain} | {ocf.points[e].filed for e in chain})
            if all(same_basis(a, b) for a, b in zip(sources, sources[1:])):
                ttm_fcf = sum(fcf[e] for e in chain)
                ttm_revenue = sum(revenue[e].val for e in chain)
            else:
                notes.append(
                    "Trailing twelve-month cash flow not computed because the company recast its "
                    "figures during the year."
                )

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

    net_debt: NetDebt | None = None
    if latest is not None and revenue[latest].tag == BANK_REVENUE_TAG:
        notes.append("Net debt is not computed for banks, whose debt funds lending.")
    else:
        net_debt = _net_debt(companyfacts, as_of, latest, notes)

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
        net_debt=net_debt,
        notes=tuple(notes),
        stale=stale,
    )
