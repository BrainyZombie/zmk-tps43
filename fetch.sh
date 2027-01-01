#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p .work/zmk
while read -r name rev path url; do
    dir=".work/zmk/$path"
    if [[ ! -d "$dir/.git" ]]; then
        git init -q "$dir"
        git -C "$dir" remote add origin "$url"
    fi
    if ! git -C "$dir" rev-parse --verify HEAD >/dev/null 2>&1; then
        git -C "$dir" fetch -q --depth 1 --no-tags origin "$rev"
        git -C "$dir" checkout -q --detach FETCH_HEAD
    fi
    test "$(git -C "$dir" rev-parse HEAD)" = "$rev"
    if [[ "$name" != zmk ]]; then
        git -C "$dir" update-ref refs/heads/manifest-rev "$rev"
    fi
done < sources.lock
