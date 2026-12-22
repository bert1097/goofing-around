"""Form 4 ownership XML: parse, classify each transaction, and find open-market buy clusters."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import StrEnum
from typing import Iterable, Sequence


class Form4Error(ValueError):
    pass


class TransactionKind(StrEnum):
    OPEN_MARKET_BUY = "open_market_buy"
    OPEN_MARKET_SALE = "open_market_sale"
    PLANNED_BUY_10B5_1 = "planned_buy_10b5_1"
    PLANNED_SALE_10B5_1 = "planned_sale_10b5_1"
    PRIVATE_OR_OFFERING_BUY = "private_or_offering_buy"
    PRIVATE_OR_OFFERING_SALE = "private_or_offering_sale"
    SELL_TO_COVER = "sell_to_cover"
    OPTION_EXERCISE = "option_exercise"
    TAX_WITHHOLDING = "tax_withholding"
    GRANT_AWARD = "grant_award"
    GIFT = "gift"
    OTHER = "other"


# "10b5-1", "10b-5-1", "10b5 1", and the common slip "10b-5 plan" (Rule 10b-5 has no plans).
_PLAN = (
    r"(?:10b\s?-?\s?5\s?-?\s?1\b(?:\(c\)(?:\(1\))?)?"
    r"|10b-?5\s+(?:(?:trading|sales?|selling|purchase|stock)\s+){0,2}(?:plan|arrangement)\b)"
)
_PLAN_RE = re.compile(_PLAN, re.I)
_FILLER = (
    r"(?:(?:been|being|made|effected|executed|entered|sold|purchased|acquired|conducted|completed|"
    r"carried|out|done|a|an|any|the|transactions?|trades?|sales?|purchases?)\s+){0,5}"
)
_PLAN_NEGATIONS = tuple(
    re.compile(pattern + _PLAN, re.I)
    for pattern in (
        # "not made pursuant to a Rule 10b5-1 plan", but not "did not have discretion over these
        # sales, which were made under a Rule 10b5-1 plan".
        rf"\bnot\s+{_FILLER}(?:pursuant\s+to|under|part\s+of|in\s+accordance\s+with|in\s+connection\s+with|"
        r"subject\s+to|by|covered\s+by|governed\s+by|through|within)\s[^.;]{0,80}?",
        r"\b(?:no|not\s+an?|without(?:\s+an?|\s+any)?)\s+(?:(?:such|existing|active|sec|rule|written)\s+){0,3}",
        r"\b(?:outside(?:\s+of)?|other\s+than|separate\s+from|independent(?:ly)?\s+of|unrelated\s+to|"
        r"not\s+related\s+to|apart\s+from)\s+(?:[\w'\u2019]+\s+){0,8}",
    )
)
# Shares sold because tax fell due on an award: not a decision to sell.
_SELL_TO_COVER_RE = re.compile(
    r"\bsell[- ]to[- ]cover\b"
    r"|\b(?:cover|satisfy|satisfaction|pay|payment|fund|meet)\b[^.;]{0,80}\btax[^.;]{0,120}"
    r"\b(?:withh\w+|vest\w*|settle\w*|restricted|rsus?|psus?|awards?)\b"
    r"|\b(?:withh\w+|vest\w*|settle\w*|restricted|rsus?|psus?)\b[^.;]{0,120}"
    r"\b(?:cover|satisfy|satisfaction|pay|payment|fund|meet)\b[^.;]{0,80}\btax",
    re.I,
)
# Code P and S cover private deals too; the form only says so in a footnote.
_NOT_OPEN_MARKET_RE = re.compile(
    r"\bprivate(?:ly)?[- ](?:placement|negotiated|sale|purchase|transaction)"
    r"|\b(?:securities|stock|share|unit)\s+purchase\s+agreement\b|\bsubscription\s+agreement\b"
    r"|\b(?:underwritten|public|registered\s+direct|rights|secondary|follow-on)\s+offering\b"
    r"|\bunderwrit(?:ers?|ing\s+agreement)\b|\bdirected\s+share\b|\bdividend\s+reinvestment\b"
    r"|\bemployee\s+stock\s+purchase\b|\btender\s+offer\b"
    r"|\bdirectly\s+(?:from|to)\s+the\s+(?:issuer|company)\b",
    re.I,
)
_HOLDING_NOTE_RE = re.compile(r"\b(?:includ(?:es|ing)|consists?\s+of|previously\s+acquired)\b", re.I)
_OPEN_MARKET_RE = re.compile(r"\bopen[- ]market\b", re.I)
_NOT_OPEN_MARKET_NEGATION_RE = re.compile(r"\bnot\s+(?:\w+\s+){0,4}open[- ]market\b", re.I)
_EXERCISE_CODES = frozenset({"M", "X", "C", "O"})


@dataclass(frozen=True)
class InsiderTransaction:
    accession: str
    issuer_cik: int
    issuer_symbol: str
    owner_cik: int  # first reporting owner
    owner_ciks: tuple[int, ...]  # every owner reporting this trade; together they are one insider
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
    plan_evidence: str  # "checkbox", "footnote", "remarks" or ""
    kind: TransactionKind
    footnotes: tuple[str, ...]


@dataclass(frozen=True)
class Form4Filing:
    accession: str
    issuer_cik: int
    owner_ciks: tuple[int, ...]
    is_amendment: bool
    period: date | None  # periodOfReport: the earliest transaction date
    original_filed: date | None  # on a 4/A: when the form it amends was filed
    filed: date | None
    transactions: tuple[InsiderTransaction, ...]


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


def classify(
    code: str, acquired_disposed: str, is_derivative: bool, under_plan: bool, notes: Sequence[str] = ()
) -> TransactionKind:
    """Map a Form 4 transaction code to what it means economically.

    Only code P/S on common stock can be a discretionary market trade. A 10b5-1 plan trade was
    scheduled in advance, a sell-to-cover was forced by tax, and a private or offering trade was
    not made on the market; `notes` are the footnotes attached to the trade itself.
    """
    if code == "P" and acquired_disposed == "A" and not is_derivative:
        if under_plan:
            return TransactionKind.PLANNED_BUY_10B5_1
        return TransactionKind.PRIVATE_OR_OFFERING_BUY if _off_market(notes) else TransactionKind.OPEN_MARKET_BUY
    if code == "S" and acquired_disposed == "D" and not is_derivative:
        if any(_SELL_TO_COVER_RE.search(n) for n in notes):
            return TransactionKind.SELL_TO_COVER
        if under_plan:
            return TransactionKind.PLANNED_SALE_10B5_1
        return TransactionKind.PRIVATE_OR_OFFERING_SALE if _off_market(notes) else TransactionKind.OPEN_MARKET_SALE
    if code in _EXERCISE_CODES:
        return TransactionKind.OPTION_EXERCISE
    if code == "F":
        return TransactionKind.TAX_WITHHOLDING
    if code == "A":
        return TransactionKind.GRANT_AWARD
    if code == "G":
        return TransactionKind.GIFT
    return TransactionKind.OTHER


def _off_market(notes: Sequence[str]) -> bool:
    # "Includes 500 shares acquired under the Employee Stock Purchase Plan" is about the holding.
    sentences = [s for n in notes for s in re.split(r"(?<=[.;])\s+", n) if not _HOLDING_NOTE_RE.search(s)]
    text = " ".join(sentences)
    if _NOT_OPEN_MARKET_NEGATION_RE.search(text):
        return True
    return bool(_NOT_OPEN_MARKET_RE.search(text)) and not _OPEN_MARKET_RE.search(text)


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


def _clean(text: str) -> str:
    """Plain hyphens and spaces, so typographic variants of "10b5-1" all match."""
    text = re.sub("[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]", "-", text.replace("\u00ad", ""))
    return " ".join(text.split())


def plan_statement(text: str) -> bool | None:
    """True if the text says a trade was under a 10b5-1 plan, False if it says it was not."""
    found: bool | None = None
    for sentence in re.split(r"(?<=[.;])\s+", _clean(text)):
        if not _PLAN_RE.search(sentence):
            continue
        if any(p.search(sentence) for p in _PLAN_NEGATIONS):
            found = False if found is None else found
        else:
            found = True
    return found


def _date(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _cik(node: ET.Element, path: str) -> int:
    raw = _text(node, path)
    if not raw.isdigit():
        raise Form4Error(f"Bad CIK: {raw!r}")
    return int(raw)


def parse_form4(xml: bytes | str, accession: str = "") -> list[InsiderTransaction]:
    """The transactions reported in one Form 4 / 4-A ownership document."""
    return list(parse_form4_filing(xml, accession).transactions)


def parse_form4_filing(xml: bytes | str, accession: str = "", filed: date | None = None) -> Form4Filing:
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
    issuer_cik = _cik(issuer, "issuerCik")
    owner_ciks = tuple(dict.fromkeys(_cik(o, "reportingOwnerId/rptOwnerCik") for o in owners))
    relationships = [o.find("reportingOwnerRelationship") for o in owners]
    footnotes = {f.get("id", ""): _clean("".join(f.itertext())) for f in root.findall("footnotes/footnote")}

    rows: list[tuple[ET.Element, bool, str, tuple[str, ...], tuple[str, ...], bool | None]] = []
    for path, is_derivative in (
        ("nonDerivativeTable/nonDerivativeTransaction", False),
        ("derivativeTable/derivativeTransaction", True),
    ):
        for txn in root.findall(path):
            notes = _footnotes(txn, footnotes)
            # Notes on the holding ("held by a trust that...") say nothing about how it traded.
            about_holding = {
                id(n) for part in ("ownershipNature", "postTransactionAmounts") for n in txn.findall(f"{part}//footnoteId")
            }
            trade_notes = _footnotes(txn, footnotes, skip=about_holding)
            statements = [plan_statement(n) for n in notes]
            stated = True if True in statements else False if False in statements else None
            code = _text(txn, "transactionCoding/transactionCode").upper()
            rows.append((txn, is_derivative, code, notes, trade_notes, stated))

    # The 10b5-1 box covers the whole form. If footnotes already tie the plan to trades of another
    # kind (say the sales), the box is explained and does not carry over to, say, a purchase.
    checkbox = _flag(root, "aff10b5One")
    remarks = plan_statement(_text(root, "remarks")) is True
    explained = {code for _, _, code, _, _, stated in rows if stated}

    out: list[InsiderTransaction] = []
    for txn, is_derivative, code, notes, trade_notes, stated in rows:
        raw_date = _text(txn, "transactionDate")
        txn_date = _date(raw_date)
        if txn_date is None:
            raise Form4Error(f"Bad transaction date: {raw_date!r}")
        evidence = ""
        if stated:
            evidence = "footnote"
        elif stated is None and (not explained or code in explained):
            evidence = "checkbox" if checkbox else "remarks" if remarks else ""
        acquired = _text(txn, "transactionAmounts/transactionAcquiredDisposedCode").upper()
        shares = _number(txn, "transactionAmounts/transactionShares")
        price = _number(txn, "transactionAmounts/transactionPricePerShare")
        value = shares * price if shares is not None and price is not None and not is_derivative else None
        out.append(
            InsiderTransaction(
                accession=accession,
                issuer_cik=issuer_cik,
                issuer_symbol=_text(issuer, "issuerTradingSymbol").upper(),
                owner_cik=owner_ciks[0],
                owner_ciks=owner_ciks,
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
                kind=classify(code, acquired, is_derivative, bool(evidence), trade_notes),
                footnotes=notes,
            )
        )
    return Form4Filing(
        accession=accession,
        issuer_cik=issuer_cik,
        owner_ciks=owner_ciks,
        is_amendment=_text(root, "documentType").upper().endswith("/A"),
        period=_date(_text(root, "periodOfReport")),
        original_filed=_date(_text(root, "dateOfOriginalSubmission")),
        filed=filed,
        transactions=tuple(out),
    )


def _footnotes(txn: ET.Element, footnotes: dict[str, str], skip: set[int] | None = None) -> tuple[str, ...]:
    ids = dict.fromkeys(n.get("id", "") for n in txn.iter("footnoteId") if id(n) not in (skip or set()))
    return tuple(footnotes[i] for i in ids if i in footnotes)


# -- combining filings ----------------------------------------------------------


def combine_filings(filings: Iterable[Form4Filing]) -> tuple[list[InsiderTransaction], list[str]]:
    """One list of trades from many filings, plus notes on what was corrected or merged.

    A 4/A replaces the trades it corrects, and a trade reported separately by related filers (a
    fund and its general partner) is kept once. Identical lots within one filing are all kept:
    they are separate trades.
    """
    notes: list[str] = []
    ordered = sorted(filings, key=lambda f: (f.filed or date.min, f.is_amendment, f.accession))
    current: list[tuple[Form4Filing, list[InsiderTransaction]]] = []
    for filing in ordered:
        original = _find_original(filing, current) if filing.is_amendment else None
        if original is None:
            if filing.is_amendment and filing.transactions:
                notes.append(f"Form 4/A {filing.accession} amends a filing outside this window; counted as filed.")
            current.append((filing, list(filing.transactions)))
            continue
        base, trades = original
        replaced = _apply_amendment(trades, filing.transactions)
        if replaced:
            notes.append(f"Form 4/A {filing.accession} replaced {replaced} trade(s) from {base.accession}.")

    out: list[InsiderTransaction] = []
    merged = 0
    by_trade: dict[tuple[object, ...], list[int]] = defaultdict(list)
    for filing, trades in current:
        taken: set[int] = set()  # each earlier lot absorbs at most one lot of this filing
        added: list[tuple[tuple[object, ...], int]] = []
        for t in trades:
            key: tuple[object, ...] = (
                t.issuer_cik, t.transaction_date, t.code, t.acquired_disposed, t.is_derivative,
                t.security_title.lower(), t.shares, t.price, t.shares_after,
            )  # fmt: skip
            match = next((i for i in by_trade[key] if i not in taken and _same_economic_trade(out[i], t)), None)
            if match is None:
                added.append((key, len(out)))
                out.append(t)
                continue
            taken.add(match)
            merged += 1
            kept = out[match]
            new = [c for c in t.owner_ciks if c not in kept.owner_ciks]
            out[match] = replace(
                kept,
                owner_ciks=(*kept.owner_ciks, *new),
                owner_name=f"{kept.owner_name}; {t.owner_name}" if new else kept.owner_name,
                is_director=kept.is_director or t.is_director,
                is_officer=kept.is_officer or t.is_officer,
                is_ten_percent_owner=kept.is_ten_percent_owner or t.is_ten_percent_owner,
                officer_title=kept.officer_title or t.officer_title,
            )
        for key, index in added:
            by_trade[key].append(index)
    if merged:
        notes.append(f"{merged} trade(s) reported by more than one related filer were counted once.")
    return out, notes


def _same_economic_trade(a: InsiderTransaction, b: InsiderTransaction) -> bool:
    """Two filings with the same trade and the same resulting holding describe one trade if the
    filers overlap, or if someone reports it indirectly or as a 10% owner. Two directors who each
    buy the same lot directly stay separate."""
    if a.shares_after is None or a.shares is None:
        return False
    if set(a.owner_ciks) & set(b.owner_ciks):
        return True
    return "I" in (a.ownership, b.ownership) or (a.is_ten_percent_owner and b.is_ten_percent_owner)


def _find_original(
    amendment: Form4Filing, earlier: list[tuple[Form4Filing, list[InsiderTransaction]]]
) -> tuple[Form4Filing, list[InsiderTransaction]] | None:
    best: tuple[int, int] | None = None
    for i, (f, _) in enumerate(earlier):
        if f.issuer_cik != amendment.issuer_cik or not set(f.owner_ciks) & set(amendment.owner_ciks):
            continue
        same_period = f.period is not None and f.period == amendment.period
        gap = abs((f.filed - amendment.original_filed).days) if f.filed and amendment.original_filed else None
        # The stated submission date can precede the official filing date by a weekend.
        same_filing = gap is not None and gap <= 4
        if not (same_filing or same_period):
            continue
        score = (2 if gap == 0 else 1 if same_filing else 0) + (2 if same_period else 0)
        if best is None or score >= best[0]:
            best = (score, i)
    return earlier[best[1]] if best else None


def _apply_amendment(trades: list[InsiderTransaction], corrections: Sequence[InsiderTransaction]) -> int:
    """Replace each corrected trade in place and append omitted ones; returns how many replaced."""
    scored = [
        (score, i, j)
        for i, old in enumerate(trades)
        for j, new in enumerate(corrections)
        if (score := _correction_score(old, new))
    ]
    used_old: dict[int, int] = {}
    used_new: set[int] = set()
    for _, i, j in sorted(scored, key=lambda s: (-s[0], s[1], s[2])):
        if i not in used_old and j not in used_new:
            used_old[i] = j
            used_new.add(j)
    for i, j in used_old.items():
        trades[i] = corrections[j]
    trades.extend(c for j, c in enumerate(corrections) if j not in used_new)
    return len(used_old)


def _correction_score(old: InsiderTransaction, new: InsiderTransaction) -> int:
    """How surely `new` is a corrected version of `old`; 0 if it looks like a different trade."""
    if old.is_derivative != new.is_derivative or old.security_title.lower() != new.security_title.lower():
        return 0
    same = [
        old.transaction_date == new.transaction_date,
        (old.code, old.acquired_disposed) == (new.code, new.acquired_disposed),
        old.shares == new.shares,
        old.price == new.price,
    ]
    if sum(same) < 2:
        return 0
    if not same[2] and None not in (old.shares_after, new.shares_after, new.shares):
        # A running total that moves by exactly this lot means an omitted trade, not a correction.
        step = (new.shares or 0.0) * (1 if new.acquired_disposed == "A" else -1)
        if (new.shares_after or 0.0) - (old.shares_after or 0.0) == step:
            return 0
    return 2 * sum(same) + (old.ownership == new.ownership)


def _parties(transactions: Iterable[InsiderTransaction]) -> dict[int, int]:
    """Map each owner CIK to one representative of the people and entities it files with."""
    parent: dict[int, int] = {}

    def root(cik: int) -> int:
        parent.setdefault(cik, cik)
        while parent[cik] != cik:
            cik = parent[cik]
        return cik

    for t in transactions:
        for other in t.owner_ciks:
            a, b = root(t.owner_ciks[0]), root(other)
            parent[max(a, b)] = min(a, b)
    return {cik: root(cik) for cik in list(parent)}


def detect_buy_clusters(
    transactions: Iterable[InsiderTransaction],
    *,
    window_days: int = 30,
    min_insiders: int = 2,
) -> list[BuyCluster]:
    """Find windows in which `min_insiders` or more distinct insiders bought on the open market.

    Owners who file together count as one insider. 10b5-1 plan purchases, private and offering
    purchases, option exercises, grants and everything else are ignored. Pass trades that have
    been through `combine_filings`, so amendments and related filers are already resolved.
    """
    if window_days < 1 or min_insiders < 2:
        raise ValueError("window_days must be >= 1 and min_insiders >= 2")
    transactions = list(transactions)
    party = _parties(transactions)
    by_issuer: dict[int, list[InsiderTransaction]] = defaultdict(list)
    for t in transactions:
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
            names: dict[int, str] = {}
            for t in window:
                names.setdefault(party[t.owner_ciks[0]], t.owner_name)
            if len(names) < min_insiders:
                i += 1
                continue
            insiders = {party[t.owner_ciks[0]] for t in window if t.is_officer or t.is_director}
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
    for t in transactions:
        if t.is_derivative:
            continue
        row = out.setdefault(t.kind.value, {"count": 0, "shares": 0.0, "value": 0.0})
        row["count"] += 1
        row["shares"] += t.shares or 0.0
        row["value"] += t.value or 0.0
    return dict(sorted(out.items()))
