# Morning timer (Mac mini)

Starts the price and eBay workflows each morning, since GitHub's schedules run hours late.
6:00am prices, then CardNexus, sealed, wants, jumbo (3 min apart); flash at 7:05am PT
(8:05am in summer). Photo check and Verify follow flash on their own.

- Installed copy: `~/sealed-ledger-timer/morning_timer.py` (copy again after editing)
- Timer: `~/Library/LaunchAgents/com.gaz1a.sealed-ledger-timer.plist`
- Log: `~/Library/Logs/sealed-ledger-timer.log`
- Report: `timer_status.json` on main, pushed after each run from the timer's own clone
  (`~/sealed-ledger-timer/status-repo`). An old date means no run, or it could not publish.
- Turn off: `launchctl bootout gui/$(id -u)/com.gaz1a.sealed-ledger-timer` and delete the plist

Install (the repo copy of the plist says `__HOME__` in place of the home folder):

    mkdir -p ~/sealed-ledger-timer && cp mac/morning_timer.py ~/sealed-ledger-timer/
    sed "s#__HOME__#$HOME#g" mac/com.gaz1a.sealed-ledger-timer.plist > ~/Library/LaunchAgents/com.gaz1a.sealed-ledger-timer.plist
    launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.gaz1a.sealed-ledger-timer.plist

Runs only while logged in. If asleep at 6:00 it runs on wake; if powered off or logged out, that day is skipped.
GitHub's own schedules stay on until at least 2026-12-20 for comparison.
