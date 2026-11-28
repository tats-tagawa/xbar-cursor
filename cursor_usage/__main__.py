"""CLI: print xbar output, JSON, HTML report, or auth doctor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .aggregate import UsageReport, fetch_usage_report
from .auth import (
    doctor_report,
    ensure_fresh_session,
    load_auth_session,
    refresh_access_token,
)
from .client import CursorAPIError, CursorClient
from .demo import demo_report
from .render import render_xbar, write_html_report


def load_report(*, force_demo: bool = False) -> UsageReport:
    if force_demo:
        return demo_report()

    session = load_auth_session()
    if session is None:
        report = demo_report()
        report.error = (
            "No Cursor session found. Showing sample data. "
            "Open Cursor desktop while signed in, or run: python3 -m cursor_usage --doctor"
        )
        return report

    session = ensure_fresh_session(session)
    try:
        return fetch_usage_report(CursorClient(session.access_token), email=session.email)
    except CursorAPIError as exc:
        if exc.auth and session.refresh_token:
            new_token = refresh_access_token(session.refresh_token)
            if new_token:
                try:
                    return fetch_usage_report(
                        CursorClient(new_token),
                        email=session.email,
                    )
                except CursorAPIError as retry_exc:
                    exc = retry_exc

        report = demo_report()
        report.source = "demo"
        report.error = (
            f"{exc} (auth source: {session.source}). "
            "Try signing out/in of Cursor desktop, then: python3 -m cursor_usage --doctor"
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
