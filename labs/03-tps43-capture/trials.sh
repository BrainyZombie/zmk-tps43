#!/bin/bash
# Bounded sequence of separate 12-second recordings with a transfer gap.
set -eu
cd "$(dirname "$0")"
source env.sh
case "$2" in 8|10|16) ;; *) exit 2;; esac
for ((i=1; i<=$3; ++i)); do
    file="results/hardware/$1-$i"
    python capture.py "run$2" -o "$file.wire" > "$file.log"
    python - "$file.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
print(sys.argv[1],r['states'],r['counts'],'partial lifts',len(r['partial_lifts']),flush=True)
PY
done
