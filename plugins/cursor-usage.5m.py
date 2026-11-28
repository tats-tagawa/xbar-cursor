#!/usr/bin/env python3
# <xbar.title>Cursor Usage</xbar.title>
# <xbar.version>v1.1.0</xbar.version>
# <xbar.author>Cursor Agent</xbar.author>
# <xbar.author.github>tats-tagawa</xbar.author.github>
# <xbar.desc>Shows Cursor billing-cycle usage every 5 minutes: Cursor Models vs Other Models, tokens, usage %, daily breakdown, charts and tables. Refresh interval is set by the .5m. filename.</xbar.desc>
# <xbar.dependencies>python3</xbar.dependencies>
# <xbar.abouturl>https://github.com/tats-tagawa/xbar-cursor</xbar.abouturl>
# <xbar.image></xbar.image>
"""xbar plugin entry point for Cursor usage."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if (HERE.parent / "cursor_usage").is_dir() else HERE
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cursor_usage.__main__ import load_report  # noqa: E402
from cursor_usage.render import render_xbar  # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    if "--doctor" in args:
        from cursor_usage.auth import doctor_report

        print("\n".join(doctor_report()))
        return 0

    force_demo = "--demo" in args
    report = load_report(force_demo=force_demo)
    print(render_xbar(report, plugin_path=str(Path(__file__).resolve())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
