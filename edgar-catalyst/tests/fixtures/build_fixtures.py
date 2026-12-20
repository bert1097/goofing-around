"""Regenerates the synthetic EDGAR fixtures under tests/fixtures/edgar/.

Northwind Robotics Corp (CIK 1999001, ticker NWRB) is fictional. The files follow the
real EDGAR layouts: companyfacts JSON, submissions JSON, 10-Q HTML and Form 4 ownership XML.
Run: python tests/fixtures/build_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent / "edgar"
CIK = 1999001
M = 1_000_000

# (fiscal year, period) -> (start, end, form, filed, accession)
FILINGS = {
    (2024, "Q1"): ("2024-03-31", "10-Q", "2024-05-08", "0001999001-24-000020"),
    (2024, "Q2"): ("2024-06-30", "10-Q", "2024-08-07", "0001999001-24-000030"),
    (2024, "Q3"): ("2024-09-30", "10-Q", "2024-11-06", "0001999001-24-000040"),
    (2024, "FY"): ("2024-12-31", "10-K", "2025-02-20", "0001999001-25-000010"),
    (2025, "Q1"): ("2025-03-31", "10-Q", "2025-05-07", "0001999001-25-000020"),
    (2025, "Q2"): ("2025-06-30", "10-Q", "2025-08-06", "0001999001-25-000030"),
    (2025, "Q3"): ("2025-09-30", "10-Q", "2025-11-05", "0001999001-25-000040"),
}
Q_START = {"Q1": "01-01", "Q2": "04-01", "Q3": "07-01", "FY": "10-01"}
Q_END = {"Q1": "03-31", "Q2": "06-30", "Q3": "09-30", "FY": "12-31"}
ORDER = ["Q1", "Q2", "Q3", "FY"]

Series = dict[int, list[float]]

# Single-quarter values in $M (Q4 listed under "FY" position).
REVENUE: Series = {2024: [100, 110, 120, 130], 2025: [125, 143, 162]}
COST: Series = {2024: [60, 65, 70, 75], 2025: [72, 80, 89.1]}
OPINC: Series = {2024: [10, 12, 15, 18], 2025: [15, 20, 24.3]}
OCF: Series = {2024: [12, 15, 18, 21], 2025: [16, 22, 26]}
CAPEX: Series = {2024: [4, 5, 6, 7], 2025: [5, 6, 7]}
SHARES_Q: Series = {2024: [49.0, 49.5, 50.0], 2025: [51.5, 52.0, 52.5]}
SHARES_YTD: Series = {2024: [49.0, 49.25, 49.5, 49.8], 2025: [51.5, 51.75, 52.0]}
# What the Q3 2024 10-Q originally reported, before the restatement in the Q3 2025 10-Q.
ORIGINAL_Q3_2024_REVENUE = 119


def row(start: str | None, end: str, val: float, fy: int, fp: str, key: tuple[int, str]) -> dict[str, Any]:
    _, form, filed, accn = FILINGS[key]
    out: dict[str, Any] = {"end": end, "val": val, "accn": accn, "fy": fy, "fp": fp, "form": form, "filed": filed}
    if start:
        out = {"start": start, **out}
    return out


def flow_rows(series: Series, *, quarterly: bool, scale: float = M) -> list[dict[str, Any]]:
    """Rows as filed: 10-Qs give the quarter (if `quarterly`) and year-to-date, each with the
    prior-year comparative; the 10-K gives the full year only."""
    rows = []
    for (fy, fp), _ in FILINGS.items():
        idx = ORDER.index(fp)
        years = [fy] if fy - 1 not in series else [fy - 1, fy]
        for year in years:
            values = series[year]
            if idx >= len(values):
                continue
            ytd = round(sum(values[: idx + 1]) * scale)
            end = f"{year}-{Q_END[fp]}"
            if fp == "FY":
                rows.append(row(f"{year}-01-01", end, ytd, fy, fp, (fy, fp)))
                continue
            if quarterly:
                rows.append(row(f"{year}-{Q_START[fp]}", end, round(values[idx] * scale), fy, fp, (fy, fp)))
            if idx > 0 or not quarterly:
                rows.append(row(f"{year}-01-01", end, ytd, fy, fp, (fy, fp)))
    return rows


def units(rows: list[dict[str, Any]], unit: str = "USD") -> dict[str, Any]:
    return {"label": "", "description": "", "units": {unit: rows}}


def company_facts() -> dict[str, Any]:
    revenue = flow_rows(REVENUE, quarterly=True)
    for r in revenue:  # the Q3 2024 10-Q originally reported $119M for the quarter
        if r["accn"] == FILINGS[(2024, "Q3")][3] and r["end"] == "2024-09-30":
            r["val"] -= (120 - ORIGINAL_Q3_2024_REVENUE) * M
    early = {FILINGS[(2024, "Q1")][3], FILINGS[(2024, "Q2")][3]}
    share_rows = []
    for (fy, fp), _ in FILINGS.items():
        idx = ORDER.index(fp)
        for year in (fy - 1, fy):
            if year not in SHARES_Q:
                continue
            end = f"{year}-{Q_END[fp]}"
            if fp != "FY" and idx < len(SHARES_Q[year]):
                share_rows.append(row(f"{year}-{Q_START[fp]}", end, SHARES_Q[year][idx] * M, fy, fp, (fy, fp)))
            if idx > 0 and idx < len(SHARES_YTD[year]):
                share_rows.append(row(f"{year}-01-01", end, SHARES_YTD[year][idx] * M, fy, fp, (fy, fp)))

    def instant(values: dict[str, float]) -> list[dict[str, Any]]:
        rows = []
        for end, val in values.items():
            for key, (period_end, *_rest) in FILINGS.items():
                if period_end == end or (end == "2024-12-31" and key[0] == 2025):
                    rows.append(row(None, end, val * M, key[0], key[1], key))
        return rows

    gaap = {
        "Revenues": units([r for r in revenue if r["accn"] in early]),
        "RevenueFromContractWithCustomerExcludingAssessedTax": units([r for r in revenue if r["accn"] not in early]),
        "CostOfRevenue": units(flow_rows(COST, quarterly=True)),
        "OperatingIncomeLoss": units(flow_rows(OPINC, quarterly=True)),
        "NetCashProvidedByUsedInOperatingActivities": units(flow_rows(OCF, quarterly=False)),
        "PaymentsToAcquirePropertyPlantAndEquipment": units(flow_rows(CAPEX, quarterly=False)),
        "WeightedAverageNumberOfDilutedSharesOutstanding": units(share_rows, "shares"),
        "CashAndCashEquivalentsAtCarryingValue": units(
            instant({"2024-12-31": 70, "2025-03-31": 72, "2025-06-30": 75, "2025-09-30": 80})
        ),
        "ShortTermInvestments": units(instant({"2024-12-31": 15, "2025-09-30": 20})),
        "LongTermDebtNoncurrent": units(instant({"2024-12-31": 150, "2025-09-30": 150})),
        "LongTermDebtCurrent": units(instant({"2024-12-31": 10, "2025-09-30": 10})),
        "CommercialPaper": units(instant({"2025-09-30": 5})),
    }
    return {"cik": CIK, "entityName": "Northwind Robotics Corp", "facts": {"us-gaap": gaap}}


# (accession, form, filed, report date, primary document, 8-K items)
INDEX = [
    ("0001999001-25-000047", "4/A", "2025-11-18", "2025-11-12", "xslF345X05/form4a.xml", ""),
    ("0001999001-25-000046", "4", "2025-11-17", "2025-11-14", "xslF345X05/form4.xml", ""),
    ("0001999001-25-000045", "4", "2025-11-13", "2025-11-12", "xslF345X05/form4.xml", ""),
    ("0001999001-25-000044", "4", "2025-11-12", "2025-11-10", "xslF345X05/form4.xml", ""),
    ("0001999001-25-000040", "10-Q", "2025-11-05", "2025-09-30", "nwrb-20250930.htm", ""),
    ("0001999001-25-000039", "8-K", "2025-11-04", "2025-11-04", "nwrb-8k.htm", "2.02,9.01"),
    ("0001999001-25-000036", "4", "2025-10-03", "2025-10-01", "xslF345X05/form4.xml", ""),
    ("0001999001-25-000035", "4", "2025-09-17", "2025-09-15", "xslF345X05/form4.xml", ""),
    ("0001999001-25-000034", "4", "2025-09-05", "2025-09-03", "xslF345X03/form4.xml", ""),
    ("0001999001-25-000033", "4", "2025-08-22", "2025-08-20", "xslF345X05/form4.xml", ""),
    ("0001999001-25-000032", "8-K", "2025-08-18", "2025-08-15", "nwrb-8k.htm", "5.02"),
    ("0001999001-25-000030", "10-Q", "2025-08-06", "2025-06-30", "nwrb-20250630.htm", ""),
    ("0001999001-25-000020", "10-Q", "2025-05-07", "2025-03-31", "nwrb-20250331.htm", ""),
    ("0001999001-25-000010", "10-K", "2025-02-20", "2024-12-31", "nwrb-20241231.htm", ""),
]


def submissions() -> dict[str, Any]:
    cols = ["accessionNumber", "form", "filingDate", "reportDate", "primaryDocument", "items"]
    return {
        "cik": str(CIK),
        "name": "Northwind Robotics Corp",
        "tickers": ["NWRB"],
        "exchanges": ["Nasdaq"],
        "sic": "3569",
        "filings": {"recent": {c: [r[i] for r in INDEX] for i, c in enumerate(cols)}, "files": []},
    }


def txn(
    date: str, code: str, shares: float, price: float, ad: str, after: float,
    *, title: str = "Common Stock", own: str = "D", footnote: str = "", nature: str = "",
) -> str:
    note = f'<footnoteId id="{footnote}"/>' if footnote else ""
    nature_xml = f"<natureOfOwnership><value>{nature}</value></natureOfOwnership>" if nature else ""
    return f"""
        <nonDerivativeTransaction>
            <securityTitle><value>{title}</value></securityTitle>
            <transactionDate><value>{date}</value></transactionDate>
            <transactionCoding>
                <transactionFormType>4</transactionFormType>
                <transactionCode>{code}</transactionCode>
                <equitySwapInvolved>0</equitySwapInvolved>
            </transactionCoding>
            <transactionAmounts>
                <transactionShares><value>{shares:g}</value></transactionShares>
                <transactionPricePerShare><value>{price:g}</value>{note}</transactionPricePerShare>
                <transactionAcquiredDisposedCode><value>{ad}</value></transactionAcquiredDisposedCode>
            </transactionAmounts>
            <postTransactionAmounts>
                <sharesOwnedFollowingTransaction><value>{after:g}</value></sharesOwnedFollowingTransaction>
            </postTransactionAmounts>
            <ownershipNature>
                <directOrIndirectOwnership><value>{own}</value></directOrIndirectOwnership>{nature_xml}
            </ownershipNature>
        </nonDerivativeTransaction>"""


OPTION_EXERCISE = """
    <derivativeTable>
        <derivativeTransaction>
            <securityTitle><value>Employee Stock Option (right to buy)</value></securityTitle>
            <conversionOrExercisePrice><value>5</value></conversionOrExercisePrice>
            <transactionDate><value>2025-10-01</value></transactionDate>
            <transactionCoding>
                <transactionFormType>4</transactionFormType>
                <transactionCode>M</transactionCode>
                <equitySwapInvolved>0</equitySwapInvolved>
            </transactionCoding>
            <transactionAmounts>
                <transactionShares><value>20000</value></transactionShares>
                <transactionPricePerShare><value>0</value></transactionPricePerShare>
                <transactionAcquiredDisposedCode><value>D</value></transactionAcquiredDisposedCode>
            </transactionAmounts>
            <exerciseDate><footnoteId id="F1"/></exerciseDate>
            <expirationDate><value>2029-03-15</value></expirationDate>
            <underlyingSecurity>
                <underlyingSecurityTitle><value>Common Stock</value></underlyingSecurityTitle>
                <underlyingSecurityShares><value>20000</value></underlyingSecurityShares>
            </underlyingSecurity>
            <postTransactionAmounts>
                <sharesOwnedFollowingTransaction><value>40000</value></sharesOwnedFollowingTransaction>
            </postTransactionAmounts>
            <ownershipNature><directOrIndirectOwnership><value>D</value></directOrIndirectOwnership></ownershipNature>
        </derivativeTransaction>
    </derivativeTable>"""


def form4(
    *, schema: str, doc_type: str, period: str, owner_cik: int, owner: str, director: bool, officer: bool,
    title: str, plan: str | None, rows: str, extra: str = "", footnotes: dict[str, str] | None = None,
) -> str:
    plan_xml = f"\n    <aff10b5One>{plan}</aff10b5One>" if plan is not None else ""
    title_xml = f"\n            <officerTitle>{title}</officerTitle>" if title else ""
    notes = ""
    if footnotes:
        body = "".join(f'\n        <footnote id="{k}">{v}</footnote>' for k, v in footnotes.items())
        notes = f"\n    <footnotes>{body}\n    </footnotes>"
    return f"""<?xml version="1.0"?>
<ownershipDocument>
    <schemaVersion>{schema}</schemaVersion>
    <documentType>{doc_type}</documentType>
    <periodOfReport>{period}</periodOfReport>
    <issuer>
        <issuerCik>000{CIK}</issuerCik>
        <issuerName>Northwind Robotics Corp</issuerName>
        <issuerTradingSymbol>NWRB</issuerTradingSymbol>
    </issuer>
    <reportingOwner>
        <reportingOwnerId>
            <rptOwnerCik>000{owner_cik}</rptOwnerCik>
            <rptOwnerName>{owner}</rptOwnerName>
        </reportingOwnerId>
        <reportingOwnerRelationship>
            <isDirector>{int(director)}</isDirector>
            <isOfficer>{int(officer)}</isOfficer>
            <isTenPercentOwner>0</isTenPercentOwner>
            <isOther>0</isOther>{title_xml}
        </reportingOwnerRelationship>
    </reportingOwner>{plan_xml}
    <nonDerivativeTable>{rows}
    </nonDerivativeTable>{extra}{notes}
    <ownerSignature>
        <signatureName>/s/ Attorney-in-Fact</signatureName>
        <signatureDate>{period}</signatureDate>
    </ownerSignature>
</ownershipDocument>
"""


CFO_BUY: dict[str, Any] = dict(
    schema="X0508", period="2025-11-12", owner_cik=1999102, owner="Lindqvist Erik", director=False,
    officer=True, title="Chief Financial Officer", plan="0",
    rows=txn("2025-11-12", "P", 4000, 24.10, "A", 61000),
)

FORM4S = {
    "0001999001-25-000044/form4.xml": form4(
        schema="X0508", doc_type="4", period="2025-11-10", owner_cik=1999101, owner="Castellanos Maria",
        director=True, officer=True, title="Chief Executive Officer", plan="0",
        rows=txn("2025-11-10", "P", 10000, 24.50, "A", 417500),
    ),
    "0001999001-25-000045/form4.xml": form4(doc_type="4", **CFO_BUY),
    "0001999001-25-000047/form4a.xml": form4(doc_type="4/A", **CFO_BUY),
    "0001999001-25-000046/form4.xml": form4(
        schema="X0508", doc_type="4", period="2025-11-14", owner_cik=1999103, owner="Okafor Daniel",
        director=True, officer=False, title="", plan="0",
        rows=txn("2025-11-14", "P", 5000, 23.80, "A", 30000, own="I", nature="By family trust")
        + txn("2025-11-14", "P", 3000, 23.90, "A", 33000, own="I", nature="By family trust"),
    ),
    "0001999001-25-000033/form4.xml": form4(
        schema="X0508", doc_type="4", period="2025-08-20", owner_cik=1999104, owner="Rao Priya",
        director=False, officer=True, title="Chief Technology Officer", plan="1",
        rows=txn("2025-08-20", "S", 15000, 30.00, "D", 120000),
    ),
    # Older schema: no aff10b5One checkbox, the plan is disclosed only in a footnote.
    "0001999001-25-000034/form4.xml": form4(
        schema="X0306", doc_type="4", period="2025-09-03", owner_cik=1999105, owner="Brandt Helen",
        director=True, officer=False, title="", plan=None,
        rows=txn("2025-09-03", "S", 5000, 29.00, "D", 45000, footnote="F1"),
        footnotes={
            "F1": "The sales reported on this Form 4 were effected pursuant to a Rule 10b5-1 trading plan "
            "adopted by the reporting person on March 4, 2025."
        },
    ),
    "0001999001-25-000035/form4.xml": form4(
        schema="X0508", doc_type="4", period="2025-09-15", owner_cik=1999101, owner="Castellanos Maria",
        director=True, officer=True, title="Chief Executive Officer", plan="0",
        rows=txn("2025-09-15", "A", 12000, 0, "A", 412000, footnote="F1")
        + txn("2025-09-15", "F", 4500, 29.50, "D", 407500, footnote="F2"),
        footnotes={
            "F1": "Represents restricted stock units that vested on the transaction date.",
            "F2": "Shares withheld by the issuer to satisfy tax withholding obligations upon vesting.",
        },
    ),
    "0001999001-25-000036/form4.xml": form4(
        schema="X0508", doc_type="4", period="2025-10-01", owner_cik=1999106, owner="Tanaka Kenji",
        director=False, officer=True, title="VP, Manufacturing", plan="0",
        rows=txn("2025-10-01", "M", 20000, 5.00, "A", 52000) + txn("2025-10-01", "S", 20000, 28.00, "D", 32000, footnote="F2"),
        extra=OPTION_EXERCISE,
        footnotes={
            "F1": "The option is fully vested and exercisable.",
            "F2": "This sale was not made pursuant to a Rule 10b5-1 trading plan.",
        },
    ),
}

TOC = """<div><p>TABLE OF CONTENTS</p><table>
<tr><td>PART I</td><td>FINANCIAL INFORMATION</td><td></td></tr>
<tr><td><a href="#i1">Item 1.</a></td><td>Financial Statements</td><td>3</td></tr>
<tr><td><a href="#i2">Item 2.</a></td><td>Management&#8217;s Discussion and Analysis of Financial Condition and Results of Operations</td><td>14</td></tr>
<tr><td>Item 3.</td><td>Quantitative and Qualitative Disclosures About Market Risk</td><td>22</td></tr>
<tr><td>Item 4.</td><td>Controls and Procedures</td><td>22</td></tr>
<tr><td>PART II</td><td>OTHER INFORMATION</td><td></td></tr>
<tr><td>Item 1.</td><td>Legal Proceedings</td><td>23</td></tr>
<tr><td>Item 1A.</td><td>Risk Factors</td><td>23</td></tr>
<tr><td>Item 2.</td><td>Unregistered Sales of Equity Securities and Use of Proceeds</td><td>27</td></tr>
<tr><td>Item 6.</td><td>Exhibits</td><td>28</td></tr>
</table></div>"""

MDNA_COMMON = [
    "We design and manufacture autonomous mobile robots and motion-control systems for warehouses and "
    "light-industrial customers. We sell hardware, recurring fleet-management software subscriptions and "
    "multi-year service contracts.",
    "Item 1A. Risk Factors in our Annual Report on Form 10-K for the year ended December 31, 2024 describes "
    "factors that could cause our actual results to differ materially from the forward-looking statements in this "
    "discussion, and you should read this discussion together with those risk factors and our condensed "
    "consolidated financial statements.",
    "Research and development expense increased primarily because of higher headcount in our perception and "
    "navigation software teams.",
]
MDNA = {
    "q2": [
        "Revenue for the three months ended June 30, 2025 was $143.0 million, an increase of 30% from $110.0 "
        "million in the same period of 2024, driven by higher unit shipments to existing warehouse customers.",
        "Gross margin was 44.1% compared with 40.9% in the prior-year period, reflecting a larger mix of software "
        "subscription revenue.",
        "As of June 30, 2025 we had cash and cash equivalents of $75.0 million. We believe our existing cash and "
        "cash flow from operations will be sufficient to meet our needs for at least the next twelve months.",
    ],
    "q3": [
        "Revenue for the three months ended September 30, 2025 was $162.0 million, an increase of 35% from $120.0 "
        "million in the same period of 2024, driven by higher unit shipments to existing warehouse customers.",
        "Gross margin was 45.0% compared with 41.7% in the prior-year period, reflecting a larger mix of software "
        "subscription revenue.",
        "In September 2025 we committed to a plan to consolidate our Dayton assembly operations into our Monterrey "
        "facility. We expect to record restructuring charges of approximately $9 million, mostly severance and "
        "accelerated depreciation, over the next two quarters.",
        "As of September 30, 2025 we had cash and cash equivalents of $80.0 million and $5.0 million of commercial "
        "paper outstanding. We believe our existing cash and cash flow from operations will be sufficient to meet "
        "our needs for at least the next twelve months.",
    ],
}

RISK_UNCHANGED = [
    "We rely on a small number of contract manufacturers and single-source suppliers for key components, "
    "including battery cells and precision gearboxes. Any interruption in supply could delay shipments, increase "
    "our costs and damage our relationships with customers.",
    "The market for warehouse automation is intensely competitive. Several of our competitors have greater "
    "financial, technical and marketing resources than we do and may be able to respond more quickly to new "
    "technologies or devote greater resources to the sale of their products.",
    "A breach of our information systems or of the fleet-management software running at customer sites could "
    "disrupt our operations, expose confidential data and subject us to liability and reputational harm.",
]
RISK = {
    "q2": [
        "We depend on a limited number of customers for a significant portion of our revenue. Our three largest "
        "customers accounted for approximately 38% of our revenue in the six months ended June 30, 2025, and the "
        "loss of any of them could materially harm our results of operations.",
        "We are currently defending a patent infringement lawsuit brought by Halden Motion Systems in the District "
        "of Delaware. An adverse judgment could require us to pay substantial damages or redesign our drive units.",
    ],
    "q3": [
        "We depend on a limited number of customers for a significant portion of our revenue. Our three largest "
        "customers accounted for approximately 46% of our revenue in the nine months ended September 30, 2025, and "
        "the loss of any of them could materially harm our results of operations.",
        "In October 2025, the U.S. Department of Commerce issued new export control rules covering certain lidar "
        "sensors and motion-control semiconductors. These rules impose license requirements on shipments to several "
        "of our distributors in Asia, and newly announced tariffs on imported actuators may raise our component "
        "costs. We may be unable to obtain licenses on a timely basis or to pass higher costs on to customers.",
    ],
}


def ten_q(quarter: str, period_label: str) -> str:
    def paras(items: list[str]) -> str:
        return "\n".join(f"<p style=\"margin:6pt 0\">{p}</p>" for p in items)

    mdna = [MDNA_COMMON[0], MDNA[quarter][0], MDNA[quarter][1], MDNA_COMMON[2], *MDNA[quarter][2:], MDNA_COMMON[1]]
    risk = [RISK[quarter][0], RISK_UNCHANGED[0], RISK_UNCHANGED[1], *RISK[quarter][1:], RISK_UNCHANGED[2]]
    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL">
<head><title>nwrb-10q</title><style>p {{ font-family: Times }}</style></head>
<body>
<div style="display:none"><ix:header><ix:hidden><ix:nonNumeric name="dei:DocumentType">10-Q</ix:nonNumeric>
Item 1A. Risk Factors hidden metadata that must never be read as a heading.</ix:hidden></ix:header></div>
<p><b>FORM 10-Q</b></p>
<p>QUARTERLY REPORT PURSUANT TO SECTION 13 OR 15(d) OF THE SECURITIES EXCHANGE ACT OF 1934</p>
<p>For the quarterly period ended {period_label}</p>
<p>NORTHWIND ROBOTICS CORP</p>
{TOC}
<p><b>PART I &#8212; FINANCIAL INFORMATION</b></p>
<p id="i1"><b>Item 1. Financial Statements</b></p>
<p>The condensed consolidated financial statements and accompanying notes are unaudited.</p>
<div id="i2"><span style="font-weight:bold">Item&#160;2.&#160;Management&#8217;s Discussion and Analysis of
Financial Condition and Results of Operations</span></div>
{paras(mdna)}
<p><b>Item 3. Quantitative and Qualitative Disclosures About Market Risk</b></p>
<p>There have been no material changes in our exposure to market risk during the period.</p>
<p><b>Item 4. Controls and Procedures</b></p>
<p>Our disclosure controls and procedures were effective as of the end of the period covered by this report.</p>
<p><b>PART II &#8212; OTHER INFORMATION</b></p>
<p><b>Item 1. Legal Proceedings</b></p>
<p>See Note 9 to the condensed consolidated financial statements.</p>
<table><tr><td><b>Item 1A.</b></td><td><b>Risk Factors</b></td></tr></table>
{paras(risk)}
<p><b>Item 2. Unregistered Sales of Equity Securities and Use of Proceeds</b></p>
<p>None during the period covered by this report.</p>
<p><b>Item 6. Exhibits</b></p>
<p>31.1 Certification of the Chief Executive Officer. 32.1 Section 1350 certification.</p>
<p><b>SIGNATURES</b></p>
<p>Pursuant to the requirements of the Securities Exchange Act of 1934, the registrant has duly caused this
report to be signed on its behalf.</p>
</body></html>
"""


def main() -> None:
    def write(rel: str, text: str) -> None:
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def dump(data: Any) -> str:
        return json.dumps(data, indent=1) + "\n"

    write(f"data.sec.gov/api/xbrl/companyfacts/CIK{CIK:010d}.json", dump(company_facts()))
    write(f"data.sec.gov/submissions/CIK{CIK:010d}.json", dump(submissions()))
    tickers = {
        "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
        "1": {"cik_str": CIK, "ticker": "NWRB", "title": "Northwind Robotics Corp"},
    }
    write("www.sec.gov/files/company_tickers.json", dump(tickers))
    archive = f"www.sec.gov/Archives/edgar/data/{CIK}"
    write(f"{archive}/000199900125000030/nwrb-20250630.htm", ten_q("q2", "June 30, 2025"))
    write(f"{archive}/000199900125000040/nwrb-20250930.htm", ten_q("q3", "September 30, 2025"))
    for rel, xml in FORM4S.items():
        accession, name = rel.split("/")
        write(f"{archive}/{accession.replace('-', '')}/{name}", xml)


if __name__ == "__main__":
    main()
