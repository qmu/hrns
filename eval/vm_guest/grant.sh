#!/bin/zsh
# Only in the disposable, SIP-disabled guest. Bind grants to the signed runner.
set -euo pipefail
[[ $PWD == /Users/admin/bench/hrns-trial-<->-<->-<-> && $(id -u) == 501 ]] || exit 2
if [[ -x ./L3Probe ]]; then
    # Only L3 stages this probe. Set the default for new folders before
    # Canary starts. The probe still verifies the actual view and rows.
    /usr/bin/defaults write com.apple.finder FXPreferredViewStyle -string Nlsv
fi
db="/Library/Application Support/com.apple.TCC/TCC.db"
sudo -n test -f "$db"
app="$PWD/BenchRunner.app"
client=org.qmu.hrns.BenchRunner
codesign --verify --strict -R="identifier \"$client\"" "$app"
# Ad-hoc signatures prefix the designated cdhash requirement with "# ".
signature=$(codesign -dr - "$app" 2>&1)
req=$(print -r -- "$signature" | sed -En 's/^(# )?designated => //p')
[[ -n $req ]] || { print -u2 "Missing designated requirement: $app"; exit 1; }
print -r -- "$req" | csreq -r- -b BenchRunner.csreq
hex=$(od -An -v -tx1 BenchRunner.csreq | tr -d '[:space:]')
[[ -n $hex ]] || { print -u2 "Missing csreq: $app"; exit 1; }
for svc in kTCCServiceAccessibility kTCCServiceScreenCapture kTCCServiceListenEvent kTCCServicePostEvent; do
    print "Granting $svc for $client"
    result=$(sudo -n sqlite3 -bail -cmd '.timeout 5000' "$db" "
        INSERT OR REPLACE INTO access
          (service,client,client_type,auth_value,auth_reason,auth_version,csreq,flags,last_modified)
          VALUES ('$svc','$client',0,2,4,1,X'$hex',0,strftime('%s','now'));
        SELECT count(*) FROM access WHERE service='$svc' AND client='$client'
          AND client_type=0 AND auth_value=2 AND csreq=X'$hex';")
    [[ $result == 1 ]] || { print -u2 "Failed grant: $svc for $client"; exit 1; }
done
killall tccd || true
sudo -n killall tccd
# macOS asks again, in a front-most alert, before an app may bypass the private
# window picker (measured 2026-12-19: it took the front from the canary in every
# L3 trial). In this disposable guest record the approval a person gives with
# "Allow", for this runner only.
approvals="$HOME/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist"
mkdir -p "${approvals:h}"
# replayd uses a dictionary per identifier (bundle ID, app URL or executable path).
# A single NSDate at that key does not populate its last-alert timestamp.
stamp=$(date +%s)
/usr/local/bin/python3 capture_approval.py record "$stamp"
killall replayd 2>/dev/null || true
/usr/local/bin/python3 capture_approval.py check "$stamp"
