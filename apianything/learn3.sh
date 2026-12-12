#!/usr/bin/env bash
# Step 3: fix TCGplayer's recipe (product list), trim Goldin to the fields the ledger uses.
set -u
export API_ANYTHING_PLAINTEXT=1
AA="npx -y api-anything@0.7.0"
R=apianything/runs
run () { echo "== $N"; timeout 300 "$@" > "$R/$N.json" 2> "$R/$N.err"; echo "exit $?"; head -c 1500 "$R/$N.json"; echo; }
N=add_tcgplayer_search run $AA add tcgplayer searchProducts --trigger "https://www.tcgplayer.com/search/pokemon/product?q={q}" \
  --example "q=umbreon ex 161" --example2 "q=gyarados 130" --match host=mp-search-api.tcgplayer.com \
  --extract "results[0].results" \
  --pick "productId,name=productName,set=setName,number=customAttributes.number,rarity=rarityName,market=marketPrice,lowest=lowestPrice,lowestShipped=lowestPriceWithShipping,listings=totalListings,urlName=productUrlName"
N=add_goldin_search run $AA add goldin searchLots --trigger "https://goldin.co/buy?search={search}" \
  --example search=umbreon --example2 search=charizard --match host=d1wu47wucybvr3.cloudfront.net \
  --extract "searchalgolia.lots" \
  --pick "title,price=current_price,bids=number_of_bids,ends=end_timestamp,status,lot=lot_number,auction=auction_type,premiumPct=buyer_premium,slug=meta_slug"
N=call_tcgplayer run $AA call tcgplayer searchProducts "q=mew ex 151"
N=call_goldin run $AA call goldin searchLots search=gyarados
N=sites run $AA sites
N=verify run $AA verify --user
