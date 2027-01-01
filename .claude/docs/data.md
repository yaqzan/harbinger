# Data: the database, the imports, title matching

Everything Harbinger knows lives in `harbinger/state/harbinger.sqlite` (gitignored). Build reads
only the database (plus `forecast.json`). Schemas live with their module: `sheet.SCHEMA`,
`steam.SCHEMA`, `titles.SCHEMA`, snapshots in `store.SCHEMA`. `store.connect()` creates them all.

## Sheet import (`sheet.py`, every ingest)

Two sheets by the same author, same layout, one `service` column apart: `xbox` (Game Pass,
`[sheet] id`) and `playstation` (PS Plus, `[playstation] sheet_id`, added 2026-10-09). Each import
replaces only its own service's rows. PS tabs imported: Master List, Leaving Soon, Removed,
Likely Leaving (the rest are filtered views); its Tier column (Essential / Extra / Extra
(Ubisoft+ Classics) / Premium (Classics|Streaming Only|Remasters|VR) / discontinued PS Now and
old PS Plus) and User score, Streaming, Local Multiplayer land in `tier`, `user_score`,
`streaming`, `local_multiplayer`. The sheet tables from before (no `service` column) were dropped
and re-imported on 2026-10-09 (`sheet.migrate`), so the change log starts again there.

- Downloads the whole public workbook as xlsx (`/export?format=xlsx`, ~1.9 MB, no Google login,
  verified 2026-10-09) and reads it with the stdlib (zipfile + ElementTree, no openpyxl).
  The last one is kept at `state/sheet/latest.xlsx`.
- Tabs are picked by **name** (`sheet.TABS`). Each mapped column's header is checked; a moved
  or renamed header raises `SheetLayoutError` and the previous import stays. Fix the spec in
  `TABS`, never loosen the check.
- Imported: Master List, Leaving Soon, Removed, Likely Leaving (the sheet owner's own list),
  Returning Titles, Retro Classics, Game Pass Premium, Game Pass Essential, Xbox Game Studios,
  EA Play, Upcoming. Skipped: Tiers/PC/xCloud/Series X|S/Xbox (filtered views of the Master List),
  Copy of Removed, Suggestions (reader names), Cross Play (no use yet).
- `sheet_row` = the latest import, one row per game per tab per **stint**: 143 Master List titles
  appear twice (left and came back). Stint 1 is the earliest add. Build's `by_key` uses the
  newest stint, so a returning game never reads as "Gone".
- Dates are ISO `YYYY-MM-DD` (xlsx serials are day-exact), `YYYY-MM` when the sheet only gives a
  month ("June 2026" on Upcoming), else the sheet's raw text. Odd text in a number column is kept.
- `sheet_change` logs what changed against the previous import (added / dropped / changed field
  old -> new), keyed by (tab, key, stint). The first import is a baseline and logs nothing.
  `months`/`essential_months` are live formulas and never logged. Old rows are re-keyed with the
  current `norm()` before diffing, so a matching change never shows up as a sheet change.
- The database imports PC rows too; `sheet.parse()` applies `[scope]` when build loads it.
- Status values seen: Active, Removed, Leaving Soon, Coming Soon, GwG Temporary, GwG Permanent.

## Steam import (`steam.py`, every ingest and the daily job)

- `steam_game`: every app ever seen, with every GetOwnedGames field (playtime total / 2 weeks /
  per platform / Deck / offline, last played, icon, stats flags). `owned = 0` once it leaves the
  library. Achievements are fetched for played games on the page or still on Game Pass; counts
  are kept from the last fetch, never blanked.
- `steam_achievement`: per achievement (apiname, achieved, unlock time).
- `steam_history`: a row only when a game's playtime or achievement count moves (first sync logs
  everything as the baseline).
- A failed sync keeps the database as it was.

## PlayStation library (`psn.py`, every ingest and the daily job)

- Stdlib port of psn-api's calls (auth flow, client id and the purchased-games GraphQL hash
  copied from its source 2026-10-09): NPSSO -> access code -> tokens, cached in
  `state/psn_tokens.json`. The refresh token lasts ~10 days and refreshing does not extend it
  (measured 2026-10-09), so the code re-signs in with the NPSSO by itself every ~10 days. Only the
  NPSSO (`PSN_NPSSO` env var or `[playstation] npsso`, ~2 months, unverified) needs the owner; no
  code can renew it. No NPSSO and no cached token = PSN skipped quietly.
- Expiry alert (`psn.alert`): a refused sign-in pushes once on Pharos `ops` ("PlayStation sign-in
  expired"), latched in `state/psn_alert.json`; the first good sync after pushes the recovery with
  how long it was down. Network/API errors never push.
- Media apps (`psn.MEDIA_APPS`: Spotify, YouTube, Crunchyroll, Media Player, ...) and non-games
  (soundtrack, demo, beta, playtest) are never imported (8 on the owner's account, 2026-10-09).
- `psn_trophy_detail`: every trophy (name, grade, earned + date, rarity % of players, Sony's
  rarity tier). Fetched only for lists whose `last_updated` moved since `psn_trophy.detail_for`
  (up to 120 lists a run, 2 calls each, 0.2 s apart). First fetch: 90 lists, 4,164 trophies, 94 s.
- Trophy lists join games by exact normalised title. A list Sony names differently from its game
  ("Marvel's Spider-Man Remastered" vs "Marvel's Spider-Man") needs a line in titles.toml
  `[trophy_list]` (game = list; the list's own game keeps its progress too). A trophy list hidden on the account is invisible to the API: a
  played game with no list is probably hidden (owner unhides it on the console).
- `psn_game`: purchased (membership NONE = bought, PS_PLUS = claimed through PS Plus) and played
  (playtime, service none / none_purchased / ps_plus). `psn_trophy`: progress and counts per
  trophy list. `psn_history`: playtime / progress moves.
- Owned = bought and not a pre-order, or played with service `none(purchased)` (what Sony sends;
  psn-api documents `none_purchased`), or played with service `other` (discs and bundled games:
  Demon's Souls on disc arrived this way, 2026-10-09), or listed under `[playstation] discs`
  (an unplayed disc is invisible to the API). A PS_PLUS entry is a monthly claim, and counts as owned
  (`where` "PS Plus claim"), when the PS Plus sheet lists it as Essential or old monthly PS Plus
  (any status: the window closes), or lists it nowhere under Extra/Premium (a title the sheet
  spells differently: God of War vs "God of War (2018)", Tomb Raider I-III). An Extra/Premium add
  the sheet knows, still there or lapsed, stays unowned. Only while `[playstation] tier` is set.
  Crash 4, Evil West and Nine Sols showed as unowned until 2026-10-09. A failed sync keeps the last library.

## Cover art (`art.py`, ingest and steam; build only reads the cache)

- `game_art` (one row per sheet key) + files in `state/art/` (name = sha1(key)[:16], shrunk to
  `[art] max_px` when Pillow is installed, else kept as downloaded). Served at `/art/<file>`.
- Source order, every name match exact on `norm()` after dropping "(2020)" / "(Game Preview)":
  Steam library appid, PSN `image_url`, the appid `ratings.py` already found (`steam_rating`), Steam
  store search, Microsoft Store autosuggest; last, the two searches again minus an edition suffix
  (`sheet.strip_edition`; a sequel number is never touched). Steam
  art is `library_600x900.jpg`, else `header.jpg`, else the hashed `header_image` from appdetails
  (newer apps). A sheet title a store spells differently, or sells as another edition of the same game, goes in
  `titles.toml` `[art]` (the Steam scores use it too). The whole miss list was checked by hand on 2026-12-31: what is
  still coverless is mostly old Atari/Antstream and streaming-only PS3 titles no store sells.
- `[art] budget` caps new lookups per run (first fill takes a few daily runs); a miss is retried
  after `retry_days`. A miss means every store answered: a failed call (`art.CallFailed`: 429, offline, not the
  API's answer) records nothing and the other stores are still tried. A store with `give_up` (3) failed calls isn't asked
  again that run; then, or when nothing got through, the covers' own cooldown starts (`art_cooldown_until`, same
  hours as the scores'; own, because covers run first and a dead search would otherwise block the scores for
  good). The ratings title search follows the same rule. `build` never touches the network, it only attaches what is on disk.
- Rows get an `art` path; the board draws it as the row's poster, the Library as its tile (`cover` in `web/harbinger.js`),
  a titled placeholder when missing. `wanted` asks soonest exit first, backups included.

## Added page (`added.py`; `/added`, owner 2026-12-10)

- Timeline of what joined Game Pass or PS Plus in the last `[added] months`, plus dated Coming
  Soon games, from the day-exact `added` / `premium_added` / `essential_added` of the master
  lists. Month-only dates are left out, and so are games that have since left.
- A game reaching a cheaper Game Pass tier later gets a second row that day ("Now on Premium"):
  that is what the arrivals push reports. Tiers above yours are listed dimmed. PC-only and (without
  `vr`) VR-only rows are left out.
- Written to `state/added.json`; scores, art, trailer and exit date are borrowed from the library
  row (`added.annotate`). `web/added.js` draws it with the board's `.m-*` CSS, landing on today with
  coming games peeking above. The arrivals push links here (`[push] url` + `/added`).
- Tabs are Board, Added, Library (`web/swipe.js` `PAGES`). Platform logos live in `web/logos.js`.
- The status-bar inset is `--sat` (`harbinger.css`); a swiped-in frame reads `env()` as 0, so each
  page's head script copies the parent's value.

## Library page (`library.py`, `ratings.py`; `/library`)

- `library.rows()` merges everything into one row per game: Game Pass console (Active / Leaving
  Soon), your PS Plus tier's catalogue, Steam owned, PlayStation owned (bought or disc). Flags
  `gp`, `ps` (tier text; "Claimed" = a monthly claim the catalogue lacks), `steam`, `psn`. Same game
  across places is joined with the strict matchers (`cx.match`, `side.pm`), like everywhere else.
  A PS Plus claim is membership, so it sets `ps`, not `psn`. Rows also carry the sheets' `mc`
  (Metacritic), `us` (PlayStation user score), hours, genre, release year, played hours, and
  `gp_leaves` / `ps_leaves` = [wave, band, p] from the one-service list.
- Written to `state/library.json` (compact, with the `play` settings), not into `data.json`: the leaving page doesn't load it. The halo (colour = hours you have / needed, glow = odds, solid ring = confirmed, grey = you have it elsewhere) comes from `web/rules.js`, shared with the board.
- Library controls (icon toolbar, 44px targets): search, a sort icon button (native select under it) and a filters icon button (badge = active filters) on one row; under it the where-it-lives icons and the Any/All switch, then a one-line count and place summary. Only genre and the narrowing toggles fold behind the filters button (`.lib-ctl`; the board shares `.ctl`/`.fbtn` CSS, so scope library-only rules to `.lib-ctl`). Leaving in 6 months (`#soon`) keeps games whose soonest Game Pass / PS Plus exit, confirmed or likely, is within 6 calendar months, i.e. what the board shows. "Clear all" resets the panel; a remembered filter opens it on load.
- Library poster: logos stacked top left, score chips stacked top right (Metacritic in its bands, Steam score as a plain percent in Steam's blue / tan / red, no Steam logo since that mark on a tile means you own it there, both chips one min-width, PS user score only when sorted by it), and a dark foot carrying hours to 100% (tinted with the halo's fit colour when it can leave), your mark and the exit strip (red confirmed, amber likely). Only the name sits under the poster. Grid track min + gap stays 122px (110px phone) so the column count matches the old 108 + 14 layout; widen one, shrink the other.
  `assemble()` returns it as `data["library"]`; `run()` pops it out and writes the file.
- `library.annotate()` copies a game's scores, genre and year onto its `one_service` rows (they
  carry `lib`, the library key), so the leaving page's detail sheet shows them without loading
  `library.json`. Ratings fetch order: games that can leave, then your Steam games, then the rest.
- Where it lives (no Venn): one icon button per place (Game Pass, PS Plus when `ps_tier` is set, Steam, PlayStation library; the two owned places carry a small tag so the two PlayStation icons differ); a tap cycles Any, Has (glows, + mark), Not (red, − mark). Count and name are in the tooltip/aria-label; a long press or right click sets this place Has and the rest Not ("only"). Several Has match all or any (`#mode`, shown as Any/All). Stored as `harbinger.lib.svc` / `mode`. A small "tiers" toggle (`#tgl`) opens `#tiers`, a row of Essential / Premium / Ultimate and Essential / Extra / Premium chips with counts (rows' `gpt` / `pst`, your plan dashed; stored `harbinger.lib.tiers`); tiles above your plan dim. The "Narrow to" toggles are the same pill family.
- **Steam reviews** (`ratings.py`, table `steam_rating`, one row per library key): appid from your
  Steam library, else exact-title Steam store search (same strict rule as art); then the review
  summary from `IUserReviewsService/GetAppReviews` (no key; `input_json`, answer under `response`; it replaced the store's
  `appreviews` on 2026-10-22). An app Steam has no summary for keeps its old score and doesn't end the run. Owned games first. `[ratings] budget` per ingest, `refresh_days`, a game with
  no Steam app retried after `retry_days`; HTTP trouble keeps what's cached and cools down (ops.md).
  Under `min_reviews` (10) a game shows no score. First fill takes a few daily runs.
- **Trailers** (`steam_rating.trailer`, `trailer_poster`, `trailer_checked_at`): the same appdetails call that
  finds Metacritic (`filters=metacritic,movies`, `ratings.details`). The API lists only HLS/DASH streams now,
  so the player uses the 480p mp4 of the same movie id (`cdn.akamai.steamstatic.com/steam/apps/<id>/movie480.mp4`,
  Range-seekable, ~4 MB); a HEAD check keeps a dead file out. Movie order: gameplay, then others, teasers and
  announcements last (`rank_movies`). No hit is rechecked after `refresh_days`. Rows carry `trailer {src, poster}`
  (`attach_trailers`, board and library rows by key). `web/sheet.js` `sheetTrailer` plays it muted in the detail
  sheet with no controls or overlays (owner's call: no scrubber, no play/pause chrome), seeks to 25% (max 30 s,
  clips under 15 s start at 0) on `loadedmetadata`, restarts from that point when it ends, skips autoplay
  under reduced motion / Data Saver (poster only), and drops the `src` on close. A tap plays a paused
  trailer, else toggles sound; that is the only control. Nothing is downloaded or cached on this box.
- **Backfill**: `py -3.11 -m harbinger steam --backfill` (or `ingest --backfill`) sets `retry_days` 0 and no
  budget for art and ratings and ignores the cooldown, so every miss is retried now; a push-back from Steam
  still stops those calls and stamps the cooldown. It prints what is still missing. `harbinger fill` is the
  quiet version the hourly task runs (`__main__.paced`); see ops.md. A cover or Steam app a store spells differently goes in `titles.toml` `[art]`.
- **Where each score comes from** (a game's own catalogue row first, then the next): Metacritic =
  Game Pass sheet, PS Plus sheet, any other sheet row for the title (`sheet.scores`: removed games,
  other tiers, Games with Gold), then Steam's store copy (`appdetails` filters=metacritic, only asked
  for games still without one, cached in `steam_rating.metacritic`). PlayStation user score = the PS
  sheet's User score, any row. Steam reviews = GetAppReviews. Nothing else is scraped.
- **For you** (`taste.py`, field `taste`, gold ★ chip after the audience score on board, tiles and
  detail; a Library sort): the stars you'd likely give a game, 1-5. Refitted every build on the
  library rows that carry your note stars: `stars = a + b*blend + c*ln(hours to 100%)`, blend =
  `[taste] weights` over each score in SDs from the library's mean. Hours capped at `hours_cap` (40;
  uncapped, 600-hour live games topped the list). Under `min_rated` rated games: no score. Your stars
  are popped before publishing; only `taste` and `{rated}` reach the JSON. Why these inputs (owner,
  2026-10-11, 208 rated games): every review score alone barely beats your average (Spearman ~0.15;
  you play well-reviewed games, so they can't sort further), PS user > Metacritic > Steam, and length
  helped most; leave-one-out error 0.72 -> 0.67 stars. Expect a narrow 2.5-4.0 spread.
- Cover art for the library comes through the same `art.wanted()` list, after the leaving games, so
  at 150 a run the library waits weeks for a first fill. The 2026-10-10 backfill ran `steam` once with
  the budget lifted (patch `art.settings`): 1,747 coverless library games down to 165, mostly old
  Atari/Antstream titles no store carries. Do the same after a big library jump.

## Played marks (`played.py`, ingest, steam and `played`)

- `played_mark` (source, key): `notes` = a folder of Markdown notes, one per game, `Type` + `Status`
  in the frontmatter (the owner's Obsidian Reading List, `Reading List/Media`; path in
  config.local.toml `[played] notes_dir`). `[played] types` = which Types are games,
  `[played.status]` maps Current/Finished/Dropped to playing/played/dropped (Not Started is skipped).
  Each import replaces every `notes` row; a missing folder keeps the last one. `stars` = the note's
  `[played] score_field` ("Score /5": star emoji or a digit), trains For you, never published.
- `manual` = `harbinger played "Title" <status>`, wins over the notes for that game; `unplayed`
  overrides a note, `auto` deletes the manual row. `[queue] beaten` counts as played (lowest).
- Strict matching only (no prefix/fuzzy): a wrong match would hide an unplayed game. Library rows
  take a title by `place()` then the strict rungs over the row keys; board rows by the Game Pass
  or PS Plus matcher. A note spelled unlike the game goes in `[played.same]` (local: the owner's
  own titles, 21 on 2026-10-10). First import: 222 game notes, 138 landed, the rest are games on
  no service or library (Switch, PS2...).
- Rows get `mark`. A playing game on your services joins the queue (model.md, Rules). Played and dropped keys join `beaten` (no leaver, queue or arrival push). The
  page hides played/dropped behind a "Games you've played" switch (board and Library, separate
  memory) and greys them; every mark shows a pill (`.mk`), except a played Library tile:
  dimmed, green border and green check (`.tile.played`, `.ck`; owner 2026-10-10), no leave halo. The unmatched list is printed by
  `played`, never written to the public JSON.

## Title matching (`titles.py`, every run)

`Matcher` resolves a title to a sheet key, rung by rung (`sheet.Index`): exact, compact (no
spaces), year dropped (either side), edition dropped (GOTY, Definitive, Remastered, ...), then for
loose sources a unique prefix that isn't a sequel number, then a typo (similarity >= 0.93). Keys
come from `sheet.norm()`: drops ™/®, folds accents, ø and curly apostrophes, writes roman numerals
as digits.

- **Steam is strict** (no prefix, no fuzzy): a wrong match hides a leaving game as "owned", which
  is worse than a miss. Learned from the first import (2026-10-09): prefix matched "Prince of
  Persia" to The Lost Crown and "Q.U.B.E." to Q.U.B.E. 2.
- Titles that resolve to a PC-only sheet game get method `pc only` (not an issue). The Matcher
  indexes those keys so they can be turned away instead of falling through to a similar console
  title. Exception, queue only (`Matcher.console_edition`): a plain PC-only title the console has as another
  edition ("Death Stranding", console Director's Cut) goes to that edition. Never for the forecast, where a PC
  leaver would read as the console game leaving. Scoping out PC took Steam from 477 to 430 matches (47 were PC-only Game Pass games).
- PSN purchases and discs (sources `psn`, `disc`) are matched strictly against both catalogues.
- **Preferred editions** (owner, 2026-10-09; `sheet.PREFERRED`: Remastered, Director's Cut). When a
  title fits several editions the preferred one wins ("Horizon Zero Dawn" -> Remastered), so its
  sheet hours are used. A strict source's plain copy doesn't own a preferred edition (Ghost of
  Tsushima disc, Steam Death Stranding), so the better version stays on the radar; the report
  doesn't list those as near misses. Where a Steam copy already is that edition, alias it in
  `[same]` (Wasteland 2, Cities: Skylines). Changed 7 matches when added.
- **Queue lookup** (`build._find`) falls back past the Matcher (word prefix either way, then a
  close spelling) but never across a sequel number and never to a `[different]` title. Before
  2026-10-09 "The Talos Principle 2" fell back to the 2014 original. An audit of all 771 matches
  then found no other sequel mixups; a year that is the title ("Car Mechanic Simulator 2021") is
  settled in `[different]`.
- Steam tools (public test, beta client, dedicated server, demo...) are never matched.
- `harbinger/titles.toml` (tracked, shared) settles the rest: `[same]` maps a title to a sheet
  title (or a list, for a forecast bundle), `[different]` blocks a match or a suggestion.
  `[hours]` gives researched hours to 100% for a game the sheets leave blank or don't list (Superball,
  not on the sheet: 3 h from TrueAchievements). It only fills a blank (`Context` patches sheet and PS
  Plus games, `confirmed_rows` the off-sheet ones); without hours a game stays off the board.
  `[first_party] playstation` lists Sony's own PS Plus games (model.md, PS Plus).
- `title_match.target` is the catalogue matched against: `xbox`, or `playstation` (your PS Plus
  tier's games, from Steam and from the Game Pass games). Cross-service matching is strict like
  Steam ("BLACK" prefix-matched Black Desert). An alias aimed at the other catalogue falls
  through and isn't reported missing. Game Pass games absent from PS Plus are normal, not issues.
- `reconcile()` rebuilds `title_match` (one row per outside title: source, key, rung,
  near-miss candidates) each run. `py -3.11 -m harbinger titles` lists loose matches, near
  misses and outside titles not on the sheet. First import: 127 issues, down to 1 (Superball,
  off the sheet on purpose) after the rules above and 50 corrections.
