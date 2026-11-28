"""CLI: print xbar output, JSON, or write an HTML report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .aggregate import UsageReport, fetch_usage_report
from .auth import find_state_db, read_access_token, read_cached_email
from .client import CursorAPIError, CursorClient
from .demo import demo_report
from .render import render_xbar, write_html_report


def load_report(*, force_demo: bool = False) -> UsageReport:
    if force_demo:
        return demo_report()

    token = read_access_token()
    if not token:
        report = demo_report()
        report.error = (
            "No Cursor session found. Showing sample data. "
            f"Looked for state.vscdb near {find_state_db() or '~/Library/Application Support/Cursor'}."
        )
        return report

    email = read_cached_email()
    client = CursorClient(token)
    try:
        return fetch_usage_report(client, email=email)
    except CursorAPIError as exc:
        report = demo_report()
        report.source = "demo"
        report.error = str(exc)
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cursor usage for xbar")
    parser.add_argument(
        "--format",
        choices=("xbar", "json", "html"),
        default="xbar",
        help="Output format (default: xbar)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Force sample data instead of live Cursor session",
    )
    parser.add_argument(
        "--html-out",
        type=Path,
        default=Path("preview/index.html"),
        help="Path for --format html (default: preview/index.html)",
    )
    args = parser.parse_args(argv)

    report = load_report(force_demo=args.demo)

    if args.format == "json":
        json.dump(report.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    if args.format == "html":
        path = write_html_report(report, args.html_out)
        print(path)
        return 0

    print(render_xbar(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
