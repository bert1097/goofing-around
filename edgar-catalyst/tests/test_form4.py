from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest

from edgar_catalyst.form4 import (
    Form4Error,
    InsiderTransaction,
    TransactionKind,
    classify,
    dedupe,
    detect_buy_clusters,
    parse_form4,
    summarize,
)

from .conftest import form4_bytes


def test_open_market_buy_is_parsed_and_classified() -> None:
    (txn,) = parse_form4(form4_bytes("0001999001-25-000044"), "0001999001-25-000044")
    assert txn.kind is TransactionKind.OPEN_MARKET_BUY
    assert (txn.issuer_cik, txn.issuer_symbol, txn.owner_cik) == (1999001, "NWRB", 1999101)
    assert txn.owner_name == "Castellanos Maria" and txn.officer_title == "Chief Executive Officer"
    assert txn.is_officer and txn.is_director and not txn.is_ten_percent_owner
    assert txn.transaction_date == date(2025, 11, 10)
    assert (txn.code, txn.acquired_disposed, txn.ownership) == ("P", "A", "D")
    assert (txn.shares, txn.price, txn.value, txn.shares_after) == (10000, 24.5, 245000, 417500)
    assert not txn.under_10b5_1 and txn.plan_evidence == ""


def test_10b5_1_sale_flagged_by_checkbox() -> None:
    (txn,) = parse_form4(form4_bytes("0001999001-25-000033"))
    assert txn.kind is TransactionKind.PLANNED_SALE_10B5_1
    assert txn.plan_evidence == "checkbox" and txn.value == 450000


def test_10b5_1_sale_flagged_by_footnote_on_older_schema() -> None:
    (txn,) = parse_form4(form4_bytes("0001999001-25-000034"))
    assert txn.kind is TransactionKind.PLANNED_SALE_10B5_1
    assert txn.plan_evidence == "footnote"
    assert "Rule 10b5-1 trading plan" in txn.footnotes[0]


def test_option_exercise_and_discretionary_sale_are_kept_apart() -> None:
    txns = parse_form4(form4_bytes("0001999001-25-000036"))
    kinds = [(t.code, t.is_derivative, t.kind) for t in txns]
    assert kinds == [
        ("M", False, TransactionKind.OPTION_EXERCISE),
        ("S", False, TransactionKind.OPEN_MARKET_SALE),
        ("M", True, TransactionKind.OPTION_EXERCISE),
    ]
    sale = txns[1]
    # The footnote says the sale was NOT under a 10b5-1 plan; that must not count as a plan.
    assert "not made pursuant to a Rule 10b5-1" in sale.footnotes[0]
    assert not sale.under_10b5_1
    assert txns[2].value is None


def test_grant_and_tax_withholding_are_not_market_trades() -> None:
    grant, withheld = parse_form4(form4_bytes("0001999001-25-000035"))
    assert grant.kind is TransactionKind.GRANT_AWARD
    assert withheld.kind is TransactionKind.TAX_WITHHOLDING


def test_indirect_ownership_and_multiple_lots() -> None:
    lots = parse_form4(form4_bytes("0001999001-25-000046"))
    assert [t.shares for t in lots] == [5000, 3000]
    assert {t.ownership for t in lots} == {"I"}
    assert sum(t.value or 0 for t in lots) == pytest.approx(190700)


@pytest.mark.parametrize(
    ("code", "ad", "derivative", "plan", "expected"),
    [
        ("P", "A", False, False, TransactionKind.OPEN_MARKET_BUY),
        ("P", "A", False, True, TransactionKind.PLANNED_BUY_10B5_1),
        ("S", "D", False, False, TransactionKind.OPEN_MARKET_SALE),
        ("S", "D", False, True, TransactionKind.PLANNED_SALE_10B5_1),
        ("P", "A", True, False, TransactionKind.OTHER),
        ("M", "A", False, False, TransactionKind.OPTION_EXERCISE),
        ("X", "A", False, True, TransactionKind.OPTION_EXERCISE),
        ("F", "D", False, False, TransactionKind.TAX_WITHHOLDING),
        ("A", "A", False, False, TransactionKind.GRANT_AWARD),
        ("G", "D", False, False, TransactionKind.GIFT),
        ("J", "D", False, False, TransactionKind.OTHER),
    ],
)
def test_classification_table(code: str, ad: str, derivative: bool, plan: bool, expected: TransactionKind) -> None:
    assert classify(code, ad, derivative, plan) is expected


@pytest.mark.parametrize(
    "xml",
    [
        b"<notOwnership/>",
        b"<ownershipDocument><issuer/></ownershipDocument>",
        b"<ownershipDocument><unclosed>",
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><ownershipDocument/>',
    ],
)
def test_malformed_or_hostile_xml_is_rejected(xml: bytes) -> None:
    with pytest.raises(Form4Error):
        parse_form4(xml)


# -- clusters -----------------------------------------------------------------


def all_fixture_transactions() -> list[InsiderTransaction]:
    out: list[InsiderTransaction] = []
    for n in (33, 34, 35, 36, 44, 45, 46):
        accession = f"0001999001-25-0000{n}"
        out.extend(parse_form4(form4_bytes(accession), accession))
    out.extend(parse_form4(form4_bytes("0001999001-25-000047", "form4a.xml"), "0001999001-25-000047"))
    return out


def test_detects_three_insider_buy_cluster_and_ignores_everything_else() -> None:
    (cluster,) = detect_buy_clusters(all_fixture_transactions(), window_days=30, min_insiders=3)
    assert cluster.insiders == ("Castellanos Maria", "Lindqvist Erik", "Okafor Daniel")
    assert (cluster.start, cluster.end) == (date(2025, 11, 10), date(2025, 11, 14))
    assert cluster.insider_count == 3 and cluster.officer_or_director_count == 3
    # Four lots: the 4/A restating the CFO's purchase is not double counted.
    assert cluster.transaction_count == 4
    assert cluster.total_shares == 22000
    assert cluster.total_value == pytest.approx(245000 + 96400 + 119000 + 71700)


def test_amendment_duplicate_is_removed() -> None:
    txns = all_fixture_transactions()
    cfo = [t for t in txns if t.owner_cik == 1999102]
    assert len(cfo) == 2 and len(dedupe(cfo)) == 1


def base_buy() -> InsiderTransaction:
    return parse_form4(form4_bytes("0001999001-25-000044"))[0]


def buy(owner: int, day: int, **changes: object) -> InsiderTransaction:
    return replace(
        base_buy(), owner_cik=owner, owner_name=f"Insider {owner}", transaction_date=date(2025, 1, 1) + timedelta(days=day), **changes  # type: ignore[arg-type]
    )


def test_one_insider_buying_repeatedly_is_not_a_cluster() -> None:
    assert detect_buy_clusters([buy(1, 0), buy(1, 3), buy(1, 9, shares=500.0)]) == []


def test_buys_outside_the_window_do_not_cluster() -> None:
    assert detect_buy_clusters([buy(1, 0), buy(2, 30)], window_days=30) == []
    assert len(detect_buy_clusters([buy(1, 0), buy(2, 29)], window_days=30)) == 1


def test_window_slides_to_find_a_later_cluster() -> None:
    txns = [buy(1, 0), buy(2, 20), buy(3, 35), buy(4, 40)]
    (cluster,) = detect_buy_clusters(txns, window_days=30, min_insiders=3)
    assert cluster.insiders == ("Insider 2", "Insider 3", "Insider 4")


def test_plan_buys_and_sales_never_form_a_cluster() -> None:
    planned = replace(buy(2, 1), kind=TransactionKind.PLANNED_BUY_10B5_1, under_10b5_1=True)
    sale = replace(buy(3, 2), code="S", acquired_disposed="D", kind=TransactionKind.OPEN_MARKET_SALE)
    assert detect_buy_clusters([buy(1, 0), planned, sale]) == []


def test_clusters_are_per_issuer() -> None:
    assert detect_buy_clusters([buy(1, 0), buy(2, 1, issuer_cik=777)]) == []


def test_invalid_cluster_parameters() -> None:
    with pytest.raises(ValueError):
        detect_buy_clusters([], min_insiders=1)


def test_summary_totals_by_kind() -> None:
    summary = summarize(all_fixture_transactions())
    assert summary["open_market_buy"] == {"count": 4, "shares": 22000.0, "value": pytest.approx(532100.0)}
    assert summary["planned_sale_10b5_1"] == {"count": 2, "shares": 20000.0, "value": 595000.0}
    assert summary["open_market_sale"] == {"count": 1, "shares": 20000.0, "value": 560000.0}
    assert summary["option_exercise"]["count"] == 1  # derivative leg excluded
