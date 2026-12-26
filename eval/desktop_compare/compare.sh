#!/bin/bash
# Compare two hrns builds on the live desktop tasks, one pass each, alternating.
#   bash eval/desktop_compare/compare.sh OLD_BINARY NEW_BINARY [LEVEL ...]
# Register the run and its pass conditions in docs/replan-ledger.md first.
# The Cloudflare login stays on this host; the guest never receives it.
set -u
W=$(builtin cd "$(dirname "$0")/../.." && pwd); H="$W/eval/desktop_compare"
[ $# -ge 2 ] || { sed -n 2,5p "$0"; exit 2; }
OLD=$1; NEW=$2; shift 2; [ $# -gt 0 ] || set -- L5 L7
builtin cd "$W" || exit 1
OUT="$W/.relay/compare-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$OUT"
secret(){ python3 -c "import json,os,sys;print(json.load(open(os.path.expanduser('~/.local/share/hrns-control/auth/cloudflare.json')))[sys.argv[1]])" "$1"; }
ACCOUNT=$(secret account_id) && HRNS_API_KEY=$(secret api_token) || { echo "Log in first: hrns control login-cloudflare"; exit 1; }
export HRNS_API_KEY
cp "$OLD" "$OUT/hrns-old" && cp "$NEW" "$OUT/hrns-new" || exit 1
shasum -a 256 "$OUT"/hrns-*
bad=0
for level in "$@"; do for build in old new; do
  free=$(df -g /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "$free" -ge 5 ] || { echo "LOW DISK, not measured"; exit 1; }
  quiet=0
  for _ in $(seq 480); do
    [ "$(sysctl -n vm.loadavg | awk '{print int($2)}')" -lt 8 ] && { quiet=1; break; }; sleep 15
  done
  [ $quiet = 1 ] || { echo "HOST BUSY, not measured: $level $build"; exit 2; }
  echo "START $level $build $(date +%T) load $(sysctl -n vm.loadavg)"
  before=$(ls -td eval/evidence/*/ | head -1); log="$OUT/$level-$build.log"
  python3 eval/vm_bench.py --live --config "$H/deepseek.json" --seed 42 --binary "$OUT/hrns-$build" --level "$level" >"$log" 2>&1; rc=$?
  run=$(ls -td eval/evidence/*/ | head -1)
  if [ "$run" = "$before" ]; then
    echo "== $level $build: no new run, exit $rc"; tail -3 "$log" | cut -c1-300
    bad=$((bad+1)); [ $bad -ge 2 ] && exit 1; continue
  fi
  echo "== $level $build exit $rc $run files with credentials: $(printf '%s\n%s\n' "$HRNS_API_KEY" "$ACCOUNT" | grep -rlF -f - "$run" | wc -l | tr -d ' ')"
  python3 "$H/summarize.py" "$run"
done; done
echo "DONE $(date +%T)"
