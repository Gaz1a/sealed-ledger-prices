#!/usr/bin/env bash
# Step 2: learn the reads that came through on GitHub (Goldin lot search, TCGplayer search).
set -u
export API_ANYTHING_PLAINTEXT=1
AA="npx -y api-anything@0.7.0"
R=apianything/runs
run () { echo "== $1"; shift; timeout 300 "$@" > "$R/$N.json" 2> "$R/$N.err"; echo "exit $?"; head -c 1500 "$R/$N.json"; echo; }
N=add_goldin_search run goldin $AA add goldin searchLots --trigger "https://goldin.co/buy?search={search}" \
  --example search=umbreon --example2 search=charizard --match host=d1wu47wucybvr3.cloudfront.net
N=add_tcgplayer_search run tcgplayer $AA add tcgplayer searchProducts --trigger "https://www.tcgplayer.com/search/pokemon/product?q={q}" \
  --example "q=umbreon ex 161" --example2 "q=gyarados 130" --match host=mp-search-api.tcgplayer.com
N=call_goldin run call-goldin $AA call goldin searchLots search=gengar
N=call_tcgplayer run call-tcgplayer $AA call tcgplayer searchProducts "q=mew ex 151"
N=ops run ops $AA ops
