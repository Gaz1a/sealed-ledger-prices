# CLAUDE.md: Gaz's card ledgers (sealed-ledger-prices)

Read this first in every Claude Code session. Gaz is not a developer: explain each step in one
plain line, ask before anything risky, and keep usage lean (Sonnet by default, Opus only for a
build that touches live money automation).

## What this repo is
GitHub Actions (86 workflows) fetch prices, scan eBay/TCGplayer/Goldin/Fanatics, photo-grade
listings and write JSON feeds. Paid Claude scheduled tasks read those feeds, make the judgment
calls, write the ledger artifacts' databases and send Gaz his emails. From Dec 13 2026 this repo is
owned from **Claude Code on Gaz's Mac mini**; the scheduled tasks keep only judgment work.

## Ledgers (claude.ai artifacts; their data stays in the artifact databases)
- Pokémon TCG Ledger: https://claude.ai/artifact/FVPT6SZibPj2BY8WchoFao
- Lorcana CWRrRXArmpbpEizqWP97Wb · Football D7zceJDAkVqxXqYKAcHmpd · Wrestling FMvA3FSj9JYMAB7CW97SUe

## Scheduled Claude tasks that read this repo (names as Gaz sees them)
- Pokémon ledger 1: Tracker (daily 8:47am PT) · 2: Buy hunter + daily email (10:22am PT)
- Pokémon ledger 3: Rip picks (1st and 15th) · 4: Audit (Mondays, self-improving script)
- Card ledgers 1+2: Weekly tracker and buys (Lorcana, Football, Wrestling; Sun 5:10pm PT)
- Card ledgers 4b: Monthly audit (2nd) · Football ledger 3: Kids pack scout (1st)
Their prompts are the spec for what each feed must contain. Never change a task prompt or a
workflow schedule without telling Gaz; small tuning (thresholds, weights) may apply automatically
but must be reported; big changes need his OK.

## Branches
- main: workflows, scripts, every feed (prices.json, verified.json, ebay_*.json, flash.json, cards/…)
- photos: photo-check results (checks.json + contact sheets) read by the Buy Hunter
- checks: Gaz's own listing checks (manual.json) from the ledger's Buy tab
- cards-ledgers: stale since Oct 1 2026 (its card feeds now live on main under cards/); leave it

## Rules that survive in every chat and task
- Purchases are logged in the main ledger by whichever chat Gaz reports them in, first thing.
- Never record card brand/digits or any address (record item price, shipping, tax only).
- Jumbo and every section are one ledger; features apply uniformly.
- Every listing a scout or scan recommends is also written to the ledger (auctions or recs),
  with target price, snipe price (auctions) and a direct TCGplayer link.
- Raw cards: Near Mint or Mint only, photo-checked; sealed: factory sealed, version/language checked.
- Scheduled tasks never use WebFetch (Firecrawl only). Functional design gains only (no looks-only).
- Every eBay listing in the scan outputs carries risk {score, band, flags} (docs/listing_risk.md):
  never recommend a high-risk one.

## How to change things safely
- Workflows that push: `git pull --rebase` first, push with `git -c push.negotiate=true push`.
- Additive and reversible: prove a new Action green and matching before trimming anything from a
  task prompt; run old and new in parallel one cycle. Never break the daily feed or nightly email.
- The repo is PUBLIC and tasks read feeds via raw.githubusercontent.com. Do not flip it private
  until every fetch (all branches, all task prompts) is rewired to authenticated and verified.

## Migration status (keep current)
- 2026-12-13: the one-off cloud migration build ran 6 minutes and changed nothing. Nothing has
  moved yet. Next: do the migration from Claude Code (see handoffs/2026-12-13_claude_to_claudecode.md).
- Repo still public; no feeds rewired.
- 2026-12-26: Gaz approved moving the Tracker's mechanical work into scripts/tracker_core.py, with a one-week
  side-by-side test (Dec 27 to Jan 2). It reads a private export and writes proposed changes to a local file; nothing
  runs it for real yet and the Tracker task is unchanged. scripts/tracker_shadow.py replays past days from git and
  compares. Dec 20-26 replay: 3,755 ledger prices the same, 8 different (booklets). Switching over needs Gaz's OK.
  Never commit an export, writes.json or review.json (they hold what Gaz paid; this repo is public).
- 2026-12-13: Mac mini morning timer on (see below). First full run Dec 14. GitHub's own schedules left as
  they are for a week. **Dec 20: compare** the two (on-time runs, failures, eBay searches used by the
  double runs), then decide with Gaz whether to remove the GitHub schedules.
- 2026-12-13: skipped tracker_ready.json (saving too small); Tracker anomaly guard unchanged. Open question
  for Gaz: do its Firecrawl product-page checks fall under the Dec 1 TCGplayer pause?

## Mac mini morning timer (mac/README.md)
- Starts, in order: prices 6:00am PT, then CardNexus, sealed, wants, jumbo (at least 3 min apart), flash
  7:05am (8:05 in summer). Photo check and Verify listings follow flash on their own.
- After each run it pushes timer_status.json (date, each job's start time and result, allOk). An old date
  means the morning run did not happen or could not publish.
- Log: ~/Library/Logs/sealed-ledger-timer.log (no alert on failure).
- **After a restart, log in before 6am**: the Mac does not log in by itself, and the timer only runs while
  Gaz is logged in (otherwise that day is skipped; GitHub's late schedules still run).

## Other tools on the Mac mini
- API Anything (apianything/, local-only, reads only): Goldin lot search learned on GitHub (no TCGplayer: paused Dec 1);
  eBay sold, Chrono24, WatchCharts, Fanatics need Gaz's home connection (see apianything/README.md).
- Codex runs the Daybook hunt in Gaz1a/watchworks-dial-archive (its AGENTS.md); not this repo.

## Changelog
- 2026-12-26 (Claude, chat) Added scripts/tracker_core.py, tracker_shadow.py, test_tracker_core.py (in the Tests workflow).
- 2026-12-23 (Claude, chat) Added 26 ledger rows that had a TCGplayer id but were missing from tracked.json (Base Set trainers/energy, dr-box, dragonite-v-box and others): the daily sync only adds ids starting w- or rp-, so rows with other prefixes must be added by hand. Also locked s-rayq-sir to 728061 (138/103 SIR).
- 2026-12-23 (Claude, chat) Task prompts changed with Gaz's OK: weekly card task must pass a count check; Buy Hunter no longer reads email (Deliveries task does).
- 2026-12-13 (Claude Code) Added the Mac mini morning timer (mac/); ran sealed, wants, flash and jumbo green after the eBay key fix.
- 2026-12-13 Removed API Anything's TCGplayer search (conflicted with the Dec 1 TCGplayer pause). Claude Code found the price feed lands after the Tracker's 8:47am run; timing fix in progress.
- 2026-12-13 Created (Claude, chat): consolidated rules, tasks, branches and migration plan.
