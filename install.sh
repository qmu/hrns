#!/bin/sh
# Install or update hrns from the latest GitHub release:
# The download is checked against the release's SHA256SUMS; the binary it replaces is kept as hrns.prev.
set -eu
case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) asset=hrns-macos-arm64 ;;
    Linux-aarch64 | Linux-arm64) asset=hrns-linux-arm64 ;;
    *) echo "No release build for $(uname -sm); build from source (see README)." >&2; exit 1 ;;
esac
for tool in curl gh awk; do
    command -v "$tool" >/dev/null || { echo "Required tool: $tool" >&2; exit 1; }
done
if command -v sha256sum >/dev/null; then
    hash_asset() { sha256sum "$1"; }
elif command -v shasum >/dev/null; then
    hash_asset() { shasum -a 256 "$1"; }
else
    echo "SHA-256 tool required" >&2
    exit 1
fi
repo=qmu/hrns
tag=$(GH_HOST=github.com gh release view --repo "github.com/$repo" --json tagName --jq .tagName)
printf '%s\n' "$tag" | awk 'NR != 1 || $0 !~ /^v[0-9]+[.][0-9]+[.][0-9]+$/ { bad=1 } END {exit (bad || NR != 1)}'
base=${HRNS_RELEASE_URL:-https://github.com/$repo/releases/download/$tag}
dest=${HRNS_INSTALL_DIR:-"$HOME/.local/bin"}
mkdir -p "$dest"
stage=$(mktemp -d "$dest/.hrns-install.XXXXXX")
trap 'rm -rf "$stage"' EXIT
for name in "$asset" SHA256SUMS; do
    curl --proto '=https' --proto-redir '=https' -fsSL -o "$stage/$name" "$base/$name"
done
expected=$(awk -v asset="$asset" '
    $2 == asset {
        count++
        if (NF != 2 || length($1) != 64 || $1 ~ /[^a-f0-9]/) invalid=1
        digest=$1
    }
    END { if (invalid || count != 1) exit 1; print digest }
' "$stage/SHA256SUMS")
actual=$(hash_asset "$stage/$asset")
[ "${actual%% *}" = "$expected" ]
GH_HOST=github.com gh attestation verify "$stage/$asset" --hostname github.com --repo "$repo" \
    --signer-workflow "$repo/.github/workflows/release.yml" --source-ref "refs/tags/$tag"
chmod 755 "$stage/$asset"
"$stage/$asset" --version
"$stage/$asset" --help > "$stage/help"
grep -Fq 'interactive interface' "$stage/help"
for name in hrns hrns.prev; do
    if [ -L "$dest/$name" ] || { [ -e "$dest/$name" ] && [ ! -f "$dest/$name" ]; }; then
        echo "Invalid installation target: $name" >&2
        exit 1
    fi
done
if [ -f "$dest/hrns" ] && ! cmp -s "$dest/hrns" "$stage/$asset"; then
    cp -p "$dest/hrns" "$stage/hrns.prev"
    mv -f "$stage/hrns.prev" "$dest/hrns.prev"
fi
mv -f "$stage/$asset" "$dest/hrns"
case ":$PATH:" in *":$dest:"*) ;; *) echo "Add $dest to PATH to run hrns." ;; esac
