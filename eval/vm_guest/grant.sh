#!/bin/zsh
# Only in the disposable, SIP-disabled guest. Bind each grant to the copied code.
set -euo pipefail
[[ $PWD == /Users/admin/bench/hrns-trial-<->-<->-<-> && $(id -u) == 501 ]] || exit 2
db="/Library/Application Support/com.apple.TCC/TCC.db"
sudo -n test -f "$db"
grant() {
    local bin=$1 signature req hash hex svc result
    shift
    [[ -x $bin ]] || { print -u2 "Missing executable: $bin"; exit 1; }
    signature=$(codesign -dr - "$bin" 2>&1)
    req=$(print -r -- "$signature" | sed -n 's/^designated => //p')
    if [[ -z $req ]]; then
        hash=$(print -r -- "$signature" | sed -n 's/.*cdhash H"\([0-9a-fA-F]*\)".*/\1/p')
        [[ -n $hash ]] || { print -u2 "Missing cdhash: $bin"; exit 1; }
        req="cdhash H\"$hash\""
    fi
    hex=$(print -r -- "$req" | csreq -r- -b /dev/stdout | od -An -v -tx1 | tr -d '[:space:]')
    [[ -n $hex ]] || { print -u2 "Missing csreq: $bin"; exit 1; }
    for svc in kTCCServiceAccessibility kTCCServiceScreenCapture "$@"; do
        print "Granting $svc for $bin"
        result=$(sudo -n sqlite3 -bail -cmd '.timeout 5000' "$db" "
            INSERT OR REPLACE INTO access
              (service,client,client_type,auth_value,auth_reason,auth_version,csreq,flags,last_modified)
              VALUES ('$svc','$bin',1,2,4,1,X'$hex',0,strftime('%s','now'));
            SELECT count(*) FROM access WHERE service='$svc' AND client='$bin'
              AND client_type=1 AND auth_value=2 AND csreq=X'$hex';")
        [[ $result == 1 ]] || { print -u2 "Failed grant: $svc for $bin"; exit 1; }
    done
}
grant "$PWD/hrns" kTCCServiceListenEvent kTCCServicePostEvent
grant "$PWD/Ladder.app/Contents/MacOS/Ladder"
if [[ -d Canary.app ]]; then
    grant "$PWD/Canary.app/Contents/MacOS/Canary" kTCCServiceListenEvent
fi
killall tccd || true
sudo -n killall tccd
