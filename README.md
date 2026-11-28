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
git clone https://github.com/tats-tagawa/xbar-cursor.git
cd xbar-cursor
./scripts/install.sh
```

Then in xbar: **Preferences → Refresh all**.

The installer copies the plugin to:

`~/Library/Application Support/xbar/plugins/cursor-usage.5m.py`

xbar reads the refresh interval from that filename: **`.5m.` means every 5 minutes**. The installer removes older `cursor-usage*.py` copies with other intervals. To change it later, rename the file in xbar’s plugin folder (e.g. `cursor-usage.1m.py`) or use xbar’s plugin settings.

## Preview without Cursor

```bash
python3 plugins/cursor-usage.5m.py --demo
python3 -m cursor_usage --demo --format html --html-out preview/index.html
```

`preview/index.html` is a standalone dashboard with the same cycle / model / daily charts and tables.

## Auth troubleshooting

If the menu shows **sample/demo data** while you are signed in:

```bash
cd xbar-cursor
python3 -m cursor_usage --doctor
```

The plugin looks for a session in this order:

1. `CURSOR_ACCESS_TOKEN` env var
2. Cursor desktop `state.vscdb` (`cursorAuth/accessToken`)
3. CLI `~/.cursor/auth.json`
4. macOS Keychain service `cursor-access-token` (from `agent login` / `cursor-agent login`)

Expired tokens are refreshed in-memory via Cursor’s OAuth endpoint when a refresh token is available.

Common fixes:

- Fully quit and reopen **Cursor desktop**, confirm you are signed in
- Sign out and back in once in Cursor desktop
- Run `agent login` (or `cursor-agent login`) so Keychain/`auth.json` is populated
- Re-install the plugin after pulling updates: `./scripts/install.sh`
- In xbar: **Refresh all** (and allow Keychain access if macOS prompts)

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
python3 -m cursor_usage --doctor        # auth diagnostics (no token printed)
python3 -m cursor_usage --demo          # force sample data
python3 -m cursor_usage --format json
python3 -m cursor_usage --format html --html-out preview/index.html
```

Optional env overrides:

- `CURSOR_ACCESS_TOKEN` — use this bearer token instead of the local DB
- `CURSOR_REFRESH_TOKEN` — optional companion for env-based auth
- `CURSOR_STATE_DB` — custom path to `state.vscdb`
- `CURSOR_AUTH_PATH` — custom path to CLI `auth.json`

## Uninstall

```bash
rm -f "$HOME/Library/Application Support/xbar/plugins/cursor-usage.5m.py"
rm -rf "$HOME/Library/Application Support/xbar/plugins/cursor-usage"
```

## License

MIT
