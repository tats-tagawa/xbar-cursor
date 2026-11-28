"""Render UsageReport as xbar menu text and optional HTML report."""

from __future__ import annotations

import json
from pathlib import Path

from .aggregate import UsageReport
from .charts import (
    model_bars_chart,
    pool_share_chart,
    sparkline,
    stacked_daily_chart,
    usage_gauge_chart,
)
from .models import short_model_name


def _fmt_tokens(n: int) -> str:
    abs_n = abs(n)
    if abs_n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if abs_n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if abs_n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _fmt_usd_cents(cents: float) -> str:
    return f"${cents / 100:.2f}"


def _pct_color(pct: float) -> str:
    if pct >= 90:
        return "red"
    if pct >= 70:
        return "orange"
    return "green"


def _escape_param(value: str) -> str:
    return value.replace("\n", " ").replace("|", "\\|")


def render_xbar(report: UsageReport, *, plugin_path: str | None = None) -> str:
    _ = plugin_path  # reserved for future shell refresh actions
    lines: list[str] = []
    color = _pct_color(max(report.cursor_percent, report.other_percent, report.total_percent))
    title = (
        f"◆ C:{report.cursor_percent:.0f}% O:{report.other_percent:.0f}%"
    )
    if report.days_remaining is not None:
        title += f" {report.days_remaining}d"
    if report.source == "demo":
        title = "◆ demo " + title[2:]
    lines.append(f"{title} | color={color}")
    lines.append("---")

    if report.error:
        lines.append(f"Error: {report.error} | color=red")
        lines.append("Sign in to Cursor, then Refresh | refresh=true")
        lines.append("---")

    plan = report.plan_name or "Cursor plan"
    account = report.email or "local session"
    lines.append(f"{plan} · {account} | size=12")
    if report.billing_cycle_start and report.billing_cycle_end:
        start = report.billing_cycle_start[:10]
        end = report.billing_cycle_end[:10]
        lines.append(f"Cycle {start} → {end} | size=11")
    if report.days_remaining is not None:
        lines.append(f"Resets in {report.days_remaining} day(s) | size=11")
    lines.append("---")

    lines.append("Usage % this cycle | size=12")
    lines.append(
        f"Cursor Models  {report.cursor_percent:5.1f}%  {_bar(report.cursor_percent)}"
        f" | font=Menlo size=11 color={_pct_color(report.cursor_percent)}"
    )
    lines.append(
        f"Other Models   {report.other_percent:5.1f}%  {_bar(report.other_percent)}"
        f" | font=Menlo size=11 color={_pct_color(report.other_percent)}"
    )
    lines.append(
        f"Total          {report.total_percent:5.1f}%  {_bar(report.total_percent)}"
        f" | font=Menlo size=11 color={_pct_color(report.total_percent)}"
    )

    if report.plan_limit_cents > 0:
        used = report.plan_used_cents
        limit = report.plan_limit_cents
        lines.append(
            f"Plan spend {_fmt_usd_cents(used)} / {_fmt_usd_cents(limit)} | size=11"
        )

    lines.append("---")
    lines.append(
        f"Tokens · Cursor {_fmt_tokens(report.cursor_tokens)} · "
        f"Other {_fmt_tokens(report.other_tokens)} · "
        f"All {_fmt_tokens(report.total_tokens)} | size=11"
    )
    if report.total_cents:
        lines.append(f"Est. model cost {_fmt_usd_cents(report.total_cents)} | size=11")

    # Charts
    gauge = usage_gauge_chart(report.cursor_percent, report.other_percent, report.total_percent)
    share = pool_share_chart(report.cursor_tokens, report.other_tokens)
    lines.append(f"| image={gauge}")
    lines.append(f"| image={share}")

    if report.days:
        daily = stacked_daily_chart(
            [d.date for d in report.days],
            [d.cursor_tokens for d in report.days],
            [d.other_tokens for d in report.days],
        )
        lines.append(f"| image={daily}")
        spark = sparkline(d.total_tokens for d in report.days)
        lines.append(f"Daily sparkline {spark} | font=Menlo size=11")

    if report.models:
        top = report.models[:6]
        model_chart = model_bars_chart(
            [short_model_name(m.name, 18) for m in top],
            [m.total_tokens for m in top],
        )
        lines.append(f"| image={model_chart}")

    lines.append("---")
    lines.append("Models this cycle | size=12")
    lines.append(
        "Model                          Pool     Tokens    Share   Cost | font=Menlo size=10"
    )
    for model in report.models[:12]:
        row = (
            f"{short_model_name(model.name, 28):<28} "
            f"{('Cursor' if model.pool.startswith('Cursor') else 'Other'):<8} "
            f"{_fmt_tokens(model.total_tokens):>7} "
            f"{model.token_share:5.1f}% "
            f"{_fmt_usd_cents(model.total_cents):>7}"
        )
        lines.append(f"{row} | font=Menlo size=10")
    if len(report.models) > 12:
        lines.append(f"… and {len(report.models) - 12} more models | size=10")

    lines.append("---")
    lines.append("Daily breakdown | size=12")
    lines.append(
        "Date        Cursor    Other     Total     Cost | font=Menlo size=10"
    )
    for day in report.days:
        row = (
            f"{day.date}  "
            f"{_fmt_tokens(day.cursor_tokens):>7}  "
            f"{_fmt_tokens(day.other_tokens):>7}  "
            f"{_fmt_tokens(day.total_tokens):>7}  "
            f"{_fmt_usd_cents(day.total_cents):>7}"
        )
        lines.append(f"{row} | font=Menlo size=10")
        if day.total_tokens and day.models:
            top_day = sorted(day.models.items(), key=lambda item: -item[1])[:4]
            detail = ", ".join(
                f"{short_model_name(name, 16)} {_fmt_tokens(tokens)}"
                for name, tokens in top_day
                if tokens
            )
            if detail:
                lines.append(f"--{detail} | font=Menlo size=10")

    lines.append("---")
    lines.append("Open Cursor Usage dashboard | href=https://cursor.com/dashboard?tab=usage")
    lines.append("Refresh now | refresh=true")
    lines.append("Auto-refresh: every 5 minutes | size=11")

    if report.source == "demo":
        msg = report.error or "Showing sample data"
        lines.append(f"{msg} | color=orange size=11 length=80")
    lines.append(f"Fetched {report.fetched_at} · source={report.source} | size=10")
    lines.append("cursor-usage xbar plugin | href=https://github.com/tats-tagawa/xbar-cursor size=10")
    return "\n".join(lines)


def _bar(pct: float, width: int = 10) -> str:
    filled = int(round(min(100.0, max(0.0, pct)) / 100 * width))
    return "█" * filled + "░" * (width - filled)


def write_html_report(report: UsageReport, path: Path) -> Path:
    """Write a standalone HTML dashboard for richer charts/tables."""
    payload = report.to_dict()
    data_json = json.dumps(payload)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Cursor Usage</title>
  <style>
    :root {{
      --bg: #0f141b;
      --panel: #171d27;
      --ink: #e8eef7;
      --muted: #8b97a8;
      --cursor: #58a6ff;
      --other: #7ee787;
      --accent: #ffb347;
      --line: #2a3342;
      --danger: #ff6b6b;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
      background:
        radial-gradient(1000px 500px at 10% -10%, #1b2a44 0%, transparent 55%),
        radial-gradient(800px 400px at 100% 0%, #24331f 0%, transparent 50%),
        var(--bg);
      color: var(--ink);
      min-height: 100vh;
    }}
    main {{
      max-width: 1100px;
      margin: 0 auto;
      padding: 32px 20px 64px;
    }}
    h1 {{
      font-family: "IBM Plex Serif", Georgia, serif;
      font-weight: 600;
      font-size: clamp(2rem, 4vw, 2.8rem);
      margin: 0 0 8px;
      letter-spacing: -0.02em;
    }}
    .sub {{ color: var(--muted); margin-bottom: 28px; }}
    .badge {{
      display: inline-block;
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      color: var(--muted);
      margin-right: 8px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }}
    @media (max-width: 800px) {{
      .grid {{ grid-template-columns: 1fr; }}
    }}
    .stat {{
      background: color-mix(in srgb, var(--panel) 92%, black);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 16px 18px;
    }}
    .stat .label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; }}
    .stat .value {{ font-size: 2rem; font-weight: 600; margin-top: 6px; }}
    .stat .hint {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    section {{
      background: color-mix(in srgb, var(--panel) 92%, black);
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 18px;
      margin-bottom: 16px;
    }}
    section h2 {{
      margin: 0 0 14px;
      font-size: 1.05rem;
      font-weight: 600;
    }}
    canvas {{ width: 100%; height: auto; display: block; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-variant-numeric: tabular-nums;
      font-size: 14px;
    }}
    th, td {{
      text-align: left;
      padding: 10px 8px;
      border-bottom: 1px solid var(--line);
    }}
    th {{ color: var(--muted); font-weight: 500; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; }}
    .bar {{
      height: 8px;
      border-radius: 999px;
      background: var(--line);
      overflow: hidden;
      margin-top: 8px;
    }}
    .bar > span {{ display: block; height: 100%; }}
    .cursor {{ color: var(--cursor); }}
    .other {{ color: var(--other); }}
    .foot {{ color: var(--muted); font-size: 12px; margin-top: 20px; }}
  </style>
</head>
<body>
  <main>
    <div class="badge" id="sourceBadge">loading</div>
    <div class="badge" id="planBadge"></div>
    <h1>Cursor usage</h1>
    <p class="sub" id="cycleLine">Billing cycle</p>

    <div class="grid">
      <div class="stat">
        <div class="label">Cursor Models</div>
        <div class="value cursor" id="cursorPct">—</div>
        <div class="hint" id="cursorTokens"></div>
        <div class="bar"><span id="cursorBar" style="width:0%;background:var(--cursor)"></span></div>
      </div>
      <div class="stat">
        <div class="label">Other Models</div>
        <div class="value other" id="otherPct">—</div>
        <div class="hint" id="otherTokens"></div>
        <div class="bar"><span id="otherBar" style="width:0%;background:var(--other)"></span></div>
      </div>
      <div class="stat">
        <div class="label">Total usage</div>
        <div class="value" id="totalPct">—</div>
        <div class="hint" id="daysLeft"></div>
        <div class="bar"><span id="totalBar" style="width:0%;background:var(--accent)"></span></div>
      </div>
    </div>

    <section>
      <h2>Daily tokens</h2>
      <canvas id="dailyChart" width="1000" height="280"></canvas>
    </section>

    <section>
      <h2>Models this cycle</h2>
      <table>
        <thead>
          <tr>
            <th>Model</th><th>Pool</th><th>Tokens</th><th>Share</th><th>Est. cost</th>
          </tr>
        </thead>
        <tbody id="modelBody"></tbody>
      </table>
    </section>

    <section>
      <h2>Daily breakdown</h2>
      <table>
        <thead>
          <tr>
            <th>Date</th><th>Cursor</th><th>Other</th><th>Total</th><th>Est. cost</th>
          </tr>
        </thead>
        <tbody id="dayBody"></tbody>
      </table>
    </section>

    <p class="foot" id="foot"></p>
  </main>
  <script>
    const data = {data_json};

    const fmtTokens = (n) => {{
      const a = Math.abs(n);
      if (a >= 1e9) return (n/1e9).toFixed(2) + "B";
      if (a >= 1e6) return (n/1e6).toFixed(2) + "M";
      if (a >= 1e3) return (n/1e3).toFixed(1) + "K";
      return String(n);
    }};
    const fmtUsd = (cents) => "$" + (cents/100).toFixed(2);

    document.getElementById("sourceBadge").textContent = data.source === "demo" ? "Sample data" : "Live Cursor session";
    document.getElementById("planBadge").textContent = (data.plan_name || "Plan") + (data.email ? " · " + data.email : "");
    document.getElementById("cycleLine").textContent =
      (data.billing_cycle_start || "?").slice(0,10) + " → " + (data.billing_cycle_end || "?").slice(0,10);
    document.getElementById("cursorPct").textContent = data.cursor_percent.toFixed(1) + "%";
    document.getElementById("otherPct").textContent = data.other_percent.toFixed(1) + "%";
    document.getElementById("totalPct").textContent = data.total_percent.toFixed(1) + "%";
    document.getElementById("cursorTokens").textContent = fmtTokens(data.cursor_tokens) + " tokens";
    document.getElementById("otherTokens").textContent = fmtTokens(data.other_tokens) + " tokens";
    document.getElementById("daysLeft").textContent =
      data.days_remaining == null ? "" : data.days_remaining + " days until reset";
    document.getElementById("cursorBar").style.width = Math.min(100, data.cursor_percent) + "%";
    document.getElementById("otherBar").style.width = Math.min(100, data.other_percent) + "%";
    document.getElementById("totalBar").style.width = Math.min(100, data.total_percent) + "%";

    const modelBody = document.getElementById("modelBody");
    for (const m of data.models) {{
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${{m.name}}</td><td>${{m.pool}}</td><td>${{fmtTokens(m.total_tokens)}}</td><td>${{m.token_share.toFixed(1)}}%</td><td>${{fmtUsd(m.total_cents)}}</td>`;
      modelBody.appendChild(tr);
    }}

    const dayBody = document.getElementById("dayBody");
    for (const d of data.days) {{
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${{d.date}}</td><td>${{fmtTokens(d.cursor_tokens)}}</td><td>${{fmtTokens(d.other_tokens)}}</td><td>${{fmtTokens(d.total_tokens)}}</td><td>${{fmtUsd(d.total_cents)}}</td>`;
      dayBody.appendChild(tr);
    }}

    document.getElementById("foot").textContent =
      "Fetched " + data.fetched_at + " · totals are from Cursor dashboard aggregations";

    const canvas = document.getElementById("dailyChart");
    const ctx = canvas.getContext("2d");
    const w = canvas.width, h = canvas.height;
    const pad = {{ l: 48, r: 20, t: 20, b: 36 }};
    const days = data.days;
    const peak = Math.max(1, ...days.map(d => d.total_tokens));
    ctx.fillStyle = "#10161f";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#2a3342";
    ctx.beginPath();
    for (let i = 0; i <= 4; i++) {{
      const y = pad.t + ((h - pad.t - pad.b) * i) / 4;
      ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y);
    }}
    ctx.stroke();
    const n = Math.max(1, days.length);
    const gap = 6;
    const barW = Math.max(4, ((w - pad.l - pad.r) - gap * (n + 1)) / n);
    days.forEach((d, i) => {{
      const x = pad.l + gap + i * (barW + gap);
      const otherH = (h - pad.t - pad.b) * (d.other_tokens / peak);
      const cursorH = (h - pad.t - pad.b) * (d.cursor_tokens / peak);
      let y = h - pad.b;
      ctx.fillStyle = "#7ee787";
      ctx.fillRect(x, y - otherH, barW, otherH);
      y -= otherH;
      ctx.fillStyle = "#58a6ff";
      ctx.fillRect(x, y - cursorH, barW, cursorH);
    }});
    ctx.fillStyle = "#8b97a8";
    ctx.font = "12px sans-serif";
    if (days.length) {{
      ctx.fillText(days[0].date.slice(5), pad.l, h - 12);
      ctx.fillText(days[days.length-1].date.slice(5), w - pad.r - 40, h - 12);
    }}
    ctx.fillStyle = "#58a6ff"; ctx.fillRect(pad.l, 8, 10, 10);
    ctx.fillStyle = "#8b97a8"; ctx.fillText("Cursor", pad.l + 16, 17);
    ctx.fillStyle = "#7ee787"; ctx.fillRect(pad.l + 80, 8, 10, 10);
    ctx.fillStyle = "#8b97a8"; ctx.fillText("Other", pad.l + 96, 17);
  </script>
</body>
</html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc, encoding="utf-8")
    return path
