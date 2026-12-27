#!/usr/bin/env python3
"""Invented rows only: never put a real export in this public repo."""
import datetime as dt, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tracker_core as c

T = dt.date(2030, 1, 10)
NOW = dt.datetime(2030, 1, 10, 17, tzinfo=dt.timezone.utc)
H = [['2030-01-02', 40], ['2030-01-07', 40], ['2030-01-09', 40]]


def run(ledger, feeds, jumbo=None, auctions=None):
    with tempfile.TemporaryDirectory() as d:
        for n, x in (('ledger', ledger), ('jumbo', jumbo or {}), ('auctions', auctions or {})):
            with open(d + '/' + n + '.jsonl', 'w') as f:
                for i, e in x.items():
                    f.write(json.dumps({'id': i, 'data': e, 'version': 3}) + '\n')
        for n, x in feeds.items():
            json.dump(x, open(d + '/' + n + '.json', 'w'))
        return c.plan(d, d, T, NOW)


def prices(**p):
    return {'prices': {'generated': '2030-01-10', 'prices': {k: {'market': v, 'low': 1} for k, v in p.items()}}}


row = {'kind': 'items', 'title': 'Box', 'history': H, 'market': 40, 'marketDate': '2030-01-09', 'owned': 2, 'paid': 50}
w, r = run({'a': row}, prices(a=41))
d = w['ledger/a']['data']
assert d['market'] == 41 and d['history'][-1] == ['2030-01-10', 41] and len(d['history']) == 4
assert set(d) == {'market', 'marketDate', 'history', 'low'} and r['portfolio'] == {'value': 82, 'paid': 50}

w, r = run({'a': dict(row, marketDate='2030-01-10')}, prices(a=99))
assert not w, 'a row already priced today is left alone'
w, r = run({'a': row}, prices(a=99))
assert [x['id'] for x in r['jumps']] == ['a'] and w['ledger/a']['data']['priceNote'] == 'unconfirmed'
w, r = run({'a': row}, prices(a=30))
assert [x['id'] for x in r['sealedDrops']] == ['a']
w, r = run({'a': row}, {'prices': dict(prices(a=30)['prices'], generated='2030-01-05')})
assert not w and 'prices' in r['staleFeeds'], 'a stale feed writes nothing'

slab = {'kind': 'singles', 'graded': True, 'rawOf': 'x', 'grader': 'BGS', 'grade': 9, 'history': [], 'title': 'S'}
f = {'pricecharting': {'generated': '2030-01-10', 'cards': {'x': {'psa9': 100}}},
     'graded': {'generated': '2030-01-10', 'cards': {'x': {'grades': {'bgs9': {'n': 5, 'median': 120}}}}}}
assert run({'s': slab}, f)[0]['ledger/s']['data']['market'] == 110
f['graded']['cards']['x']['grades']['bgs9']['median'] = 300
assert run({'s': slab}, f)[0]['ledger/s']['data']['market'] == 100, 'mixed-edition eBay median is ignored'

j = {'y1': {'year': 1, 'items': [{'id': 'j1', 'title': 'J', 'market': 5, 'history': [['2030-01-09', 5]], 'soldHistory': [[1, 2]]}]},
     'state': {'j1': 'own'}}
w, r = run({}, {'jumbo_prices': {'generated': '2030-01-10', 'items': {'j1': {'sealed': {
    'productId': 7, 'market': None, 'history': [['2030-01-09', 9], ['2030-01-10', 6]]}}}}}, j)
it = w['jumbo/y1']['data']['items'][0]
assert it['market'] == 5 and it['history'] == [['2030-01-09', 5], ['2030-01-10', 6]] and it['soldHistory'] == [[1, 2]]
assert 'jumbo/state' not in w and r['portfolio']['value'] == 5

au = {'111111111111': {'status': 'open', 'ends': '2030-01-08T00:00:00Z', 'url': 'https://www.ebay.com/itm/111111111111'},
      '222222222222': {'status': 'open', 'ends': '2030-01-08T00:00:00Z', 'url': 'https://www.ebay.com/itm/222222222222'},
      '333333333333': {'status': 'open', 'ends': '2030-02-08T00:00:00Z', 'url': 'https://www.ebay.com/itm/333333333333'}}
w, r = run({}, {'sold_prices': {'generated': '2030-01-10', 'items': {'111111111111': {'status': 'sold', 'final': 12.5, 'ship': None}}}}, None, au)
assert w == {'auctions/111111111111': {'version': 3, 'data': {'finalPrice': 12.5, 'status': 'ended'}}}
assert [x['id'] for x in r['auctionPages']] == ['222222222222']

led = {'n%03d' % n: {'kind': 'singles', 'title': 'Card ' + 'x' * 70, 'game': 'Pokémon · Set', 'target': 5} for n in range(40)}
w, r = run(led, {'wants_auto': {'generated': '2030-01-10', 'items': {'gone': {}}}, 'tracked': {}})
P = [json.loads(p) for p in r['syncParts']]
assert all(len(p) <= 650 for p in r['syncParts']) and sum(len(p['add']) for p in P) == 40
assert P[0]['part'] == '1/%d' % len(P) and sum((p['del'] for p in P), []) == ['gone'] and P[0]['add']['n000'][2] == 'Set'
print('tracker_core: all checks passed')
