"""Command line: build a watchlist dossier (JSON + single-file HTML)."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Sequence

from .client import DEFAULT_RPS, USER_AGENT_ENV, EdgarClient
from .dossier import write_outputs
from .pipeline import PipelineConfig, build_watchlist_dossier


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="edgar-catalyst", description=__doc__)
    p.add_argument("companies", nargs="+", help="tickers or CIK numbers")
    p.add_argument("--out", type=Path, default=Path("out"), help="output directory")
    p.add_argument("--as-of", type=date.fromisoformat, default=None, help="point-in-time date (default: today)")
    p.add_argument("--user-agent", default=None, help=f"'Name email' for SEC (or ${USER_AGENT_ENV})")
    p.add_argument("--cache-dir", type=Path, default=Path(".edgar-cache"))
    p.add_argument("--fixtures", type=Path, default=None, help="directory of pre-saved EDGAR documents")
    p.add_argument("--offline", action="store_true", help="never touch the network")
    p.add_argument("--rps", type=float, default=DEFAULT_RPS, help="max requests per second (<= 10)")
    p.add_argument("--lookback-days", type=int, default=180, help="Form 4 lookback window")
    p.add_argument("--cluster-window-days", type=int, default=30)
    p.add_argument("--cluster-min-insiders", type=int, default=2)
    args = p.parse_args(argv)

    try:
        client = EdgarClient(
            args.user_agent,
            cache_dir=args.cache_dir,
            fixture_dir=args.fixtures,
            offline=args.offline,
            max_requests_per_second=args.rps,
        )
    except ValueError as exc:
        p.error(str(exc))
    config = PipelineConfig(
        form4_lookback_days=args.lookback_days,
        cluster_window_days=args.cluster_window_days,
        cluster_min_insiders=args.cluster_min_insiders,
    )
    dossier = build_watchlist_dossier(client, args.companies, args.as_of or date.today(), config)
    json_path, html_path = write_outputs(dossier, args.out)
    print(f"Wrote {json_path} and {html_path}")
    for err in dossier["errors"]:
        print(f"error: {err['identifier']}: {err['error']}", file=sys.stderr)
    for company in dossier["companies"]:
        for gap in company["gaps"]:
            print(f"{gap['severity']}: {company['ticker'] or company['cik']}: {gap['text']}", file=sys.stderr)
    return 0 if dossier["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
