#!/bin/sh
# Install the verified Full build and retain the executable it replaces.
set -eu
cd "$(dirname "$0")/.."
git diff --quiet HEAD -- || { echo "Commit tracked changes before recording an install." >&2; exit 1; }
test -z "$(git ls-files --others --exclude-standard -- src lua Cargo.toml Cargo.lock build.rs)" || {
    echo "Untracked build inputs would make the install receipt inaccurate." >&2; exit 1;
}
revision=$(git rev-parse HEAD)
dest=${HRNS_INSTALL_DIR:-"$HOME/.local/bin"}
receipts=${HRNS_INSTALL_RECEIPTS:-"$HOME/.local/share/hrns-installs"}
mkdir -p "$dest" "$receipts"
stage=$(mktemp -d "$dest/.hrns-install.XXXXXX")
trap 'rm -rf "$stage"' EXIT
cargo build --release --all-features
binary=${CARGO_TARGET_DIR:-target}/release/hrns
"$binary" --help > "$stage/help"
grep -q 'interactive interface' "$stage/help"
install -m 755 "$binary" "$stage/hrns"
digest=$(shasum -a 256 "$stage/hrns" | awk '{print $1}')
printf '%s %s %s\n' "$revision" "$digest" "$(uname -sm)" > "$stage/receipt"
install -m 644 "$stage/receipt" "$receipts/$digest.txt"
if [ -f "$dest/hrns" ] && ! cmp -s "$dest/hrns" "$stage/hrns"; then
    cp -p "$dest/hrns" "$stage/hrns.prev"
    mv -f "$stage/hrns.prev" "$dest/hrns.prev"
fi
mv -f "$stage/hrns" "$dest/hrns"
cat "$receipts/$digest.txt"
