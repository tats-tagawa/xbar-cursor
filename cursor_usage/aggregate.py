"""Fetch and shape Cursor usage into cycle / model / daily summaries."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from .client import CursorClient
from .models import is_cursor_model, pool_label


def _num(value: Any) -> float:
    if value is None or value is False:
        return 0.0
    if isinstance(value, bool):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _int(value: Any) -> int:
    return int(round(_num(value)))


def parse_cycle_bound(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        millis = float(value)
        if millis < 100_000_000_000:
            millis *= 1000
        try:
            return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return parse_cycle_bound(int(text))
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text)
    except ValueError:
        return None


@dataclass
class TokenBucket:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    total_cents: float = 0.0

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_write_tokens
            + self.cache_read_tokens
        )

    def add_row(self, row: dict[str, Any]) -> None:
        self.input_tokens += _int(row.get("inputTokens"))
        self.output_tokens += _int(row.get("outputTokens"))
        self.cache_write_tokens += _int(row.get("cacheWriteTokens"))
        self.cache_read_tokens += _int(row.get("cacheReadTokens"))
        self.total_cents += _num(row.get("totalCents"))


@dataclass
class ModelRow:
    name: str
    pool: str
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int
    total_tokens: int
    total_cents: float
    token_share: float


@dataclass
class DayRow:
    date: str
    cursor_tokens: int
    other_tokens: int
    total_tokens: int
    total_cents: float
    models: dict[str, int] = field(default_factory=dict)


@dataclass
class UsageReport:
    source: str
    email: str | None
    plan_name: str | None
    billing_cycle_start: str | None
    billing_cycle_end: str | None
    days_remaining: int | None
    cursor_percent: float
    other_percent: float
    total_percent: float
    plan_used_cents: float
    plan_limit_cents: float
    plan_included_cents: float
    plan_bonus_cents: float
    models: list[ModelRow]
    days: list[DayRow]
    cursor_tokens: int
    other_tokens: int
    total_tokens: int
    total_cents: float
    fetched_at: str
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        return payload


def _bucket_from_rows(rows: list[dict[str, Any]]) -> dict[str, TokenBucket]:
    buckets: dict[str, TokenBucket] = {}
    for row in rows:
        name = str(row.get("modelIntent") or row.get("model") or "unknown").strip() or "unknown"
        bucket = buckets.setdefault(name, TokenBucket())
        bucket.add_row(row)
    return buckets


def day_windows(start: date, end: date) -> list[tuple[str, int, int]]:
    """Inclusive local-date windows as (iso-date, start_ms, end_ms)."""
    if end < start:
        start, end = end, start
    windows: list[tuple[str, int, int]] = []
    day = start
    while day <= end:
        local_start = datetime.combine(day, time.min).astimezone()
        local_end = datetime.combine(day + timedelta(days=1), time.min).astimezone()
        windows.append(
            (
                day.isoformat(),
                int(local_start.timestamp() * 1000),
                int(local_end.timestamp() * 1000) - 1,
            )
        )
        day += timedelta(days=1)
    return windows


def _build_model_rows(buckets: dict[str, TokenBucket]) -> list[ModelRow]:
    total = sum(bucket.total_tokens for bucket in buckets.values()) or 1
    rows: list[ModelRow] = []
    for name, bucket in buckets.items():
        rows.append(
            ModelRow(
                name=name,
                pool=pool_label(name),
                input_tokens=bucket.input_tokens,
                output_tokens=bucket.output_tokens,
                cache_write_tokens=bucket.cache_write_tokens,
                cache_read_tokens=bucket.cache_read_tokens,
                total_tokens=bucket.total_tokens,
                total_cents=bucket.total_cents,
                token_share=100.0 * bucket.total_tokens / total,
            )
        )
    rows.sort(key=lambda row: (-row.total_tokens, row.name.lower()))
    return rows


def _build_day_rows(
    client: CursorClient,
    windows: list[tuple[str, int, int]],
) -> list[DayRow]:
    results: dict[str, DayRow] = {}

    def fetch(window: tuple[str, int, int]) -> DayRow:
        day, start_ms, end_ms = window
        rows = client.aggregated_usage(start_ms, end_ms)
        cursor_tokens = 0
        other_tokens = 0
        cents = 0.0
        models: dict[str, int] = {}
        for row in rows:
            name = str(row.get("modelIntent") or "unknown").strip() or "unknown"
            bucket = TokenBucket()
            bucket.add_row(row)
            models[name] = models.get(name, 0) + bucket.total_tokens
            cents += bucket.total_cents
            if is_cursor_model(name):
                cursor_tokens += bucket.total_tokens
            else:
                other_tokens += bucket.total_tokens
        return DayRow(
            date=day,
            cursor_tokens=cursor_tokens,
            other_tokens=other_tokens,
            total_tokens=cursor_tokens + other_tokens,
            total_cents=cents,
            models=models,
        )

    workers = min(6, max(1, len(windows)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch, window): window[0] for window in windows}
        for future in as_completed(futures):
            day_row = future.result()
            results[day_row.date] = day_row

    return [results[day] for day, _, _ in windows if day in results]


def fetch_usage_report(
    client: CursorClient,
    *,
    email: str | None = None,
    max_daily_days: int = 31,
) -> UsageReport:
    period = client.current_period_usage()
    plan_payload = client.plan_info()
    plan_info = plan_payload.get("planInfo") if isinstance(plan_payload, dict) else None
    if not isinstance(plan_info, dict):
        plan_info = {}

    plan = period.get("planUsage") if isinstance(period.get("planUsage"), dict) else {}
    start_dt = parse_cycle_bound(period.get("billingCycleStart"))
    end_dt = parse_cycle_bound(period.get("billingCycleEnd"))

    now = datetime.now(timezone.utc)
    days_remaining = None
    if end_dt is not None:
        days_remaining = max(0, (end_dt.astimezone(timezone.utc) - now).days)

    local_today = datetime.now().astimezone().date()
    if start_dt is not None:
        cycle_start = start_dt.astimezone().date()
    else:
        cycle_start = local_today.replace(day=1)
    if end_dt is not None:
        cycle_end = min(local_today, (end_dt.astimezone() - timedelta(seconds=1)).date())
    else:
        cycle_end = local_today

    # Cap daily fan-out so a long cycle does not hammer the API.
    if (cycle_end - cycle_start).days + 1 > max_daily_days:
        cycle_start = cycle_end - timedelta(days=max_daily_days - 1)

    windows = day_windows(cycle_start, cycle_end)
    cycle_start_ms = windows[0][1] if windows else int(now.timestamp() * 1000)
    cycle_end_ms = windows[-1][2] if windows else cycle_start_ms

    cycle_rows = client.aggregated_usage(cycle_start_ms, cycle_end_ms)
    model_buckets = _bucket_from_rows(cycle_rows)
    model_rows = _build_model_rows(model_buckets)
    day_rows = _build_day_rows(client, windows) if windows else []

    cursor_tokens = sum(row.total_tokens for row in model_rows if row.pool == "Cursor Models")
    other_tokens = sum(row.total_tokens for row in model_rows if row.pool == "Other Models")
    total_tokens = cursor_tokens + other_tokens
    total_cents = sum(row.total_cents for row in model_rows)

    return UsageReport(
        source="live",
        email=email,
        plan_name=str(plan_info.get("planName") or "") or None,
        billing_cycle_start=start_dt.isoformat() if start_dt else None,
        billing_cycle_end=end_dt.isoformat() if end_dt else None,
        days_remaining=days_remaining,
        cursor_percent=_num(plan.get("autoPercentUsed")),
        other_percent=_num(plan.get("apiPercentUsed")),
        total_percent=_num(plan.get("totalPercentUsed")),
        plan_used_cents=_num(plan.get("totalSpend") or plan.get("includedSpend")),
        plan_limit_cents=_num(plan.get("limit")),
        plan_included_cents=_num(plan.get("includedSpend")),
        plan_bonus_cents=_num(plan.get("bonusSpend")),
        models=model_rows,
        days=day_rows,
        cursor_tokens=cursor_tokens,
        other_tokens=other_tokens,
        total_tokens=total_tokens,
        total_cents=total_cents,
        fetched_at=datetime.now().astimezone().isoformat(timespec="seconds"),
    )
