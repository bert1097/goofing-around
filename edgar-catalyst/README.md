# edgar-catalyst

Research-only pipeline that turns public SEC EDGAR filings into a daily watchlist dossier
(structured JSON plus one self-contained HTML file). It reads filings and nothing else: there is
no broker integration and no order placement. Every number is extracted deterministically; no
model or sentiment lexicon is involved. Python 3.11+, standard library only.

## Run

```bash
export EDGAR_USER_AGENT="Your Name you@yourdomain.com"   # SEC requires a real contact
python -m edgar_catalyst AAPL MSFT 320193 --out out/
```

Offline, against the bundled synthetic fixtures (no network):

```bash
python -m edgar_catalyst NWRB --offline --fixtures tests/fixtures/edgar --as-of 2025-12-01 --out examples/
```

`--as-of` makes a run point-in-time: only filings and XBRL facts filed on or before that date are
used, so a past date reproduces what was knowable then. Other flags: `--rps` (default 8, refused
above 10), `--cache-dir`, `--lookback-days`, `--cluster-window-days`, `--cluster-min-insiders`.

The exit code is 1 if any company or document could not be loaded. Each company's `gaps` list (a
box at the top of its section in the HTML) says what is missing, old or doubtful.

## What it does

| Module | Job |
| --- | --- |
| `client.py` | Fetches from `data.sec.gov` / `www.sec.gov` only. Validated User-Agent, evenly spaced requests (<= 8/s), retries network errors and busy responses (honouring `Retry-After`), stops all requests once SEC blocks the client, disk cache (filings kept forever, indexes and facts for 6h), fixture/offline mode. |
| `sections.py` | HTML to text; extracts Item 1A (Risk Factors) and MD&A (Item 7 in a 10-K, Part I Item 2 in a 10-Q), skipping the table of contents and page headers. Lists any reason to doubt the result. |
| `textdiff.py` | Compares the latest 10-Q/10-K with the previous filing of the same form: added, removed and reworded paragraphs, changed figures, new vocabulary. |
| `form4.py` | Parses Form 4 XML; separates open-market buys/sales from 10b5-1 plan trades (checkbox, footnote or remarks, decided per trade), sell-to-cover sales, private and offering trades, option exercises, tax withholding, grants and gifts; applies 4/A corrections; finds multi-insider open-market buy clusters. |
| `financials.py` | From XBRL `companyfacts`: revenue growth, gross/operating margin and trend, free cash flow (quarter and trailing twelve months), diluted share change, net debt. Figures are only combined when they are on the same reporting basis. |
| `pipeline.py`, `dossier.py` | Assemble and render the JSON and HTML. |

### Novelty score

Each changed paragraph scores 0..1: half from how unlike it is to its closest paragraph in the
prior filing, half from the share of its content words that appear nowhere in the prior section.
Alarming boilerplate that was already there scores zero; a calm paragraph on a new subject scores
high. A paragraph where only a figure moved scores low but lists the change (`38% -> 46%`).

### Known limits

- US-GAAP filers only (no IFRS / 20-F). Net debt excludes operating leases; finance leases are
  included when the company reports them in one figure with its debt.
- Only the `recent` block of the submissions index is read (about the last 1,000 filings).
- Owners who file together count as one insider. A trade reported by related filers separately is
  merged only when the trade and the resulting holding match exactly.
- Off-market and sell-to-cover trades are recognised from footnote wording; a trade without a
  footnote counts as an open-market trade.
- When a company recasts old periods (a spin-off, say), affected quarters show as unknown.
- Net debt is unknown, not zero, when no long-term debt tag is found, and is skipped for banks.
- Section extraction depends on headings. Doubtful extractions are marked low confidence, and
  sections that cannot be found are reported as missing.

## Test

```bash
pip install pytest mypy
python -m pytest
python -m mypy
```

Tests block sockets and run entirely on `tests/fixtures/edgar/`, a fictional company laid out in
the real EDGAR formats. `tests/fixtures/build_fixtures.py` regenerates it.
