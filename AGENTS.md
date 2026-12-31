# Harbinger

Game Pass exit radar (Xbox console Game Pass; PC-only games are out of scope via `[scope]`), plus
PS Plus at the tier in `[playstation] tier`: which games are leaving (confirmed) or likely leaving (modelled),
hours to 100%, and the latest day to start. Read-only page, no auth, no input surface.

**Public, plug-and-play repo (github.com/yaqzan/harbinger).** Anyone clones it, adds their own
Steam account and watched games, and runs it. The owner's instance is https://harbinger.yaqzan.dev.

- Personal settings live in `config.local.toml` (gitignored, merged over `harbinger/config.toml`):
  `[steam]` id/key, `[queue]` watched games, `[push]`. A fresh clone watches nothing and is guided
  by `config.local.example.toml`. Steam env vars `STEAM_ID` / `STEAM_API_KEY` win over the file.
- Gitignored local state: `harbinger/state/` (`harbinger.sqlite` holds the imported sheet, Steam,
  title matches and snapshots), `config.local.toml`, `ops/cloudflared-config.yml`.
- Never commit those, or hardcode a machine path, domain, Steam id or personal game list in
  tracked files. Sibling tools (Pharos) are found next to the repo, never by absolute path.

## Commands

- `py -3.11 -m harbinger ingest [--no-forecast] [--push] [--if-due]`: import sheet + forecast subagent +
  Steam, reconcile titles, rebuild, snapshot (daily task). `--push` alerts on newly confirmed
  leavers, queued games due a heads-up or start, and new Premium / PS Plus Extra arrivals (`[alerts]`). `--if-due` (scheduled, 5 ticks a day)
  skips unless it's the day's first run or a leaving list is expected (`harbinger/schedule.py`).
- `py -3.11 -m harbinger steam [--backfill]`: Steam + PSN import, rebuild from the database. `--backfill` retries every
  missing cover, Steam score and trailer now, uncapped, and prints what is still missing
- `py -3.11 -m harbinger build [--today YYYY-MM-DD]`: re-score the database after a config or
  titles.toml change. `show`: print the summary. `titles`: match issues. `changes [--game X]`:
  what the last sheet imports changed.
- `py -3.11 -m harbinger played ["Title" played|playing|dropped|unplayed|auto]`: re-read the played
  notes (`[played] notes_dir`) and rebuild, or mark one game by hand; lists marks that hit no game.
- `py -3.11 ops/mobile_check.py [--shots DIR]`: phone-width check of `web/` against the running
  server (needs Playwright); run after any page change. Bump `?v=` in the html when CSS/JS changes.
- `py -3.11 -m unittest`: tests (title matching, sheet and Steam imports, played marks, alerts, the ingest window).
  Tests load the shared config only (`load_config(local=None)`).
- `C:\Development\server.ps1 start|status|logs -Service harbinger`: server (:5006) + tunnel
- `ops\windows\install-tasks.ps1 -NoWatchdog`: ingest + fill tasks (the shared "Sites Watchdog",
  `C:\Development\Spore\ops\sites_watchdog.ps1`, restarts server and tunnel here)

## Invariants

- **Every tunable number lives in `harbinger/config.toml`** (base rates, multipliers, bands,
  hours/week). Code never hardcodes a rate.
- `harbinger/model.py` is pure and fully tested. Change a rule there and in its test together, and in
  `web/rules.js` when the page counts it too (`tests/test_rules.py` compares them; needs Node, else it is skipped).
- Never show a departure date in the past. A wave whose official list is out ("announced")
  counts as survived for every game it didn't name.
- Build reads the database, never the workbook or the Steam API. A failed import (download, or a
  sheet header that moved) keeps the previous one. Steam matches strict rungs only; title fixes go
  in `harbinger/titles.toml` (shared facts, tracked), never in code.
- The forecast is read by a `claude -p` subagent from a prompt FILE (no API key on this box).
  A failed refresh keeps the last good `forecast.json`; it never blanks the page.
- Page copy (web/): no em-dashes, no "X, not Y", plain sentences. Data goes in via textContent only.

## Docs

Model rules, signals, PS Plus, the one-service list and calibration: `.claude/docs/model.md` · database tables, imports,
title matching, played marks, the For you score, the Added page (`/added`) and the library page (`/library`): `.claude/docs/data.md` · hosting, tasks, push:
`.claude/docs/ops.md` · kanban: vault `Engineering Wiki/Projects/Harbinger/`.
