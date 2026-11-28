"""CLI: print xbar output, JSON, HTML report, or auth doctor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .aggregate import UsageReport, fetch_usage_report
from .auth import doctor_report, resolve_working_session
from .client import CursorAPIError, CursorClient
from .demo import demo_report
from .render import render_xbar, write_html_report


def load_report(*, force_demo: bool = False) -> UsageReport:
    if force_demo:
        return demo_report()

    session, _notes = resolve_working_session()
    if session is None:
        report = demo_report()
        report.error = (
            "Cursor session found but usage API rejected it. Showing sample data. "
            "Run: python3 -m cursor_usage --doctor"
        )
        return report

    # Source looks like "state.vscdb:...(ide)" — extract client type if present.
    client_type = "ide"
    if session.source.endswith("(cli)"):
        client_type = "cli"

    try:
        return fetch_usage_report(
            CursorClient(session.access_token, client_type=client_type),
            email=session.email,
        )
    except CursorAPIError as exc:
        report = demo_report()
        report.source = "demo"
        report.error = (
            f"{exc} (auth source: {session.source}). "
            "Run: python3 -m cursor_usage --doctor"
        )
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
        "--doctor",
        action="store_true",
        help="Print auth diagnostics without revealing tokens",
    )
    parser.add_argument(
        "--html-out",
        type=Path,
        default=Path("preview/index.html"),
        help="Path for --format html (default: preview/index.html)",
    )
    args = parser.parse_args(argv)

    if args.doctor:
        print("\n".join(doctor_report()))
        return 0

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
