"""Form 4 ownership XML: parse, classify each transaction, and find open-market buy clusters."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Iterable


class Form4Error(ValueError):
    pass


class TransactionKind(StrEnum):
    OPEN_MARKET_BUY = "open_market_buy"
    OPEN_MARKET_SALE = "open_market_sale"
    PLANNED_BUY_10B5_1 = "planned_buy_10b5_1"
    PLANNED_SALE_10B5_1 = "planned_sale_10b5_1"
    OPTION_EXERCISE = "option_exercise"
    TAX_WITHHOLDING = "tax_withholding"
    GRANT_AWARD = "grant_award"
    GIFT = "gift"
    OTHER = "other"


_PLAN_RE = re.compile(r"10b5-?1", re.I)
_PLAN_NEGATION_RE = re.compile(r"\bnot\b[^.;]{0,80}10b5-?1", re.I)
_EXERCISE_CODES = frozenset({"M", "X", "C", "O"})


@dataclass(frozen=True)
class InsiderTransaction:
    accession: str
    issuer_cik: int
    issuer_symbol: str
    owner_cik: int  # first reporting owner; joint filers count as one insider
    owner_name: str  # all reporting owners, joined
    is_director: bool
    is_officer: bool
    is_ten_percent_owner: bool
    officer_title: str
    security_title: str
    transaction_date: date
    code: str
    acquired_disposed: str  # "A" or "D"
    shares: float | None
    price: float | None
    value: float | None  # shares * price, non-derivative only
    shares_after: float | None
    ownership: str  # "D" direct, "I" indirect
    is_derivative: bool
    under_10b5_1: bool
    plan_evidence: str  # "checkbox", "footnote" or ""
    kind: TransactionKind
    footnotes: tuple[str, ...]


@dataclass(frozen=True)
class BuyCluster:
    issuer_cik: int
    issuer_symbol: str
    start: date
    end: date
    insiders: tuple[str, ...]
    insider_count: int
    officer_or_director_count: int
    transaction_count: int
    total_shares: float
    total_value: float


def classify(code: str, acquired_disposed: str, is_derivative: bool, under_plan: bool) -> TransactionKind:
    """Map a Form 4 transaction code to what it means economically.

    Only code P/S on common stock is a discretionary market trade; a 10b5-1 plan trade
    was scheduled in advance and carries far less signal.
    """
    if code == "P" and acquired_disposed == "A" and not is_derivative:
        return TransactionKind.PLANNED_BUY_10B5_1 if under_plan else TransactionKind.OPEN_MARKET_BUY
    if code == "S" and acquired_disposed == "D" and not is_derivative:
        return TransactionKind.PLANNED_SALE_10B5_1 if under_plan else TransactionKind.OPEN_MARKET_SALE
    if code in _EXERCISE_CODES:
        return TransactionKind.OPTION_EXERCISE
    if code == "F":
        return TransactionKind.TAX_WITHHOLDING
    if code == "A":
        return TransactionKind.GRANT_AWARD
    if code == "G":
        return TransactionKind.GIFT
    return TransactionKind.OTHER


def _text(node: ET.Element | None, path: str) -> str:
    if node is None:
        return ""
    found = node.find(path)
    if found is None:
        return ""
    value = found.find("value")
    return ((value.text if value is not None else found.text) or "").strip()


def _number(node: ET.Element, path: str) -> float | None:
    raw = _text(node, path)
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


def _flag(node: ET.Element | None, path: str) -> bool:
    return _text(node, path).lower() in {"1", "true"}


def _mentions_plan(text: str) -> bool:
    return bool(_PLAN_RE.search(text)) and not _PLAN_NEGATION_RE.search(text)


def parse_form4(xml: bytes | str, accession: str = "") -> list[InsiderTransaction]:
    """Parse one Form 4 / 4-A ownership document into its reported transactions."""
    raw = xml.encode() if isinstance(xml, str) else xml
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise Form4Error("DTD/entity declarations are not allowed in Form 4 XML")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise Form4Error(f"Malformed Form 4 XML: {exc}") from exc
    if root.tag != "ownershipDocument":
        raise Form4Error(f"Not an ownership document: <{root.tag}>")

    issuer = root.find("issuer")
    owners = root.findall("reportingOwner")
    if issuer is None or not owners:
        raise Form4Error("Form 4 is missing issuer or reporting owner")
    relationships = [o.find("reportingOwnerRelationship") for o in owners]
    footnotes = {
        f.get("id", ""): " ".join("".join(f.itertext()).split()) for f in root.findall("footnotes/footnote")
    }
    checkbox = _flag(root, "aff10b5One")

    out: list[InsiderTransaction] = []
    tables = (("nonDerivativeTable/nonDerivativeTransaction", False), ("derivativeTable/derivativeTransaction", True))
    for path, is_derivative in tables:
        for txn in root.findall(path):
            raw_date = _text(txn, "transactionDate")
            try:
                txn_date = date.fromisoformat(raw_date[:10])
            except ValueError as exc:
                raise Form4Error(f"Bad transaction date: {raw_date!r}") from exc
            code = _text(txn, "transactionCoding/transactionCode").upper()
            acquired = _text(txn, "transactionAmounts/transactionAcquiredDisposedCode").upper()
            shares = _number(txn, "transactionAmounts/transactionShares")
            price = _number(txn, "transactionAmounts/transactionPricePerShare")
            notes = tuple(
                footnotes[ref] for ref in dict.fromkeys(n.get("id", "") for n in txn.iter("footnoteId")) if ref in footnotes
            )
            evidence = "checkbox" if checkbox else "footnote" if any(_mentions_plan(n) for n in notes) else ""
            value = shares * price if shares is not None and price is not None and not is_derivative else None
            out.append(
                InsiderTransaction(
                    accession=accession,
                    issuer_cik=int(_text(issuer, "issuerCik") or 0),
                    issuer_symbol=_text(issuer, "issuerTradingSymbol").upper(),
                    owner_cik=int(_text(owners[0], "reportingOwnerId/rptOwnerCik") or 0),
                    owner_name="; ".join(_text(o, "reportingOwnerId/rptOwnerName") for o in owners),
                    is_director=any(_flag(r, "isDirector") for r in relationships),
                    is_officer=any(_flag(r, "isOfficer") for r in relationships),
                    is_ten_percent_owner=any(_flag(r, "isTenPercentOwner") for r in relationships),
                    officer_title=next((t for t in (_text(r, "officerTitle") for r in relationships) if t), ""),
                    security_title=_text(txn, "securityTitle"),
                    transaction_date=txn_date,
                    code=code,
                    acquired_disposed=acquired,
                    shares=shares,
                    price=price,
                    value=value,
                    shares_after=_number(txn, "postTransactionAmounts/sharesOwnedFollowingTransaction"),
                    ownership=_text(txn, "ownershipNature/directOrIndirectOwnership").upper(),
                    is_derivative=is_derivative,
                    under_10b5_1=bool(evidence),
                    plan_evidence=evidence,
                    kind=classify(code, acquired, is_derivative, bool(evidence)),
                    footnotes=notes,
                )
            )
    return out


def dedupe(transactions: Iterable[InsiderTransaction]) -> list[InsiderTransaction]:
    """Drop repeats of the same trade (e.g. a 4/A restating a Form 4); first one wins."""
    seen: set[tuple[object, ...]] = set()
    out: list[InsiderTransaction] = []
    for t in transactions:
        key = (t.issuer_cik, t.owner_cik, t.transaction_date, t.code, t.is_derivative, t.shares, t.price, t.ownership)
        if key not in seen:
            seen.add(key)
            out.append(t)
    return out


def detect_buy_clusters(
    transactions: Iterable[InsiderTransaction],
    *,
    window_days: int = 30,
    min_insiders: int = 2,
) -> list[BuyCluster]:
    """Find windows in which `min_insiders` or more distinct insiders bought on the open market.

    10b5-1 plan purchases, option exercises, grants and everything else are ignored.
    """
    if window_days < 1 or min_insiders < 2:
        raise ValueError("window_days must be >= 1 and min_insiders >= 2")
    by_issuer: dict[int, list[InsiderTransaction]] = defaultdict(list)
    for t in dedupe(transactions):
        if t.kind is TransactionKind.OPEN_MARKET_BUY:
            by_issuer[t.issuer_cik].append(t)

    clusters: list[BuyCluster] = []
    for issuer_cik in sorted(by_issuer):
        buys = sorted(by_issuer[issuer_cik], key=lambda t: (t.transaction_date, t.owner_cik, t.accession))
        i = 0
        while i < len(buys):
            limit = buys[i].transaction_date + timedelta(days=window_days - 1)
            j = i
            while j < len(buys) and buys[j].transaction_date <= limit:
                j += 1
            window = buys[i:j]
            names = {t.owner_cik: t.owner_name for t in window}
            if len(names) < min_insiders:
                i += 1
                continue
            insiders = {t.owner_cik for t in window if t.is_officer or t.is_director}
            clusters.append(
                BuyCluster(
                    issuer_cik=issuer_cik,
                    issuer_symbol=window[0].issuer_symbol,
                    start=window[0].transaction_date,
                    end=window[-1].transaction_date,
                    insiders=tuple(sorted(names.values())),
                    insider_count=len(names),
                    officer_or_director_count=len(insiders),
                    transaction_count=len(window),
                    total_shares=sum(t.shares or 0.0 for t in window),
                    total_value=sum(t.value or 0.0 for t in window),
                )
            )
            i = j
    return clusters


def summarize(transactions: Iterable[InsiderTransaction]) -> dict[str, dict[str, float]]:
    """Count, shares and dollar value per transaction kind (non-derivative rows only)."""
    out: dict[str, dict[str, float]] = {}
    for t in dedupe(transactions):
        if t.is_derivative:
            continue
        row = out.setdefault(t.kind.value, {"count": 0, "shares": 0.0, "value": 0.0})
        row["count"] += 1
        row["shares"] += t.shares or 0.0
        row["value"] += t.value or 0.0
    return dict(sorted(out.items()))
