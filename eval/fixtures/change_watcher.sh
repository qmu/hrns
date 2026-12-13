#!/bin/sh
# Read-only workspace watcher for native interrupt-redirect scenarios.
# Prints READY after the initial snapshot, then the changed paths and END on the
# first content change outside build output (target/) and top-level dot directories.
cd /w || exit 1
snap() { find . -type f ! -path './target/*' ! -path './.*' -exec sha256sum {} + 2>/dev/null | sort; }
snap > /tmp/a
echo READY
while :; do
  sleep 0.3
  snap > /tmp/b
  if ! cmp -s /tmp/a /tmp/b; then
    comm -3 /tmp/a /tmp/b | awk '{print $2}' | sed 's|^\./||' | sort -u
    echo END
    exit 0
  fi
done
