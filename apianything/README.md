# API Anything for the ledgers

Operations learned with [API Anything](https://github.com/goodnight000/api-anything) (MIT) for card and watch sites, run on GitHub Actions in local-only mode (nothing is sent to its shared catalog).

- `sites/` the learned operations (specs only: no cookies, no values). Copy into `~/.api-anything/sites` on the Mac mini to use the same ops there.
- `learn.sh` the capture / add commands. Run with the **API Anything learn** workflow (manual).
- `runs/` capture listings and call results from each run, for reviewing what a page loads.
- Reads only. Writes are never learned or allowed here.
