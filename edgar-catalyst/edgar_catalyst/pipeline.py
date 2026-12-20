"""Assemble the per-company research dossier from the four analysis modules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Sequence

from . import form4, sections, textdiff
from .client import EdgarClient, EdgarError, FilingRef, parse_filing_index
from .financials import FinancialSnapshot, build_snapshot
from .util import to_jsonable

SCHEMA_VERSION = 1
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


def _filing_info(f: FilingRef) -> dict[str, Any]:
    return {
        "accession": f.accession,
        "form": f.form,
        "filing_date": f.filing_date.isoformat(),
        "report_date": f.report_date.isoformat() if f.report_date else None,
    }


def _filing_diff(
    client: EdgarClient, filings: Sequence[FilingRef], config: PipelineConfig, notes: list[str]
) -> dict[str, Any] | None:
    periodic = [f for f in filings if f.form in {"10-K", "10-Q"}]
    if not periodic:
        notes.append("No 10-K or 10-Q on file as of this date.")
        return None
    current = periodic[0]
    previous = next((f for f in periodic[1:] if f.form == current.form), None)
    if previous is None:
        notes.append(f"No earlier {current.form} to compare against.")
        return None
    new = sections.extract_sections(sections.html_to_text(client.filing_text(current)), current.form)
    old = sections.extract_sections(sections.html_to_text(client.filing_text(previous)), previous.form)
    diffs: list[dict[str, Any]] = []
    for name, label in _SECTION_LABELS.items():
        if name not in new or name not in old:
            notes.append(f"{label} not found in {'current' if name not in new else 'previous'} {current.form}.")
            continue
        diff = textdiff.diff_sections(name, old[name], new[name])
        row = to_jsonable(diff)
        row["label"] = label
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
    client: EdgarClient, filings: Sequence[FilingRef], as_of: date, config: PipelineConfig, notes: list[str]
) -> dict[str, Any]:
    cutoff = as_of - timedelta(days=config.form4_lookback_days)
    recent = [f for f in filings if f.form in {"4", "4/A"} and f.filing_date >= cutoff]
    if len(recent) > config.max_form4_filings:
        notes.append(f"Form 4 list capped at the {config.max_form4_filings} most recent filings.")
        recent = recent[: config.max_form4_filings]
    transactions: list[form4.InsiderTransaction] = []
    # Oldest first so an original Form 4 takes precedence over a later 4/A restating it.
    for filing in reversed(recent):
        try:
            transactions.extend(form4.parse_form4(client.form4_xml(filing), filing.accession))
        except (EdgarError, form4.Form4Error) as exc:
            notes.append(f"Skipped Form 4 {filing.accession}: {exc}")
    transactions = form4.dedupe(transactions)
    transactions.sort(key=lambda t: (t.transaction_date, t.accession), reverse=True)
    clusters = form4.detect_buy_clusters(
        transactions, window_days=config.cluster_window_days, min_insiders=config.cluster_min_insiders
    )
    return {
        "lookback_days": config.form4_lookback_days,
        "filings_parsed": len(recent),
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
                "(10b5-1 plan sales excluded).",
            }
        )
    for section in diff["sections"] if diff else []:
        if section["added_count"] or section["modified_count"] or section["removed_count"]:
            out.append(
                {
                    "category": f"{section['section']}_changes",
                    "text": f"{section['label']}: {section['added_count']} added, {section['modified_count']} reworded, "
                    f"{section['removed_count']} removed paragraph(s); novelty {section['novelty_score']:.2f}.",
                }
            )
    if snapshot is not None:
        if snapshot.revenue_yoy is not None:
            out.append({"category": "revenue_growth", "text": f"Revenue {_pct(snapshot.revenue_yoy)} year over year."})
        for label, change, trend in (
            ("Gross", snapshot.gross_margin_change_yoy_pp, snapshot.gross_margin_trend),
            ("Operating", snapshot.operating_margin_change_yoy_pp, snapshot.operating_margin_trend),
        ):
            if change is not None and trend != "stable":
                out.append(
                    {"category": "margin_trend", "text": f"{label} margin {trend} {change:+.1f} pp year over year."}
                )
        if snapshot.share_dilution_yoy is not None and abs(snapshot.share_dilution_yoy) >= 0.02:
            out.append(
                {
                    "category": "share_count",
                    "text": f"Diluted share count {_pct(snapshot.share_dilution_yoy)} year over year.",
                }
            )
    return out


def build_company_dossier(
    client: EdgarClient, identifier: str, as_of: date, config: PipelineConfig | None = None
) -> dict[str, Any]:
    """Everything known about one company on or before `as_of`."""
    config = config or PipelineConfig()
    notes: list[str] = []
    cik = client.resolve_cik(identifier)
    submissions = client.submissions(cik)
    filings = [f for f in parse_filing_index(cik, submissions) if f.filing_date <= as_of]

    snapshot: FinancialSnapshot | None = None
    try:
        snapshot = build_snapshot(client.company_facts(cik), as_of=as_of)
        notes.extend(snapshot.notes)
    except EdgarError as exc:
        notes.append(f"Financial snapshot unavailable: {exc}")
    diff: dict[str, Any] | None = None
    try:
        diff = _filing_diff(client, filings, config, notes)
    except EdgarError as exc:
        notes.append(f"Filing diff unavailable: {exc}")
    insiders = _insiders(client, filings, as_of, config, notes)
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
        "notes": notes,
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
    return {
        "schema_version": SCHEMA_VERSION,
        "as_of": as_of.isoformat(),
        "research_only": True,
        "disclaimer": DISCLAIMER,
        "companies": companies,
        "errors": errors,
    }
