# Handoff to Claude Code on the Mac mini (2026-12-13)

## Did
- Wrote CLAUDE.md (rules, tasks, branches, migration status). The cloud migration build that was meant to do this ran at 18:00 UTC today, finished in 6 minutes and changed nothing.
- Earlier (Dec 11-12): listing risk score on every eBay scan (scripts/listing_risk.py); API Anything learn workflow (apianything/).

## Next, in this order (one per session is fine; tell Gaz in a line before each)
1. Check access: `gh auth status` and `gh repo view Gaz1a/sealed-ledger-prices --json viewerPermission` (expect ADMIN).
2. Migration, step 1 only: read the four Pokémon task prompts (Gaz can paste them, or use the claude.ai scheduled-task list), find the heaviest mechanical step still done inside a paid session (likely candidates: Tracker STEP 3 ledger price write-prep, STEP 7 sold-price matching, STEP 10 sync payload build; Buy Hunter STEP 2(b) TCGplayer cheapest-listing shortlist). Move it into a script + Action that writes a ready-made JSON; prove it green; then propose the prompt trim to Gaz (he applies it, or approves it).
3. Feed auth + private flip: only after every fetch in every task prompt and workflow (main, photos, checks) is authenticated and verified.
4. API Anything on the Mac (home connection): learn eBay sold, Chrono24, WatchCharts, Fanatics Collect search; save specs to apianything/sites/. Gaz clears any bot check himself in the login window.

## Questions for Gaz
- Which step to move first if the obvious one is risky to the nightly email.
