"""Assemble the per-company research dossier from the four analysis modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Sequence

from . import form4, sections, textdiff
from .client import EdgarBlockedError, EdgarClient, EdgarError, EdgarHTTPError, FilingRef, parse_filing_index
from .financials import FinancialSnapshot, build_snapshot
from .util import to_jsonable

SCHEMA_VERSION = 2
DISCLAIMER = (
    "Research only. Deterministic extraction from public SEC EDGAR filings; "
    "no orders are placed and nothing here is investment advice."
)

EIGHT_K_ITEMS = {
    "1.01": "Entry into a material agreement",
    "1.02": "Termination of a material agreement",
    "1.03": "Bankruptcy or receivership",
    "1.05": "Material cybersecurity incident",
    "2.01": "Completion of acquisition or disposition",
    "2.02": "Results of operations (earnings)",
    "2.03": "New direct financial obligation",
    "2.04": "Triggering event accelerating an obligation",
    "2.05": "Exit or disposal costs (restructuring)",
    "2.06": "Material impairment",
    "3.01": "Delisting notice or listing-rule failure",
    "3.02": "Unregistered sale of equity",
    "3.03": "Material modification of holder rights",
    "4.01": "Change of auditor",
    "4.02": "Non-reliance on prior financial statements",
    "5.01": "Change in control",
    "5.02": "Director or officer departure/appointment",
    "5.03": "Charter or bylaw amendment",
    "5.07": "Shareholder vote results",
    "7.01": "Regulation FD disclosure",
    "8.01": "Other events",
    "9.01": "Financial statements and exhibits",
}

_SECTION_LABELS = {sections.RISK_FACTORS: "Risk Factors (Item 1A)", sections.MDNA: "MD&A"}


@dataclass(frozen=True)
class PipelineConfig:
    form4_lookback_days: int = 180
    max_form4_filings: int = 40
    cluster_window_days: int = 30
    cluster_min_insiders: int = 2
    max_8k: int = 10
    max_changes_per_kind: int = 10


@dataclass
class _Report:
    """What the reader must know about the data: gaps change how far to trust it, notes do not."""

    notes: list[str] = field(default_factory=list)
    gaps: list[dict[str, str]] = field(default_factory=list)

    def failed(self, text: str) -> None:
        """Data that exists but could not be read. Makes the run exit non-zero."""
        self.gaps.append({"severity": "failed", "text": text})

    def warn(self, text: str) -> None:
        """Data that was read but is missing, old or doubtful."""
        self.gaps.append({"severity": "warning", "text": text})


# Raised by documents that are valid JSON or XML but not shaped as SEC documents them.
_MALFORMED = (KeyError, TypeError, ValueError, IndexError, AttributeError)


def _filing_info(f: FilingRef) -> dict[str, Any]:
    return {
        "accession": f.accession,
        "form": f.form,
        "filing_date": f.filing_date.isoformat(),
        "report_date": f.report_date.isoformat() if f.report_date else None,
    }


def _filing_diff(
    client: EdgarClient, filings: Sequence[FilingRef], config: PipelineConfig, report: _Report
) -> dict[str, Any] | None:
    periodic = [f for f in filings if f.form in {"10-K", "10-Q"}]
    if not periodic:
        report.warn("No 10-K or 10-Q in the filing index as of this date.")
        return None
    current = periodic[0]
    previous = next((f for f in periodic[1:] if f.form == current.form), None)
    if previous is None:
        report.warn(f"No earlier {current.form} in the filing index to compare against.")
        return None
    new = sections.find_sections(sections.html_to_text(client.filing_text(current)), current.form)
    old = sections.find_sections(sections.html_to_text(client.filing_text(previous)), previous.form)
    diffs: list[dict[str, Any]] = []
    for name, label in _SECTION_LABELS.items():
        if name not in new or name not in old:
            missing = " and ".join(w for w, s in (("current", new), ("previous", old)) if name not in s)
            report.warn(f"{label} could not be found in the {missing} {current.form}, so it was not compared.")
            continue
        doubts = [f"in the current filing {d}" for d in new[name].doubts]
        doubts += [f"in the previous filing {d}" for d in old[name].doubts]
        sizes = sorted((len(new[name].text.split()), len(old[name].text.split())))
        if sizes[1] >= 1000 and sizes[0] < 0.5 * sizes[1]:
            doubts.append(f"its length differs sharply between filings ({sizes[0]:,} vs. {sizes[1]:,} words)")
        if doubts:
            report.warn(f"{label} may be extracted wrongly: {'; '.join(doubts)}.")
        diff = textdiff.diff_sections(name, old[name].text, new[name].text)
        row = to_jsonable(diff)
        row["label"] = label
        row["confidence"] = "low" if doubts else "high"
        for kind in ("added", "removed", "modified"):
            row[f"{kind}_count"] = len(row[kind])
            row[kind] = row[kind][: config.max_changes_per_kind]
        diffs.append(row)
    return {
        "form": current.form,
        "current": _filing_info(current),
        "previous": _filing_info(previous),
        "sections": diffs,
    }


def _insiders(
    client: EdgarClient, cik: int, filings: Sequence[FilingRef], as_of: date, config: PipelineConfig, report: _Report
) -> dict[str, Any]:
    cutoff = as_of - timedelta(days=config.form4_lookback_days)
    recent = [f for f in filings if f.form in {"4", "4/A"} and f.filing_date >= cutoff]
    if len(recent) > config.max_form4_filings:
        recent = recent[: config.max_form4_filings]
        report.notes.append(
            f"Form 4 list capped at the {config.max_form4_filings} most recent filings, "
            f"back to {recent[-1].filing_date}."
        )
    parsed: list[form4.Form4Filing] = []
    problems: list[str] = []
    for filing in recent:
        try:
            parsed.append(form4.parse_form4_filing(client.form4_xml(filing), filing.accession, filing.filing_date))
        except EdgarBlockedError as exc:
            problems.append(str(exc))
            break
        except (EdgarError, form4.Form4Error) as exc:
            problems.append(f"{filing.accession}: {exc}")
    failed = len(recent) - len(parsed)
    if failed:
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        report.failed(f"{failed} of {len(recent)} Form 4 filings could not be read. {problems[0]}{more}")

    # The index also lists Form 4s the company filed as an owner of someone else's stock.
    own = [f for f in parsed if f.issuer_cik == cik]
    elsewhere = sum(len(f.transactions) for f in parsed if f.issuer_cik != cik)
    if elsewhere:
        report.notes.append(f"{elsewhere} trade(s) by this company in other companies' stock are not counted.")
    transactions, combine_notes = form4.combine_filings(own)
    report.notes.extend(combine_notes)
    transactions.sort(key=lambda t: (t.transaction_date, t.accession), reverse=True)
    clusters = form4.detect_buy_clusters(
        transactions, window_days=config.cluster_window_days, min_insiders=config.cluster_min_insiders
    )
    return {
        "lookback_days": config.form4_lookback_days,
        "filings_parsed": len(own),
        "filings_failed": failed,
        "summary": form4.summarize(transactions),
        "buy_clusters": to_jsonable(clusters),
        "transactions": to_jsonable(transactions),
    }


def _pct(value: float) -> str:
    return f"{value * 100:+.1f}%"


def _signals(
    snapshot: FinancialSnapshot | None, diff: dict[str, Any] | None, insiders: dict[str, Any]
) -> list[dict[str, str]]:
    """Plain statements of what changed. Descriptive only; no ratings or recommendations."""
    out: list[dict[str, str]] = []
    for c in insiders["buy_clusters"]:
        out.append(
            {
                "category": "insider_buy_cluster",
                "text": f"{c['insider_count']} insiders bought ${c['total_value']:,.0f} of stock on the "
                f"open market between {c['start']} and {c['end']}.",
            }
        )
    sales = insiders["summary"].get(form4.TransactionKind.OPEN_MARKET_SALE.value)
    if sales:
        out.append(
            {
                "category": "insider_open_market_sales",
                "text": f"{sales['count']:.0f} discretionary open-market sale(s) totalling ${sales['value']:,.0f} "
                "(10b5-1 plan, sell-to-cover and private sales excluded).",
            }
        )
    for section in diff["sections"] if diff else []:
        if section["added_count"] or section["modified_count"] or section["removed_count"]:
            out.append(
                {
                    "category": f"{section['section']}_changes",
                    "text": f"{section['label']}: {section['added_count']} added, {section['modified_count']} reworded, "
                    f"{section['removed_count']} removed paragraph(s); novelty {section['novelty_score']:.2f}."
                    + (" Low-confidence extraction." if section["confidence"] == "low" else ""),
                }
            )
    if snapshot is not None and not snapshot.stale:  # an old quarter is not news
        quarter = f"year over year (quarter ended {snapshot.period_end})."
        if snapshot.revenue_yoy is not None:
            out.append({"category": "revenue_growth", "text": f"Revenue {_pct(snapshot.revenue_yoy)} {quarter}"})
        for label, change, trend in (
            ("Gross", snapshot.gross_margin_change_yoy_pp, snapshot.gross_margin_trend),
            ("Operating", snapshot.operating_margin_change_yoy_pp, snapshot.operating_margin_trend),
        ):
            if change is not None and trend != "stable":
                out.append(
                    {"category": "margin_trend", "text": f"{label} margin {trend} {change:+.1f} pp {quarter}"}
                )
        if snapshot.share_dilution_yoy is not None and abs(snapshot.share_dilution_yoy) >= 0.02:
            out.append(
                {
                    "category": "share_count",
                    "text": f"Diluted share count {_pct(snapshot.share_dilution_yoy)} {quarter}",
                }
            )
    return out


def build_company_dossier(
    client: EdgarClient, identifier: str, as_of: date, config: PipelineConfig | None = None
) -> dict[str, Any]:
    """Everything known about one company on or before `as_of`."""
    config = config or PipelineConfig()
    report = _Report()
    cik = client.resolve_cik(identifier)
    submissions = client.submissions(cik)
    index = parse_filing_index(cik, submissions)
    filings = [f for f in index if f.filing_date <= as_of]
    if index and not filings:
        report.warn(f"The filing index only goes back to {index[-1].filing_date}, so this date is not covered.")

    snapshot: FinancialSnapshot | None = None
    try:
        snapshot = build_snapshot(client.company_facts(cik), as_of=as_of)
        report.notes.extend(snapshot.notes)
    except EdgarError as exc:
        if isinstance(exc, EdgarHTTPError) and exc.status == 404:
            report.warn("SEC has no XBRL financial data for this company.")
        else:
            report.failed(f"Financial data could not be loaded: {exc}")
    except _MALFORMED as exc:
        report.failed(f"Financial data could not be read ({type(exc).__name__}: {exc}).")
    if snapshot is not None and snapshot.period_end is not None:
        covered = next((f.report_date for f in filings if f.form in {"10-K", "10-Q"} and f.report_date), None)
        if snapshot.stale:
            report.warn(f"Financial figures are old: the latest quarter with data ended {snapshot.period_end}.")
        elif covered and (covered - snapshot.period_end).days > 20:
            report.warn(
                f"Financial figures are for the quarter ended {snapshot.period_end}, but the latest filing "
                f"covers {covered}."
            )
    diff: dict[str, Any] | None = None
    try:
        diff = _filing_diff(client, filings, config, report)
    except EdgarError as exc:
        report.failed(f"Filing comparison could not be loaded: {exc}")
    insiders = _insiders(client, cik, filings, as_of, config, report)
    eight_ks = [
        {
            **_filing_info(f),
            "items": [{"code": code, "description": EIGHT_K_ITEMS.get(code, "Other")} for code in f.items],
        }
        for f in filings
        if f.form == "8-K"
    ][: config.max_8k]

    tickers = submissions.get("tickers") or []
    return {
        "cik": cik,
        "ticker": str(tickers[0]) if tickers else (identifier.upper() if not identifier.isdigit() else ""),
        "name": str(submissions.get("name", "")),
        "signals": _signals(snapshot, diff, insiders),
        "financials": to_jsonable(snapshot),
        "filing_diff": diff,
        "insiders": insiders,
        "recent_8k": eight_ks,
        "gaps": report.gaps,
        "notes": report.notes,
    }


def build_watchlist_dossier(
    client: EdgarClient, identifiers: Sequence[str], as_of: date, config: PipelineConfig | None = None
) -> dict[str, Any]:
    companies: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for identifier in identifiers:
        try:
            companies.append(build_company_dossier(client, identifier, as_of, config))
        except EdgarError as exc:
            errors.append({"identifier": identifier, "error": str(exc)})
        except _MALFORMED as exc:  # one odd document must not lose the rest of the watchlist
            errors.append({"identifier": identifier, "error": f"Unreadable SEC data ({type(exc).__name__}: {exc})"})
    failed = any(gap["severity"] == "failed" for c in companies for gap in c["gaps"])
    return {
        "schema_version": SCHEMA_VERSION,
        "as_of": as_of.isoformat(),
        "complete": not errors and not failed,
        "research_only": True,
        "disclaimer": DISCLAIMER,
        "companies": companies,
        "errors": errors,
    }
