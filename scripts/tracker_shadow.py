#!/usr/bin/env python3
"""Side-by-side test: would tracker_core.py have recorded the same prices as the Claude Tracker task?

For each day it takes the feeds exactly as they stood in git when the Tracker started, rewinds a private ledger
export to the day before, runs tracker_core.plan and compares each price point with the one the Tracker saved.
Read-only. usage: tracker_shadow.py <export dir> <repo with history> --days 7 [--end YYYY-MM-DD] [--start-utc 16:49]
The report has no purchase prices, but keep it out of the public repo anyway.
"""
import argparse, datetime as dt, json, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tracker_core as core


def git(repo, *a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, check=True).stdout


def rewind(exp, out, day):
    t = day.isoformat()
    for col in ('ledger', 'jumbo', 'auctions'):
        with open(os.path.join(out, col + '.jsonl'), 'w', encoding='utf-8') as f:
            for r in core.load_export(os.path.join(exp, col + '.jsonl')).values():
                d = r['data']
                for e in ([d] if col == 'ledger' else d.get('items') or []):
                    for hk, mk, dk in (('history', 'market', 'marketDate'), ('cardHistory', 'cardMarket', 'cardMarketDate')):
                        if e.get(hk) and e[hk][-1][0] >= t:
                            e[hk] = [p for p in e[hk] if p[0] < t]
                            if e[hk]:
                                e[mk], e[dk] = e[hk][-1][1], e[hk][-1][0]
                f.write(json.dumps(r, ensure_ascii=False) + '\n')


def run(exp, repo, day, start):
    t, stamp = day.isoformat(), '%sT%s:00+00:00' % (day, start)
    ref = git(repo, 'rev-list', '-1', '--before=' + stamp, 'HEAD').strip()
    if not ref:
        sys.exit('git history does not reach back to ' + t)
    led = core.load_export(os.path.join(exp, 'ledger.jsonl'))
    jum = core.load_export(os.path.join(exp, 'jumbo.jsonl'))
    tmp = tempfile.mkdtemp()
    try:
        for n in core.FEEDS:
            try:
                open(os.path.join(tmp, n + '.json'), 'w').write(git(repo, 'show', '%s:%s.json' % (ref, n)))
            except subprocess.CalledProcessError:
                pass
        rewind(exp, tmp, day)
        writes, review = core.plan(tmp, tmp, day, dt.datetime.fromisoformat(stamp))
    finally:
        shutil.rmtree(tmp)
    res = {'day': t, 'same': 0, 'diff': [], 'onlyTracker': [], 'onlyScript': [], 'late': 0, 'jumboSame': 0, 'jumboDiff': []}
    mine, latest = {}, {}
    for k, w in writes.items():
        if k.startswith('ledger/'):
            for p in w['data'].get('history') or []:
                latest[k[7:]] = p
                if p[0] == t:
                    mine[k[7:]] = p[1]
    theirs = {i: p[1] for i, r in led.items() for p in r['data'].get('history') or [] if p[0] == t}
    for i in sorted(set(mine) | set(theirs)):
        if i not in mine and i in latest and any(
                p[0] == latest[i][0] and abs(p[1] - latest[i][1]) < .006 for p in led[i]['data']['history']):
            res['late'] += 1  # dated feed published later that day: same numbers, filled in on the next run
        elif i not in mine:
            res['onlyTracker'].append([i, theirs[i]])
        elif i not in theirs:
            res['onlyScript'].append([i, mine[i]])
        elif abs(mine[i] - theirs[i]) < .006:
            res['same'] += 1
        else:
            res['diff'].append([i, theirs[i], mine[i]])
    for k, w in writes.items():
        if not k.startswith('jumbo/'):
            continue
        now = {x['id']: x for x in jum[k[6:]]['data'].get('items') or []}
        for it in w['data']['items']:
            for hk in ('history', 'cardHistory'):
                a = {p[0]: p[1] for p in it.get(hk) or [] if p[0] >= (day - dt.timedelta(days=2)).isoformat()}
                b = {p[0]: p[1] for p in (now.get(it['id']) or {}).get(hk) or []}
                for d, v in a.items():
                    if d not in b or abs(b[d] - v) >= .006:
                        res['jumboDiff'].append([it['id'], hk, d, b.get(d), v])
                    else:
                        res['jumboSame'] += 1
    res['stale'], res['jumps'], res['drops'] = review['staleFeeds'], len(review['jumps']), len(review['sealedDrops'])
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('export')
    ap.add_argument('repo')
    ap.add_argument('--days', type=int, default=7)
    ap.add_argument('--end')
    ap.add_argument('--start-utc', default='16:49')
    ap.add_argument('--out')
    a = ap.parse_args()
    end = dt.date.fromisoformat(a.end) if a.end else dt.date.today()
    rows = [run(a.export, a.repo, end - dt.timedelta(days=n), a.start_utc) for n in range(a.days - 1, -1, -1)]
    if a.out:
        json.dump(rows, open(a.out, 'w'))
    for r in rows:
        print('%s same %d diff %d onlyTracker %d onlyScript %d late %d | jumbo same %d diff %d | jumps %d drops %d stale %s' % (
            r['day'], r['same'], len(r['diff']), len(r['onlyTracker']), len(r['onlyScript']), r['late'], r['jumboSame'],
            len(r['jumboDiff']), r['jumps'], r['drops'], ','.join(r['stale']) or '-'))
