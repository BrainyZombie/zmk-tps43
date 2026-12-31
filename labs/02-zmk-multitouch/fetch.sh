#!/bin/bash
set -eu
cd "$(dirname "$0")"
while read -r name dir url rev; do
  repo=".local/zmk/$dir"
  if [[ ! -d $repo/.git ]]; then
    git init -q "$repo"
    git -C "$repo" remote add origin "$url"
  fi
  if ! git -C "$repo" cat-file -e "$rev^{commit}" 2>/dev/null; then
    git -C "$repo" fetch --depth=1 --no-tags origin "$rev"
  fi
  git -C "$repo" checkout -q --detach "$rev"
done <modules.lock
