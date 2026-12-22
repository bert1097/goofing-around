"""Render the dossier as deterministic JSON and a single self-contained HTML file."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any, Mapping

_CSS = """
:root{--bg:#f6f5f1;--card:#fff;--ink:#1c1d21;--mute:#6b6f76;--line:#e2e0d9;--accent:#1f5f8b;
--good:#1d7a4f;--bad:#a8322d;--warn:#8a6100;--ins:#dff3e4;--del:#fbe1df}
@media(prefers-color-scheme:dark){:root{--bg:#14161a;--card:#1d2026;--ink:#e8e8e6;--mute:#9aa0a8;
--line:#30343c;--accent:#7db7de;--good:#62c692;--bad:#ee8079;--warn:#e0b354;--ins:#1e3a2a;--del:#472321}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1040px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:21px;margin:0}h3{font-size:15px;margin:26px 0 10px;
text-transform:uppercase;letter-spacing:.06em;color:var(--mute)}h4{font-size:15px;margin:18px 0 6px}
.sub,.mute{color:var(--mute)}.sub{margin:0 0 20px}
nav a{display:inline-block;margin:0 10px 8px 0;color:var(--accent)}
.company{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:22px;margin-top:22px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile{border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.tile b{display:block;font-size:20px;font-variant-numeric:tabular-nums}
.tile span{font-size:12px;color:var(--mute)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}
th,td{padding:6px 9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child,td.l,th.l{text-align:left}
th{color:var(--mute);font-weight:600}
ul.signals{margin:0;padding-left:20px}
.badge{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid var(--line)}
.badge.buy{color:var(--good);border-color:var(--good)}.badge.sale{color:var(--bad);border-color:var(--bad)}
.badge.plan{color:var(--warn);border-color:var(--warn)}
.cluster{border-left:4px solid var(--good);padding:8px 12px;margin:8px 0;background:var(--ins);border-radius:4px}
.gaps{border-left:4px solid var(--warn);padding:8px 12px;margin:12px 0 0;border-radius:4px;border-top:1px solid var(--line);
border-right:1px solid var(--line);border-bottom:1px solid var(--line)}.gaps ul{margin:4px 0 0;padding-left:20px}
.change{border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:8px 0}
.change p{margin:6px 0 0}.score{float:right;font-size:12px;color:var(--mute)}
ins{background:var(--ins);text-decoration:none}del{background:var(--del)}
.pos{color:var(--good)}.neg{color:var(--bad)}
footer{margin-top:30px;font-size:13px;color:var(--mute)}
"""

_KIND_LABELS = {
    "open_market_buy": ("Open-market buy", "buy"),
    "open_market_sale": ("Open-market sale", "sale"),
    "planned_buy_10b5_1": ("10b5-1 plan buy", "plan"),
    "planned_sale_10b5_1": ("10b5-1 plan sale", "plan"),
    "private_or_offering_buy": ("Private / offering buy", ""),
    "private_or_offering_sale": ("Private / offering sale", ""),
    "sell_to_cover": ("Sell to cover tax", ""),
    "option_exercise": ("Option exercise", ""),
    "tax_withholding": ("Tax withholding", ""),
    "grant_award": ("Grant / award", ""),
    "gift": ("Gift", ""),
    "other": ("Other", ""),
}


def to_json(dossier: Mapping[str, Any]) -> str:
    return json.dumps(dossier, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _e(value: Any) -> str:
    return escape(str(value), quote=True)


def _money(value: float | None) -> str:
    if value is None:
        return "–"
    sign, v = ("-" if value < 0 else ""), abs(value)
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= limit:
            return f"{sign}${v / limit:,.1f}{suffix}"
    return f"{sign}${v:,.0f}"


def _pct(value: float | None, signed: bool = False) -> str:
    if value is None:
        return "–"
    return f"{value * 100:+.1f}%" if signed else f"{value * 100:.1f}%"


def _num(value: float | None) -> str:
    return "–" if value is None else f"{value:,.0f}"


def _tone(value: float | None, invert: bool = False) -> str:
    if value is None or value == 0:
        return ""
    return "pos" if (value > 0) != invert else "neg"


def _tile(label: str, value: str, tone: str = "") -> str:
    return f'<div class="tile"><b class="{tone}">{_e(value)}</b><span>{_e(label)}</span></div>'


def _financials(fin: Mapping[str, Any] | None) -> str:
    if not fin or not fin.get("period_end"):
        return '<p class="mute">No financial snapshot available.</p>'
    nd = fin.get("net_debt")
    gm_pp, om_pp = fin["gross_margin_change_yoy_pp"], fin["operating_margin_change_yoy_pp"]
    tiles = [
        _tile("Revenue growth YoY", _pct(fin["revenue_yoy"], True), _tone(fin["revenue_yoy"])),
        _tile(f"Gross margin ({'–' if gm_pp is None else f'{gm_pp:+.1f} pp YoY'})", _pct(fin["gross_margin"]), _tone(gm_pp)),
        _tile(f"Operating margin ({'–' if om_pp is None else f'{om_pp:+.1f} pp YoY'})", _pct(fin["operating_margin"]), _tone(om_pp)),
        _tile("Free cash flow, trailing 12 mo", _money(fin["free_cash_flow_ttm"]), _tone(fin["free_cash_flow_ttm"])),
        _tile("Diluted shares YoY", _pct(fin["share_dilution_yoy"], True), _tone(fin["share_dilution_yoy"], invert=True)),
        _tile(f"Net debt ({_e(nd['as_of'])})" if nd else "Net debt", _money(nd["net_debt"]) if nd else "–"),
    ]
    rows = "".join(
        f"<tr><td>{_e(q['period_end'])}</td><td>{_money(q['revenue'])}</td>"
        f"<td class=\"{_tone(q['revenue_yoy'])}\">{_pct(q['revenue_yoy'], True)}</td>"
        f"<td>{_pct(q['gross_margin'])}</td><td>{_pct(q['operating_margin'])}</td>"
        f"<td>{_money(q['operating_cash_flow'])}</td><td>{_money(q['capex'])}</td>"
        f"<td>{_money(q['free_cash_flow'])}</td></tr>"
        for q in reversed(fin["quarters"])
    )
    return (
        f'<p class="mute">Quarter ended {_e(fin["period_end"])}</p><div class="tiles">{"".join(tiles)}</div>'
        '<div class="scroll"><table><thead><tr><th>Quarter end</th><th>Revenue</th><th>YoY</th>'
        "<th>Gross margin</th><th>Op. margin</th><th>Op. cash flow</th><th>Capex</th><th>Free cash flow</th>"
        f"</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def _change(change: Mapping[str, Any]) -> str:
    if change["kind"] == "modified":
        tags = {"equal": "{}", "insert": "<ins>{}</ins>", "delete": "<del>{}</del>"}
        body = " ".join(tags[op].format(_e(text)) for op, text in change["segments"])
    else:
        body = _e(change["text"])
    extras = ""
    if change["numeric_changes"]:
        shifts = ", ".join(f"{_e(a)} → {_e(b)}" for a, b in change["numeric_changes"])
        extras += f'<p class="mute">Figures changed: {shifts}</p>'
    if change["novel_terms"]:
        label = "Terms no longer used" if change["kind"] == "removed" else "New terms"
        extras += f'<p class="mute">{label}: {_e(", ".join(change["novel_terms"][:12]))}</p>'
    return f'<div class="change"><span class="score">novelty {change["novelty"]:.2f}</span><p>{body}</p>{extras}</div>'


def _diff(diff: Mapping[str, Any] | None) -> str:
    if not diff:
        return '<p class="mute">No filing comparison available.</p>'
    cur, prev = diff["current"], diff["previous"]
    out = [
        f'<p class="mute">{_e(diff["form"])} filed {_e(cur["filing_date"])} (period {_e(cur["report_date"])}) '
        f'vs. {_e(diff["form"])} filed {_e(prev["filing_date"])} (period {_e(prev["report_date"])})</p>'
    ]
    for section in diff["sections"]:
        out.append(
            f'<h4>{_e(section["label"])}</h4><p class="mute">Novelty {section["novelty_score"]:.2f} · '
            f'{section["retained_ratio"] * 100:.0f}% of text unchanged · {section["added_count"]} added, '
            f'{section["modified_count"]} reworded, {section["removed_count"]} removed'
            f'{" · low-confidence extraction, see above" if section["confidence"] == "low" else ""}</p>'
        )
        if section["new_terms"]:
            out.append(f'<p class="mute">New vocabulary: {_e(", ".join(section["new_terms"]))}</p>')
        for kind, title in (("added", "Newly added"), ("modified", "Reworded"), ("removed", "Removed")):
            if section[kind]:
                shown = len(section[kind])
                more = f" (top {shown} of {section[kind + '_count']})" if section[kind + "_count"] > shown else ""
                out.append(f"<p><b>{title}{more}</b></p>" + "".join(_change(c) for c in section[kind]))
    return "".join(out)


def _insiders(ins: Mapping[str, Any]) -> str:
    failed = f', {ins["filings_failed"]} could not be read' if ins["filings_failed"] else ""
    out = [f'<p class="mute">{ins["filings_parsed"]} Form 4 filing(s) in the last {ins["lookback_days"]} days{failed}</p>']
    for c in ins["buy_clusters"]:
        out.append(
            f'<div class="cluster"><b>Open-market buy cluster:</b> {c["insider_count"]} insiders, '
            f'{_num(c["total_shares"])} shares, {_money(c["total_value"])}, {_e(c["start"])} to {_e(c["end"])}'
            f'<br><span class="mute">{_e(", ".join(c["insiders"]))}</span></div>'
        )
    if not ins["transactions"]:
        scope = "the filings that could be read" if ins["filings_failed"] else "the window"
        out.append(f'<p class="mute">No insider transactions in {scope}.</p>')
        return "".join(out)
    rows = []
    for t in ins["transactions"]:
        label, css = _KIND_LABELS.get(t["kind"], (t["kind"], ""))
        role = t["officer_title"] or ("Director" if t["is_director"] else "10% owner" if t["is_ten_percent_owner"] else "")
        price = "–" if t["price"] is None else f"${t['price']:,.2f}"
        rows.append(
            f'<tr><td>{_e(t["transaction_date"])}</td><td class="l">{_e(t["owner_name"])}'
            f'<br><span class="mute">{_e(role)}</span></td>'
            f'<td class="l"><span class="badge {css}">{_e(label)}</span></td><td class="l">{_e(t["security_title"])}</td>'
            f'<td>{_num(t["shares"])}</td><td>{price}</td><td>{_money(t["value"])}</td></tr>'
        )
    out.append(
        '<div class="scroll"><table><thead><tr><th>Date</th><th class="l">Insider</th><th class="l">Type</th>'
        f'<th class="l">Security</th><th>Shares</th><th>Price</th><th>Value</th></tr></thead><tbody>{"".join(rows)}'
        "</tbody></table></div>"
    )
    return "".join(out)


def _eight_ks(rows: list[Mapping[str, Any]]) -> str:
    if not rows:
        return '<p class="mute">No recent 8-K filings.</p>'
    def items(row: Mapping[str, Any]) -> str:
        return "; ".join(i["code"] + " " + i["description"] for i in row["items"]) or "–"

    body = "".join(
        f'<tr><td>{_e(r["filing_date"])}</td><td class="l">{_e(items(r))}</td>'
        f'<td class="l">{_e(r["accession"])}</td></tr>'
        for r in rows
    )
    return (
        '<div class="scroll"><table><thead><tr><th>Filed</th><th class="l">Items</th><th class="l">Accession</th>'
        f"</tr></thead><tbody>{body}</tbody></table></div>"
    )


def _gaps(gaps: list[Mapping[str, str]]) -> str:
    if not gaps:
        return ""
    failed = any(g["severity"] == "failed" for g in gaps)
    title = "Incomplete: some data could not be loaded" if failed else "Check before relying on this"
    items = "".join(f"<li>{_e(g['text'])}</li>" for g in gaps)
    return f'<div class="gaps"><b>{title}</b><ul>{items}</ul></div>'


def _company(c: Mapping[str, Any]) -> str:
    nothing = "Nothing found, but some data is missing (see above)." if c["gaps"] else "Nothing notable."
    signals = "".join(f"<li>{_e(s['text'])}</li>" for s in c["signals"]) or f'<li class="mute">{nothing}</li>'
    notes = ""
    if c["notes"]:
        notes = "<h3>Data notes</h3><ul>" + "".join(f"<li>{_e(n)}</li>" for n in c["notes"]) + "</ul>"
    title = f"{c['ticker']} · {c['name']}" if c["ticker"] else c["name"]
    return (
        f'<section class="company" id="cik{c["cik"]}"><h2>{_e(title)}</h2>'
        f'<p class="mute">CIK {c["cik"]:010d}</p>'
        f"{_gaps(c['gaps'])}"
        f'<h3>What changed</h3><ul class="signals">{signals}</ul>'
        f"<h3>Financial quality</h3>{_financials(c['financials'])}"
        f"<h3>Filing language changes</h3>{_diff(c['filing_diff'])}"
        f"<h3>Insider activity</h3>{_insiders(c['insiders'])}"
        f"<h3>Recent 8-K events</h3>{_eight_ks(c['recent_8k'])}{notes}</section>"
    )


def render_html(dossier: Mapping[str, Any]) -> str:
    companies = dossier["companies"]
    nav = "".join(f'<a href="#cik{c["cik"]}">{_e(c["ticker"] or c["name"])}</a>' for c in companies)
    errors = "".join(f"<li>{_e(e['identifier'])}: {_e(e['error'])}</li>" for e in dossier["errors"])
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>EDGAR catalyst dossier {_e(dossier["as_of"])}</title><style>{_CSS}</style></head><body><main>'
        f'<h1>EDGAR catalyst dossier</h1><p class="sub">As of {_e(dossier["as_of"])} · '
        f"{len(companies)} compan{'y' if len(companies) == 1 else 'ies'}</p><nav>{nav}</nav>"
        + (f"<h3>Could not process</h3><ul>{errors}</ul>" if errors else "")
        + "".join(_company(c) for c in companies)
        + f"<footer>{_e(dossier['disclaimer'])}</footer></main></body></html>\n"
    )


def write_outputs(dossier: Mapping[str, Any], out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"dossier-{dossier['as_of']}"
    json_path, html_path = out / f"{stem}.json", out / f"{stem}.html"
    json_path.write_text(to_json(dossier), encoding="utf-8")
    html_path.write_text(render_html(dossier), encoding="utf-8")
    return json_path, html_path
