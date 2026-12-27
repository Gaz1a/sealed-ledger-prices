#!/usr/bin/env python3
"""Mechanical half of the Pokemon Tracker task: prices, slabs, jumbo, sold matching, portfolio, sync payload.

It never talks to the ledger. It reads a private export plus the public feeds and writes two files:
  writes.json  proposed field changes, {"collection/doc": {"version": v, "data": {field: value}}}
  review.json  the few rows that need judgement or a page check, plus counts and stale feeds
Exports contain what Gaz paid. NEVER commit an export, writes.json or review.json: this repo is public.

usage: tracker_core.py <export dir> <feeds dir> <out dir> [--today YYYY-MM-DD] [--now ISO]
<export dir> holds ledger.jsonl, jumbo.jsonl, auctions.jsonl (one {"id","data","version"} per line).
"""
import argparse, datetime as dt, hashlib, json, os, re, statistics

TRENDS = 'Cardmarket trend'
JSRC = 'Cardmarket trend (EUR converted at the file fx), unverified, not a sold price'


def load_export(path):
    """<name>.jsonl, or a folder <name>/ with one JSON file per document."""
    out, folder = {}, path[:-6]
    if not os.path.exists(path) and os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            if f.endswith('.json'):
                d = json.load(open(os.path.join(folder, f), encoding='utf-8'))
                wrapped = isinstance(d.get('data'), dict) and ('version' in d or 'id' in d)
                out[f[:-5]] = dict(d, id=f[:-5]) if wrapped else {'id': f[:-5], 'data': d}
        return out
    for line in open(path, encoding='utf-8'):
        if line.strip():
            r = json.loads(line)
            if 'id' in r and isinstance(r.get('data'), dict):
                out[r['id']] = r
    return out


def feed(d, name):
    try:
        return json.load(open(os.path.join(d, name + '.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def age_days(stamp, today):
    try:
        return (today - dt.date.fromisoformat(str(stamp)[:10])).days
    except ValueError:
        return 999


def generated(f):
    """Newest date a feed vouches for. sv151_history has no stamp, so its last full row counts."""
    if f.get('generated'):
        return f['generated']
    days = [r['date'] for r in f.get('history', []) if isinstance(r, dict) and r.get('date')]
    return max(days) if days else ''


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def with_point(hist, day, price):
    """Append [day, price]; if the day is already there keep the point that was recorded first."""
    hist = list(hist or [])
    return hist if any(p[0] == day for p in hist) else hist + [[day, price]]


def merge(hist, extra):
    have = {p[0]: p for p in hist or []}
    for p in extra or []:
        if num(p[1]):
            have.setdefault(p[0], [p[0], p[1]])
    return [have[k] for k in sorted(have)]


def price_on(hist, day):
    past = [p for p in hist or [] if p[0] <= day and num(p[1])]
    return past[-1][1] if past else None


def change7(entry):
    vals = [(entry.get(s) or {}).get('change7d') for s in ('cm', 'tcg')]
    return [v for v in vals if num(v)]


def ledger_prices(led, prices, cnx, today, review):
    t, w = today.isoformat(), {}
    cnx_items = (cnx or {}).get('items', {})
    for i, r in led.items():
        e, f = r['data'], prices.get(i)
        # slabs and the hand-fed rows have their own rules
        if not f or not num(f.get('market')) or e.get('graded') or e.get('marketDate') == t:
            continue
        new, hist = f['market'], e.get('history') or []
        old = hist[-1][1] if hist and num(hist[-1][1]) else None
        w[i] = {'market': new, 'marketDate': t, 'history': with_point(hist, t, new)}
        if num(f.get('low')):
            w[i]['low'] = f['low']
        if old and max(old, new) >= 5 and abs(new - old) / old > .5:
            c = cnx_items.get(i) or {}
            ch, up = change7(c), new > old
            tm = (c.get('tcg') or {}).get('marketValue')
            if any((v > 0) == up and abs(v) >= 10 for v in ch) or (num(tm) and abs(tm - new) <= .15 * new):
                w[i]['priceNote'] = 'jump corroborated by CardNexus'
            elif len(ch) == 2 and all(abs(v) <= 5 for v in ch):
                w[i]['priceNote'] = 'likely stale earlier point, not a real move'
            else:
                w[i]['priceNote'] = 'unconfirmed'
                review['jumps'].append({'id': i, 'title': e.get('title'), 'from': old, 'to': new,
                                        'pid': f.get('productId')})
        if e.get('kind') == 'items' and new >= 20:
            before = price_on(hist, (today - dt.timedelta(days=3)).isoformat())
            if before and new <= before * .95:
                review['sealedDrops'].append({'id': i, 'title': e.get('title'), 'from': before, 'to': new,
                                              'pid': f.get('productId')})
    review['jumps'].sort(key=lambda x: -abs(x['to'] - x['from']))
    review['sealedDrops'].sort(key=lambda x: x['to'] - x['from'])
    return w


def slab_price(e, pc, graded, auction):
    raw, g, grader = e.get('rawOf'), float(e.get('grade') or 0), (e.get('grader') or '').lower()
    card = ((pc or {}).get('cards') or {}).get(raw) or {}
    key = grader + '10' if g == 10 else {9.5: 'psa9_5', 9: 'psa9', 8.5: 'psa8', 8: 'psa8', 7.5: 'psa7', 7: 'psa7'}.get(g)
    p = card.get(key) if key else None
    label = ('%g' % g).replace('.', '')
    eb = ((((graded or {}).get('cards') or {}).get(raw) or {}).get('grades') or {}).get(grader + label) or {}
    au = ((auction or {}).get('market') or {}).get('%s|%s %g' % (raw, grader.upper(), g)) or {}
    en, an = eb.get('n') or eb.get('count'), au.get('n')
    ebay = eb.get('median') if (en or 0) >= 3 else None
    auc = au.get('med') if (an or 0) >= 3 else None
    mixed = bool(num(p) and num(ebay) and ebay > 1.5 * p)
    used = [p] if mixed else [x for x in (p, ebay, auc) if num(x)]
    names = []
    if num(p):
        names.append('PriceCharting Grade %g' % g)
    if num(ebay) and not mixed:
        names.append('eBay %s %g sold (n %d)' % (grader.upper(), g, en))
    if num(auc) and not mixed:
        names.append('Goldin/Fanatics (n %d)' % an)
    if mixed:
        names.append('eBay median ignored: over 1.5x, may mix editions')
    return (round(statistics.median(used), 2) if used else None), ' + '.join(names), \
        {'pc': p, 'ebay': ebay, 'auction': auc, 'n': {'ebay': en, 'auction': an}}


def special_rows(led, feeds, today, review):
    t, w = today.isoformat(), {}
    sv = feeds.get('sv151_history')
    if sv and 'h-sv151' in led:
        full = [r for r in sv['history'] if r.get('partial') is not True and num(r.get('total'))]
        if full:
            last = full[-1]
            w['h-sv151'] = {'market': last['total'], 'marketDate': last['date'],
                            'history': merge(led['h-sv151']['data'].get('history'), [[r['date'], r['total']] for r in full]),
                            'priceNote': 'Sum of TCGplayer market for all lines of the English SV 151 master set '
                                         '(%s lines priced, %s gaps); not sold-verified' % (last.get('linesPriced'), last.get('gaps'))}
    for i, r in ((feeds.get('h_manual_pc_prices') or {}).get('rows') or {}).items():
        if i in led and num(r.get('grade9')):
            hist = merge(led[i]['data'].get('history'), r.get('history'))
            w[i] = {'market': r['grade9'], 'marketDate': max(p[0] for p in hist), 'history': hist}
            if r.get('label'):
                w[i]['priceNote'] = r['label']
    bp = (feeds.get('booklet_prices') or {}).get('items', {})
    trend = {d.get('id'): d.get('trendUSD') for d in ((feeds.get('booklets') or {}).get('decks') or {}).values()}
    for i, r in led.items():
        e = r['data']
        if i != 'h-gengar-deck' and not i.startswith('bk-'):
            continue
        # soldMarket is only read here: new sold comps are matched by a person or Claude (lots, open decks)
        m, note = e.get('soldMarket'), None
        if not num(m):
            m = trend.get(e.get('cardmarketId'))
            if not num(m):
                m = ((bp.get(i) or {}).get('englishProxy') or {}).get('usd')
            note = 'English booklet Cardmarket trend used as a proxy; Portuguese Devir version has no listing price'
        if num(m):
            w[i] = {'market': m, 'marketDate': t, 'history': with_point(e.get('history'), t, m)}
            if note:
                w[i]['priceNote'] = note
    for i, r in led.items():
        e = r['data']
        if e.get('graded') is not True:
            continue
        m, src, parts = slab_price(e, feeds.get('pricecharting'), feeds.get('graded'), feeds.get('auction_sheet'))
        if m is None:
            review['slabsNoSource'].append({'id': i, 'title': e.get('title')})
            continue
        w[i] = {'market': m, 'marketDate': t, 'history': with_point(e.get('history'), t, m),
                'priceSource': src, 'priceSources': dict(parts, date=t)}
    return w


def thin(hist, today):
    cut = (today - dt.timedelta(days=30)).isoformat()
    return [p for n, p in enumerate(hist or [])
            if n == 0 or p[0] >= cut or dt.date.fromisoformat(p[0]).weekday() == 0]


def jumbo(docs, jp, cm, today):
    """Whole-document writes for year docs that change. Owned/wanted state is never touched."""
    w, cmi = {}, (cm or {}).get('items', {})
    for doc, r in docs.items():
        if doc == 'state' or not isinstance(r['data'].get('items'), list):
            continue
        items = json.loads(json.dumps(r['data']['items']))
        for it in items:
            f, c = jp.get(it['id']) or {}, cmi.get(it['id']) or {}
            for part, ck, mk, dk, hk, ik, sk, setk, pk in (
                    ('sealed', 'sealed', 'market', 'marketDate', 'history', 'sealedId', 'priceSource', 'sealedSet', 'sealedProblem'),
                    ('card', 'jumbo', 'cardMarket', 'cardMarketDate', 'cardHistory', 'cardId', 'cardPriceSource', 'cardSet', 'cardProblem')):
                s = f.get(part) or {}
                if s.get('productId'):
                    it[ik] = s['productId']
                if s.get('history'):
                    it[hk] = merge(it.get(hk), s['history'])
                if num(s.get('market')):
                    it[mk], it[dk], it[sk] = s['market'], s.get('date'), s.get('source')
                    if isinstance(it.get('soldEstimate'), dict):
                        it['soldEstimate'].pop(part, None)
                if f.get(setk):
                    it[setk] = {k: v for k, v in f[setk].items() if k != 'byId'}
                est, tr = (it.get('soldEstimate') or {}).get(part) or {}, (c.get(ck) or {}).get('trendUSD')
                if not num(s.get('market')):
                    if it.get(mk) is None and num(est.get('price')):
                        it[mk], it[dk] = est['price'], est.get('date')
                    elif num(tr) and (it.get(mk) is None or str(it.get(sk) or '').startswith(TRENDS)):
                        it[mk], it[dk], it[sk] = tr, str(cm.get('generated'))[:10], JSRC
                if num(it.get(mk)) and it.get(pk):
                    it[pk] = None
        if items == r['data']['items']:
            continue
        new = dict(r['data'], items=items)
        if len(json.dumps(new, separators=(',', ':'), ensure_ascii=False).encode()) > 250000:
            for it in items:
                it['history'], it['cardHistory'] = thin(it.get('history'), today), thin(it.get('cardHistory'), today)
        w[doc] = {'items': items}
    return w


def sold_log(auctions, sold, results, now, review):
    w, items, res = {}, (sold or {}).get('items', {}), (results or {}).get('results', {})
    for i, r in auctions.items():
        a = r['data']
        if a.get('status') != 'open' or not a.get('ends'):
            continue
        try:
            end = dt.datetime.fromisoformat(str(a['ends']).replace('Z', '+00:00'))
        except ValueError:
            continue
        if end.tzinfo is None:
            end = end.replace(tzinfo=dt.timezone.utc)
        hours, tries = (now - end).total_seconds() / 3600, a.get('tries') or 0
        if hours <= 0:
            continue
        if a.get('source') in ('goldin', 'fanatics') or i.startswith(('goldin-', 'fanatics-')):
            x = res.get(a.get('url')) or {}
            if x.get('status') == 'sold' and num(x.get('hammer')):
                w[i] = {'finalPrice': x['hammer'], 'status': 'ended'}
                if num(x.get('bids')):
                    w[i]['bids'] = x['bids']
            elif x.get('status') == 'unsold':
                w[i] = {'status': 'nosale'}
            elif hours > 48:
                w[i] = {'tries': tries + 1, **({'status': 'hidden'} if tries + 1 >= 5 else {})}
            continue
        m = re.search(r'/itm/(?:[^/?]+/)?(\d{9,})', a.get('url') or '')
        x = items.get(i) or (items.get(m.group(1)) if m else None) or {}
        if x.get('status') == 'sold' and num(x.get('final')):
            w[i] = {'finalPrice': x['final'], 'status': 'ended'}
            if num(x.get('ship')):
                w[i]['ship'] = x['ship']
        elif x.get('status') == 'nosale':
            w[i] = {'status': 'nosale'}
        elif hours > 24:
            review['auctionPages'].append({'id': i, 'title': a.get('title'), 'url': a.get('url'),
                                           'recommended': bool(a.get('recommended')), 'tries': tries})
    review['auctionPages'].sort(key=lambda x: not x['recommended'])
    return w


def portfolio(led, jdocs):
    value = paid = 0
    for r in led.values():
        e = r['data']
        n, p = e.get('owned') or 0, e.get('paid') or 0
        if n > 0:
            paid += p
            value += n * e['market'] if num(e.get('market')) else p
    state = (jdocs.get('state') or {}).get('data', {})
    for r in jdocs.values():
        for it in r['data'].get('items') or []:
            if state.get(it['id']) == 'own' and not it.get('ledgerId') and num(it.get('market')):
                value += it['market']
    return {'value': round(value, 2), 'paid': round(paid, 2)}


def movers(led, today):
    out, day = [], (today - dt.timedelta(days=7)).isoformat()
    for i, r in led.items():
        e = r['data']
        m, old = e.get('market'), price_on(e.get('history'), day)
        if e.get('moverMute') or e.get('marketDate') != today.isoformat() or not num(m) or not old or max(m, old) < 5:
            continue
        note, pct = str(e.get('priceNote') or ''), (m / old - 1) * 100
        if abs(pct) >= 15 and not note.startswith(('likely stale', 'drop unconfirmed')):
            out.append({'id': i, 'title': e.get('title'), 'from': old, 'to': m, 'pct': round(pct, 1),
                        'unconfirmed': note == 'unconfirmed'})
    return sorted(out, key=lambda x: -abs(x['to'] - x['from']))[:8]


def sync_parts(led, state, wants, tracked, today, now_pt, review):
    W = {}
    for i, r in led.items():
        e = r['data']
        goal = e.get('maxQty') or (e.get('suggestQty') if (e.get('suggestQty') or 0) > 1 else 1)
        if (e.get('owned') or 0) >= goal or e.get('status') in ('skip', 'sold', 'hold', 'owned') \
                or i.startswith('rp-') or e.get('rpick') is True:
            continue
        W[i] = ['s' if e.get('kind') == 'items' else 'n', e.get('title') or i,
                re.sub(r'^Pok[eé]mon · ', '', e.get('game') or ''), e.get('target') if num(e.get('target')) else None]
    for k, v in state.items():
        if v == 'want':
            W['jumbo-' + k] = ['s', k, '', None]
    R = (wants or {}).get('items', {})

    def h(ids):
        return hashlib.md5(','.join(sorted(ids)).encode()).hexdigest()[:8]

    def moved(i):
        a, b = W[i][3], R[i].get('target')
        return (a is None) != (b is None) or (a is not None and abs(a - b) > .1 * abs(b))
    new = [i for i in W if i not in R or (R[i].get('cond') != 'nm') != (W[i][0] == 's')]
    new_only = {i: W[i] for i in new}
    add = dict(new_only, **{i: W[i] for i in W if i in R and i not in new_only and moved(i)})
    pids = {str((v or {}).get('productId')) for v in tracked.values() if isinstance(v, dict)}
    tr = {i: [int(r['data']['tcgProductId']), r['data'].get('title') or i, None] for i, r in led.items()
          if i.startswith(('w-', 'rp-')) and str(r['data'].get('tcgProductId') or '').isdigit()
          and i not in tracked and str(r['data']['tcgProductId']) not in pids}
    head = {'v': 3, 'date': today.isoformat(), 'batch': now_pt, 'part': '00/00', 'base': h(R), 'chk': h(W), 'n': len(W)}

    def dump(x):
        return json.dumps(x, separators=(',', ':'), ensure_ascii=False)

    def build(add):
        jobs = [('add', i, v) for i, v in add.items()] + [('del', i, None) for i in sorted(set(R) - set(W))] \
            + [('tr', i, v) for i, v in tr.items()]
        parts, cur = [], dict(head, add={}, tr={})
        cur['del'] = []
        for kind, i, v in jobs:
            for attempt in (0, 1):
                nxt = json.loads(json.dumps(cur))
                if kind == 'del':
                    nxt['del'].append(i)
                else:
                    v = [x[:60] if isinstance(x, str) else x for x in v]
                    nxt[kind][i] = v
                if len(dump(nxt)) <= 650 or attempt:
                    cur = nxt
                    break
                parts.append(cur)
                cur = dict(head, add={}, tr={})
                cur['del'] = []
        parts.append(cur)
        for n, p in enumerate(parts, 1):
            p['part'] = '%d/%d' % (n, len(parts))
        return [dump(p) for p in parts]
    parts = build(add)
    if len(parts) > 25:
        parts = build(new_only)
    review['sync'] = {'wants': len(W), 'added': len(add), 'removed': len(set(R) - set(W)), 'newTracked': sorted(tr)}
    return parts if len(parts) <= 25 else []


FEEDS = ('prices cardnexus pricecharting graded auction_sheet sv151_history h_manual_pc_prices booklets booklet_prices '
         'jumbo_prices cardmarket_jumbo wants_auto tracked sold_prices auction_results').split()
UNDATED = {'tracked', 'auction_results'}


def plan(exp, feeds_dir, today, now):
    led, jd, au = (load_export(os.path.join(exp, n + '.jsonl')) for n in ('ledger', 'jumbo', 'auctions'))
    review = {k: [] for k in ('jumps', 'sealedDrops', 'slabsNoSource', 'auctionPages', 'staleFeeds')}
    feeds = {}
    for n in FEEDS:
        f = feed(feeds_dir, n)
        if f is not None and n not in UNDATED and age_days(generated(f), today) > (7 if n == 'auction_sheet' else 3):
            review['staleFeeds'].append(n)
            f = None
        elif f is None:
            review['staleFeeds'].append(n + ' (missing)')
        feeds[n] = f
    lw = ledger_prices(led, (feeds['prices'] or {}).get('prices', {}), feeds['cardnexus'], today, review)
    lw.update(special_rows(led, feeds, today, review))
    jw = jumbo(jd, (feeds['jumbo_prices'] or {}).get('items', {}), feeds['cardmarket_jumbo'], today)
    aw = sold_log(au, feeds['sold_prices'], feeds['auction_results'], now, review)
    for docs, w in ((led, lw), (jd, jw), (au, aw)):
        for i, d in w.items():
            docs[i]['data'] = dict(docs[i]['data'], **d)
    writes = {}
    for col, docs, w in (('ledger', led, lw), ('jumbo', jd, jw), ('auctions', au, aw)):
        for i, d in w.items():
            writes['%s/%s' % (col, i)] = {'version': docs[i].get('version'), 'data': d}
    pt = now.astimezone(__import__('zoneinfo').ZoneInfo('America/Los_Angeles')).strftime('%Y%m%d-%H%M')
    parts = []
    if feeds['wants_auto'] is not None and feeds['tracked'] is not None:
        parts = sync_parts(led, (jd.get('state') or {}).get('data', {}), feeds['wants_auto'], feeds['tracked'], today, pt, review)
    review.update(date=today.isoformat(), portfolio=portfolio(led, jd), movers=movers(led, today), syncParts=parts,
                  counts={'ledger': len(lw), 'jumbo': len(jw), 'auctions': len(aw)},
                  unpriced=sum(1 for r in led.values() if not num(r['data'].get('market'))))
    return writes, review


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('export')
    ap.add_argument('feeds')
    ap.add_argument('out')
    ap.add_argument('--today')
    ap.add_argument('--now')
    a = ap.parse_args()
    now = dt.datetime.fromisoformat(a.now.replace('Z', '+00:00')) if a.now else dt.datetime.now(dt.timezone.utc)
    pt_day = now.astimezone(__import__('zoneinfo').ZoneInfo('America/Los_Angeles')).date()
    day = dt.date.fromisoformat(a.today) if a.today else pt_day
    writes, review = plan(a.export, a.feeds, day, now)
    os.makedirs(a.out, exist_ok=True)
    for n, x in (('writes', writes), ('review', review)):
        json.dump(x, open(os.path.join(a.out, n + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in review.items()}, ensure_ascii=False))
