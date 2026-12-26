# Installing Harbinger

Written so that a coding agent can follow it from top to bottom, and a person can too. Each step ends with a check. Don't
go on until it passes.

**If you are an agent, first:**

- Work in the folder you cloned. Personal settings and keys go in `config.local.toml`, which is gitignored. Don't edit
  `harbinger/config.toml` and don't put the user's details in tracked files.
- `AGENTS.md` is for changing the code. Parts of it describe the author's own computer, so don't run its commands here.
- **Ask user** marks a step that needs their choice, their account or their hands. Do the rest without asking.
- Don't run `ingest` without `--no-forecast` before step 6. If Claude Code is installed, it starts Claude and uses the user's
  subscription.
- `ingest` and `steam` can take ten minutes. They print a line as they go. Run them in the background or with a long
  timeout, and never two at once.
- Never change the address the server listens on (127.0.0.1).

Commands are written for Windows, where `py -3.11` starts Python 3.11 through the Python launcher. On macOS or Linux, or if
`py` isn't found, use `python3` or `python` in its place, whichever is version 3.11 or newer.

Steps 1 to 3 give a page that knows the user's subscriptions and games. The rest are optional.

## 1. Check what's there

| need | check | if it's missing |
|---|---|---|
| Python 3.11 or newer | `py -3.11 --version`, or `python3 --version` elsewhere | https://www.python.org/downloads/ |
| Git | `git --version` | https://git-scm.com/downloads |

With a newer Python and no 3.11, `py -3` works in place of `py -3.11`. Harbinger is plain Python, but it has only been run on
Windows. The scheduled tasks in step 8 are for Windows only.

**Check:** both commands print a version, and Python's is 3.11 or higher.

## 2. Install and get the lists

If this computer already has [Pharos](https://github.com/yaqzan/pharos), or `STEAM_ID`, `STEAM_API_KEY` or `PSN_NPSSO` in
its environment variables, the `ingest` below uses them and can send phone alerts. To keep it quiet, clone first and
create `config.local.toml` in the folder with these two lines:

```toml
[push]
enabled = false
```

```powershell
git clone https://github.com/yaqzan/harbinger
cd harbinger
py -3.11 -m unittest
py -3.11 -m harbinger ingest --no-forecast
```

The first run downloads two public spreadsheets, then covers and review scores for a few hundred games.

**Check:** the tests end in `OK`. The ingest ends with a summary like this, with other games and numbers:

```text
6 games leave Dec 31. With 7.7 playable hours before then, only ... can still be finished.
 - xbox sheet imported: 4856 rows across 11 tabs (baseline)
 - playstation sheet imported: 4661 rows across 4 tabs (baseline)
 - Steam skipped: no Steam id / API key (see config.local.example.toml)
```

`Steam skipped` is expected here, unless those variables are set. If it says a sheet import failed, the spreadsheet didn't
answer or its layout changed. Try again in an hour, and if it still fails, stop and tell the user.

Then start the server:

```powershell
py -3.11 -m harbinger serve
```

This keeps running. Leave it open, or start it in the background.

**Check:** http://127.0.0.1:5006/api/health answers with `"ok": true` and `"stale": false`, and http://127.0.0.1:5006 shows
the board.

Port 5006 taken? `py -3.11 -m harbinger serve --port 5016` starts it on another one.

## 3. Make it yours

Copy `config.local.example.toml` to `config.local.toml`. If you made that file in step 2, keep its `[push]` setting. Then
**ask user**:

- **Which Game Pass tier do you have?** `essential`, `premium` or `ultimate`, under `[gamepass]`.
- **Which PS Plus tier do you have?** `essential`, `extra`, `premium`, or `none`, under `[playstation]`. The file says
  `extra`, so change it to `none` if they don't have PS Plus.
- **Which games on those services are you playing, or planning to play?** They go in `tracking`, under `[queue]`. Anything
  they'd be annoyed to lose halfway through belongs there. Games they've finished go in `beaten`.
- **How many hours a week do you play?** The default is 9. For another number, add this at the end of the file:

  ```toml
  [play]
  hours_per_week = 5
  ```

```powershell
py -3.11 -m harbinger build
py -3.11 -m harbinger titles
```

`build` takes seconds and doesn't go online. The server picks up the result without a restart.

**Check:** `build` prints the summary again, and `titles` lists none of their games under `Not on the sheet`. If it does, fix
the spelling in `config.local.toml`, or tell the user that the game isn't on either service.

## 4. Optional: connect Steam

Games they own on Steam are dimmed on the board, and their progress shortens the hours left. **Ask user** to:

1. Get a free key at https://steamcommunity.com/dev/apikey. The page wants a domain name, and any will do.
2. Set **Game details** to Public in their Steam profile's privacy settings. Steam shares nothing otherwise.
3. Put the key in `config.local.toml` as `api_key` under `[steam]`, and their 17-digit SteamID or the custom name from their
   profile address as `id`.

If `STEAM_ID` and `STEAM_API_KEY` are set as environment variables, those win over the file.

```powershell
py -3.11 -m harbinger steam
```

**Check:** the output has `Steam synced:` with the number of games they own. `Steam returned no games` means the privacy
setting is still closed.

## 5. Optional: connect PlayStation

This finds the games they bought on PlayStation, with playtime and trophies. It uses a sign-in token that is as good as a
password and lasts about two months. **Ask user** if they want it, and to do this part themselves:

1. Sign in at https://www.playstation.com.
2. Open https://ca.account.sony.com/api/v1/ssocookie in the same browser and copy the `npsso` value.
3. Put it in `config.local.toml` under `[playstation]`: `npsso = "..."`.

Sony can't see disc games, so list those in `discs` in the same section. Then run `py -3.11 -m harbinger steam`, which syncs
both.

**Check:** the output has `PSN synced:`. When it later says the sign-in failed, they repeat the three steps.

## 6. Optional: read the leaving articles

With Claude Code, `ingest` also reads the official leaving notice and Pure Xbox's monthly forecast, which makes the odds
better. **Ask user** first, because every run uses some of their Claude subscription.

It needs [Claude Code](https://claude.com/claude-code), signed in, with `claude` on the PATH: `claude --version` prints a
version. Without it, `ingest` skips the articles and does the rest.

```powershell
py -3.11 -m harbinger ingest
```

**Check:** the output has `forecast refreshed in`. If it says `forecast skipped`, `claude` isn't on the PATH.
If it says `forecast refresh failed`, the page still works on the last forecast, and the newest folder in
`harbinger/state/forecast-runs/` has Claude's output.

## 7. Optional: publish it

**Ask user** first. The page has no login, so anyone with the address can see which games they own, play and watch. Nobody
can change anything.

It needs a domain on Cloudflare and `cloudflared`, which on Windows is `winget install Cloudflare.cloudflared`.

1. **Ask user** to run `cloudflared tunnel login` and approve it in their browser.
2. `cloudflared tunnel create harbinger`. It prints the tunnel's id and where it saved the credentials file.
3. Copy `ops/cloudflared-config.example.yml` to `ops/cloudflared-config.yml`. Fill in the tunnel id, the path to the
   credentials file, and the name the user wants, such as `radar.example.com`. If the server isn't on port 5006, change the port too.
4. `cloudflared tunnel --config ops/cloudflared-config.yml route dns <tunnel-id> radar.example.com`
5. With the server running: `cloudflared tunnel --config ops/cloudflared-config.yml run harbinger`. This keeps running too.

**Check:** `https://radar.example.com/api/health` answers with `"ok": true`.

## 8. Optional: update it every day

Without this, run `py -3.11 -m harbinger ingest --no-forecast` whenever they want fresh lists. Once a day is plenty.

On Windows, scheduled tasks can do it. **Ask user** first: if Claude Code is installed, the daily run uses their Claude
subscription, and on days when a leaving notice is due it can run up to five times.

```powershell
powershell -ExecutionPolicy Bypass -File ops\windows\install-tasks.ps1
```

| task | what it does |
|---|---|
| Harbinger Ingest | checks at 6:30, 9:30, 12:30, 15:30 and 18:30; runs once a day, and again only while a notice is due |
| Harbinger Fill | every hour, gets a few more covers and scores |
| Harbinger Watchdog | every five minutes and at logon, starts the server and the tunnel if they're down |

The ingest and fill tasks run `py -3.11`, so they need Python 3.11 itself. The watchdog runs `python`, which must be 3.11 or
newer. If `python` is something else, add `-Python <full path to python.exe>`. If the server uses another port, add
`-Port 5016`, and the watchdog checks and starts it there. The times are the computer's local time and suit the Eastern time
zone, where the notices come out in the morning.

**Check:** `schtasks /run /tn "Harbinger Fill"`, wait ten minutes, and `ops\windows\logs\fill.log` ends with `exit 0`.

Phone alerts go through [Pharos](https://github.com/yaqzan/pharos), if it's installed, or cloned next to this
folder. They cover new confirmed exits, watched games to start soon, and new arrivals. Set `enabled = false` under
`[push]` to turn them off.

## Updating

```powershell
git pull
py -3.11 -m harbinger build
```

Restart the server. `config.local.toml` and `harbinger/state/` are left alone.

## Removing it

1. If you did step 8, delete the three tasks:

   ```powershell
   schtasks /delete /tn "Harbinger Watchdog" /f
   schtasks /delete /tn "Harbinger Ingest" /f
   schtasks /delete /tn "Harbinger Fill" /f
   ```
2. If you did step 7: stop the tunnel, `cloudflared tunnel delete harbinger`, and **ask user** to remove its DNS record in
   the Cloudflare dashboard.
3. Stop the server and delete the folder. **Ask user** first: their settings and the history of runs go with it. Everything
   else can be downloaded again.
4. If they made a Steam key only for this, they can revoke it on the page where they got it.
