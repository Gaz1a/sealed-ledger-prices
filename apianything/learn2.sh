#!/usr/bin/env bash
# Step 2: learn the reads that came through on GitHub (Goldin lot search).
set -u
export API_ANYTHING_PLAINTEXT=1
AA="npx -y api-anything@0.7.0"
R=apianything/runs
run () { echo "== $1"; shift; timeout 300 "$@" > "$R/$N.json" 2> "$R/$N.err"; echo "exit $?"; head -c 1500 "$R/$N.json"; echo; }
N=add_goldin_search run goldin $AA add goldin searchLots --trigger "https://goldin.co/buy?search={search}" \
  --example search=umbreon --example2 search=charizard --match host=d1wu47wucybvr3.cloudfront.net
N=call_goldin run call-goldin $AA call goldin searchLots search=gengar
N=ops run ops $AA ops
