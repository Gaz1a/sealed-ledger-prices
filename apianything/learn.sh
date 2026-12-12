#!/usr/bin/env bash
# Step 1: capture what each search page loads, so the right data request can be picked.
set -u
AA="npx -y api-anything@0.7.0"
mkdir -p apianything/runs
cap () { # name url example
  echo "== $1"
  timeout 240 $AA capture "$2" --example "$3" > "apianything/runs/cap_$1.json" 2> "apianything/runs/cap_$1.err" || echo "capture $1 failed ($?)"
  head -c 400 "apianything/runs/cap_$1.json"; echo
}
cap tcgplayer-search "https://www.tcgplayer.com/search/pokemon/product?q=umbreon%20ex%20161" "q=umbreon ex 161"
cap ebay-sold "https://www.ebay.com/sch/i.html?_nkw=umbreon+ex+161%2F131&LH_Sold=1&LH_Complete=1" "_nkw=umbreon ex 161/131"
cap goldin-search "https://goldin.co/buy?search=umbreon" "search=umbreon"
cap fanatics-search "https://www.fanaticscollect.com/search?query=umbreon" "query=umbreon"
cap pricecharting-search "https://www.pricecharting.com/search-products?q=umbreon+161&type=prices" "q=umbreon 161"
cap chrono24-search "https://www.chrono24.com/search/index.htm?query=rolex+1803" "query=rolex 1803"
cap watchcharts-search "https://watchcharts.com/watches?search=rolex%201803" "search=rolex 1803"
cap ebay-sold-watch "https://www.ebay.com/sch/i.html?_nkw=rolex+day-date+1803&LH_Sold=1&LH_Complete=1" "_nkw=rolex day-date 1803"
