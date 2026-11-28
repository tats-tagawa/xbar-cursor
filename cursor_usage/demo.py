"""Sample usage report for offline / Linux preview without Cursor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .aggregate import DayRow, ModelRow, UsageReport


def demo_report() -> UsageReport:
    now = datetime.now().astimezone()
    start = (now - timedelta(days=12)).replace(hour=8, minute=0, second=0, microsecond=0)
    end = (start + timedelta(days=30)).replace(tzinfo=start.tzinfo)

    models = [
        ModelRow("composer-2", "Cursor Models", 820_000, 210_000, 95_000, 1_400_000, 2_525_000, 1840.0, 31.2),
        ModelRow("claude-4.6-sonnet-medium-thinking", "Other Models", 640_000, 380_000, 120_000, 980_000, 2_120_000, 4120.5, 26.2),
        ModelRow("gpt-5.2", "Other Models", 410_000, 190_000, 40_000, 520_000, 1_160_000, 2750.0, 14.3),
        ModelRow("grok-code", "Cursor Models", 300_000, 95_000, 20_000, 410_000, 825_000, 620.0, 10.2),
        ModelRow("claude-4.6-opus-high-thinking", "Other Models", 180_000, 240_000, 55_000, 260_000, 735_000, 3980.0, 9.1),
        ModelRow("auto", "Cursor Models", 150_000, 40_000, 10_000, 220_000, 420_000, 210.0, 5.2),
        ModelRow("gemini-3-pro", "Other Models", 90_000, 55_000, 12_000, 140_000, 297_000, 880.0, 3.8),
    ]

    day_pattern = [
        (42_000, 88_000, 310.0),
        (55_000, 120_000, 420.0),
        (38_000, 70_000, 250.0),
        (0, 0, 0.0),
        (61_000, 150_000, 510.0),
        (74_000, 190_000, 680.0),
        (49_000, 110_000, 390.0),
        (58_000, 140_000, 470.0),
        (80_000, 210_000, 760.0),
        (66_000, 175_000, 620.0),
        (52_000, 130_000, 450.0),
        (71_000, 198_000, 710.0),
        (44_000, 95_000, 340.0),
    ]

    days: list[DayRow] = []
    for offset, (cursor, other, cents) in enumerate(day_pattern):
        day = (start.date() + timedelta(days=offset)).isoformat()
        days.append(
            DayRow(
                date=day,
                cursor_tokens=cursor,
                other_tokens=other,
                total_tokens=cursor + other,
                total_cents=cents,
                models={
                    "composer-2": int(cursor * 0.55),
                    "claude-4.6-sonnet-medium-thinking": int(other * 0.45),
                    "gpt-5.2": int(other * 0.25),
                },
            )
        )

    cursor_tokens = sum(row.total_tokens for row in models if row.pool == "Cursor Models")
    other_tokens = sum(row.total_tokens for row in models if row.pool == "Other Models")

    return UsageReport(
        source="demo",
        email="demo@example.com",
        plan_name="Pro+",
        billing_cycle_start=start.astimezone(timezone.utc).isoformat(),
        billing_cycle_end=end.astimezone(timezone.utc).isoformat(),
        days_remaining=max(0, (end.date() - now.date()).days),
        cursor_percent=34.0,
        other_percent=72.0,
        total_percent=58.0,
        plan_used_cents=11600.0,
        plan_limit_cents=20000.0,
        plan_included_cents=9800.0,
        plan_bonus_cents=1800.0,
        models=models,
        days=days,
        cursor_tokens=cursor_tokens,
        other_tokens=other_tokens,
        total_tokens=cursor_tokens + other_tokens,
        total_cents=sum(row.total_cents for row in models),
        fetched_at=now.isoformat(timespec="seconds"),
    )
