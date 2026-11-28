# Cursor Usage for xbar

macOS [xbar](https://xbarapp.com) plugin that reads your local Cursor session and shows **billing-cycle usage** in the menu bar: Cursor Models vs Other Models, tokens, usage %, daily breakdown, plus charts and tables.

## Menu bar

```
◆ C:34% O:72% 18d
```

- **C** — Cursor Models usage % (`autoPercentUsed`)
- **O** — Other Models usage % (`apiPercentUsed`)
- **d** — days until the billing cycle resets

Click the item for gauges, token-share and daily charts, per-model and per-day tables.

## Requirements

- macOS with [xbar](https://xbarapp.com) installed
- Python 3.9+ (stdlib only — no pip packages)
- Cursor IDE signed in on this Mac

## Install

```bash
git clone <this-repo>
cd <this-repo>
./scripts/install.sh
```

Then in xbar: **Preferences → Refresh all**.

The installer copies the plugin to:

`~/Library/Application Support/xbar/plugins/cursor-usage.5m.py`

Refresh interval defaults to **5 minutes** (change by renaming, e.g. `cursor-usage.1m.py`).

## Preview without Cursor

```bash
python3 plugins/cursor-usage.5m.py --demo
python3 -m cursor_usage --demo --format html --html-out preview/index.html
```

`preview/index.html` is a standalone dashboard with the same cycle / model / daily charts and tables.

## What it shows

| Section | Contents |
| --- | --- |
| Usage % | Cursor Models, Other Models, Total — with progress bars and color |
| Tokens | Cycle totals by pool, estimated model cost |
| Charts | Plan usage gauges, token-share bar, daily stacked bars, top models |
| Models table | Model, pool, tokens, share %, est. cost |
| Daily table | Per-day Cursor / Other / total tokens and cost (submenu lists top models) |

## How it works

1. Reads `cursorAuth/accessToken` (read-only) from Cursor’s local SQLite DB  
   `~/Library/Application Support/Cursor/User/globalStorage/state.vscdb`
2. Calls Cursor dashboard RPCs on `https://api2.cursor.sh`:
   - `GetCurrentPeriodUsage` — cycle window + usage %
   - `GetPlanInfo` — plan name
   - `GetAggregatedUsageEvents` — per-model and per-day token aggregates
3. Classifies models into **Cursor Models** (Auto / Composer / Grok / …) vs **Other Models** (Claude, GPT, Gemini, …)

No third-party servers. The token is only sent to Cursor’s own API.

These endpoints are undocumented and may change. Not affiliated with Anysphere / Cursor.

## CLI

```bash
python3 -m cursor_usage                 # xbar text (live or demo fallback)
python3 -m cursor_usage --demo          # force sample data
python3 -m cursor_usage --format json
python3 -m cursor_usage --format html --html-out preview/index.html
```

Optional env overrides:

- `CURSOR_ACCESS_TOKEN` — use this bearer token instead of the local DB
- `CURSOR_STATE_DB` — custom path to `state.vscdb`

## Uninstall

```bash
rm -f "$HOME/Library/Application Support/xbar/plugins/cursor-usage.5m.py"
rm -rf "$HOME/Library/Application Support/xbar/plugins/cursor-usage"
```

## License

MIT
