# Harbinger

Harbinger tells you which Game Pass and PS Plus games are leaving, which are likely to leave next, and the latest day you
can start each one and still finish it.

- **See what's going.** Confirmed exits come first, then the next few months of likely ones with odds.
- **Know when to start.** Each game shows how long it takes to finish, the last day to begin, and whether you still have
  time.
- **Watch the games you care about.** List what you're playing or plan to play, and each one gets the next date it could
  leave.
- **Skip what you own.** Connect Steam or PlayStation and games you own are dimmed, since losing them costs you nothing.
  Your playtime and achievements shorten the hours left.
- **Browse everything you can play.** The Library tab covers both services and your own games, and the Added tab shows what
  joined lately.

It needs Python 3.11 or newer and nothing else to start: no accounts, no packages. A Steam key (free), a PlayStation sign-in
and [Claude Code](https://claude.com/claude-code) each add something and are all optional.

It covers Game Pass on Xbox consoles and the North American PS Plus catalogue. Games that are only on PC Game Pass are left
out.

## Install

**Have an agent do it.** Give this to Claude Code, or any coding agent that can run commands on your computer:

```text
Install Harbinger from https://github.com/yaqzan/harbinger on this computer. Clone it, then follow
INSTALL.md from the top. Run the check at the end of each step, and stop to ask me where it says to.
```

**Or do it yourself.**

```powershell
git clone https://github.com/yaqzan/harbinger
cd harbinger
py -3.11 -m harbinger ingest --no-forecast    # about ten minutes, and silent until it's done
py -3.11 -m harbinger serve                   # http://127.0.0.1:5006
```

`py` is the Python launcher for Windows. On macOS or Linux, write `python3` in place of `py -3.11`.

That gives you a working page with nobody's games on it. [INSTALL.md](INSTALL.md) has the rest: your subscriptions, the games
you're watching, Steam, PlayStation, and daily updates.

## Using it

The page has three tabs. **Board** has the leaving games in order of date, with your watched games below. **Added** is what
joined either service lately. **Library** is everything you can play, with covers and scores.

These follow `py -3.11 -m harbinger`:

| command | what it does |
|---|---|
| `ingest --no-forecast` | gets the latest lists, syncs your libraries and rebuilds the page |
| `ingest` | the same, and has Claude read the newest leaving articles first |
| `steam` | syncs Steam and PlayStation only |
| `build` | rebuilds the page after a settings change, without going online |
| `fill` | gets more covers, scores and trailers, slowly |
| `played "Hades" played` | marks a game `played`, `playing` or `dropped`; `auto` undoes it |
| `titles` | lists your games that didn't match a title on the lists |
| `changes` | what changed on the lists lately |
| `show` | prints the summary |
| `serve` | runs the page |

The first run gets covers and scores for the most important games. The rest, more than a thousand, fill in over the next
runs.

## How it works

The lists come from two public spreadsheets that u/ABattleVet keeps, one for Game Pass and one for PS Plus. They say when
each game joined, when others left, and how long games take to finish.

Game Pass games leave on the 15th or the last day of a month, usually close to 12, 18, 24 or 36 months after they joined.
Harbinger measures how often games have left at each of those points and gives every game its odds. PS Plus works the same
way with its own numbers. The odds are estimates and can be wrong.

With Claude Code installed, `ingest` also starts Claude to read the official leaving notice and Pure Xbox's monthly forecast,
which adjust the odds. That uses your Claude subscription, and no API key. Without it, confirmed exits still come from the
spreadsheet.

The full rules are in [`.claude/docs/model.md`](.claude/docs/model.md).

## Settings

Your settings go in `config.local.toml`, copied from [`config.local.example.toml`](config.local.example.toml), which explains
each one. It overrides [`harbinger/config.toml`](harbinger/config.toml), where the model's numbers live. Run `build` after a
change.

| setting | what it is |
|---|---|
| `[gamepass] tier` | `essential`, `premium` or `ultimate`; premium unless you change it |
| `[playstation] tier` | `none`, `essential`, `extra` or `premium`; extra unless you change it, so set `none` if you don't have PS Plus |
| `[queue]` | the games you're watching, and ones you've finished |
| `[play] hours_per_week` | how much you play, 9 unless you change it; it decides what you still have time for |
| `[steam]`, `[playstation]` | your account details, if you connect them |
| `[played] notes_dir` | a folder of notes on games you've played, if you keep one |
| `[push]` | phone alerts through [Pharos](https://github.com/yaqzan/pharos), if you use it |

When a Steam or PlayStation game doesn't match its name on the lists, add a line to
[`harbinger/titles.toml`](harbinger/titles.toml). That file is shared, so a pull request helps everyone.

## Your data

| where | what's in it |
|---|---|
| `config.local.toml` | your Steam key, your subscriptions and your game list |
| `harbinger/state/` | the database, the covers, your libraries, and your PlayStation sign-in if you connect it |
| `ops/cloudflared-config.yml` | your tunnel, if you have one |

All of it is gitignored. The page is read-only, listens on 127.0.0.1 only, and never contains your keys. It does show the
games you own, play and watch, so think about that before you publish it.

## Layout

```text
harbinger/    the Python package: imports, the model, the server
web/          the page (plain HTML, CSS and JavaScript)
ops/          an example tunnel config, and the Windows scheduled tasks
tests/        py -3.11 -m unittest
```

I build this with coding agents. [AGENTS.md](AGENTS.md) is where they start, and the docs in `.claude/` are the project's
memory.
