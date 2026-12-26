#!/bin/sh
# Judge several decoders, 6 at a time, a line each; for one that fails also the end of its output:
#   trial/run.sh name...        T=40 trial/run.sh name...  shows 40 lines of it
cd "$(dirname "$0")"; mkdir -p build
export T="${T:-25}"
printf '%s\n' "$@" | nice xargs -P 6 -I{} sh -c 'python3 judge.py {} 9000 > build/{}.txt 2>&1
  printf "%-20s %s\n%s" {} "$(grep "^sigrok:" build/{}.txt || echo "no verdict")
" "$(grep -q "^sigrok: PASS" build/{}.txt || tail -$T build/{}.txt | cut -c1-140 | sed "s/$/ /"; echo)"'
