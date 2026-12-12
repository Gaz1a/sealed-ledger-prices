# Listing risk (fake / scam score)

Every eBay listing in `ebay_sealed.json`, `ebay_wants.json`, `ebay_kanto.json`, `ebay_jumbo.json` and `flash.json` carries `risk: {score, band, flags}`, added by `scripts/listing_risk.py` right after each scan (offline, no API calls).

- Bands: 0-19 low, 20-49 medium, 50+ high. Each flag says why (fake words like proxy/orica/replica/"art card", resealed/weighed/mystery packs, off-platform payment, thin or new seller, sub-98% feedback, English sealed shipping from abroad, graded with no cert, price at half of market or less).
- For Claude tasks (Buy Hunter, auction scout, ledger recs): never recommend a **high** listing; show the flags next to any **medium** pick and say what to ask the seller (ready-to-send message). Low is not a guarantee: the NM photo check still applies to every raw card.
- Scoring comes from card-skill's fake checker (`scripts/vendor/fakecheck.py`, MIT, Jake Schincariol). Mild discounts are not flagged, since the scans hunt for them.
