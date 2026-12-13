# API Anything for the ledgers

Operations learned with [API Anything](https://github.com/goodnight000/api-anything) (MIT) for card and watch sites, run on GitHub Actions in local-only mode (nothing is sent to its shared catalog).

- `sites/` the learned operations (specs only: no cookies, no values). Copy into `~/.api-anything/sites` on the Mac mini to use the same ops there.
- `learn.sh` the capture / add commands. Run with the **API Anything learn** workflow (manual).
- `runs/` capture listings and call results from each run, for reviewing what a page loads.
- Reads only. Writes are never learned or allowed here.

**No TCGplayer.** Gaz paused automated TCGplayer collection on 2026-12-01 (its terms need permission; see BL_TCG in scripts/best_listings.py). The TCGplayer search learned on 2026-12-12 was removed on 2026-12-13; don't re-learn it.
