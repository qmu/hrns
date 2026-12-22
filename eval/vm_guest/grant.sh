#!/bin/zsh
# Only in the disposable, SIP-disabled guest. Bind grants to signed code.
set -euo pipefail
[[ $PWD == /Users/admin/bench/hrns-trial-<->-<->-<-> && $(id -u) == 501 ]] || exit 2
if [[ -x ./L3Probe ]]; then
    if [[ ! -d ./DynamicFixture.app && ! -d ./ParityFixture.app && ! -d ./SteeringFixture.app && ${1:-} != L5 && ${1:-} != heldout_v1 ]]; then
        # Only L3 uses Finder. The probe verifies the actual view and rows.
        /usr/bin/defaults write com.apple.finder FXPreferredViewStyle -string Nlsv
    fi
fi
db="/Library/Application Support/com.apple.TCC/TCC.db"
sudo -n test -f "$db"
grant_services() {
    local app=$1 client=$2 client_type=$3
    local requirement="${app:t}.csreq" signature req hex svc result
    shift 3
    # Ad-hoc signatures prefix the designated cdhash requirement with "# ".
    signature=$(codesign -dr - "$app" 2>&1)
    req=$(print -r -- "$signature" | sed -En 's/^(# )?designated => //p')
    [[ -n $req ]] || { print -u2 "Missing designated requirement: $app"; exit 1; }
    print -r -- "$req" | csreq -r- -b "$requirement"
    hex=$(od -An -v -tx1 "$requirement" | tr -d '[:space:]')
    [[ -n $hex ]] || { print -u2 "Missing csreq: $app"; exit 1; }
    for svc in "$@"; do
        print "Granting $svc for $client"
        result=$(sudo -n sqlite3 -bail -cmd '.timeout 5000' "$db" "
            INSERT OR REPLACE INTO access
              (service,client,client_type,auth_value,auth_reason,auth_version,csreq,flags,last_modified)
              VALUES ('$svc','$client',$client_type,2,4,1,X'$hex',0,strftime('%s','now'));
            SELECT count(*) FROM access WHERE service='$svc' AND client='$client'
              AND client_type=$client_type AND auth_value=2 AND csreq=X'$hex';")
        [[ $result == 1 ]] || { print -u2 "Failed grant: $svc for $client"; exit 1; }
    done
}

app="$PWD/BenchRunner.app"
client=org.qmu.hrns.BenchRunner
codesign --verify --strict -R="identifier \"$client\"" "$app"
grant_services "$app" "$client" 0 kTCCServiceAccessibility kTCCServiceScreenCapture kTCCServiceListenEvent kTCCServicePostEvent
# L7, live R1 and held-out drive rows use HID input. Bind only Post Event to the
# standalone executable by absolute path (client_type 1) and its own code requirement.
if [[ -d ./ParityFixture.app || ( -d ./ReactionFixture.app && -x ./hrns ) ||
      ( ${1:-} == heldout_v1 && -x ./HeldoutProbe ) ]]; then
    [[ -f ./hrns && -x ./hrns && ! -L ./hrns ]]
    codesign --verify --strict "$PWD/hrns"
    grant_services "$PWD/hrns" "$PWD/hrns" 1 kTCCServicePostEvent
fi
killall tccd || true
sudo -n killall tccd
# macOS asks again, in a front-most alert, before an app may bypass the private
# window picker (measured 2026-12-19: it took the front from the canary in every
# L3 trial). In this disposable guest record the approval a person gives with
# "Allow", for this runner only.
approvals="$HOME/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist"
mkdir -p "${approvals:h}"
# Restore the three date-valued keys for the app path, executable and bundle ID.
stamp=$(date +%s)
/usr/local/bin/python3 capture_approval.py record "$stamp"
killall replayd 2>/dev/null || true
/usr/local/bin/python3 capture_approval.py check "$stamp"
