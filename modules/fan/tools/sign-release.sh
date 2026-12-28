#!/bin/bash
# Builds and signs a Fan Control release from Framey's repository: sign-release.sh fan-v1.2.3 KEY
# It only makes files in dist/. Uploading is a separate step, done by the owner.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: tools/sign-release.sh fan-v<version> <private-key-path>" >&2; exit 2; }
tag=$1 key=$(realpath "$2")
cd "$(dirname "$0")/.."
folder=$(git rev-parse --show-prefix)
tree=$tag:${folder%/}
rm -f dist/frame-fan.tar.gz dist/frame-fan.tar.gz.sig
version=$(git show "$tag:${folder}plugin.json" | python3 -I -c 'import json,sys;print(json.load(sys.stdin)["version"])')
[ "$tag" = "fan-v$version" ] || { echo "refused: the tag is $tag but plugin.json there says $version (expected fan-v$version)" >&2; exit 1; }
mkdir -p dist
git -C "$(git rev-parse --show-toplevel)" -c core.autocrlf=false -c core.eol=lf archive --format=tar --prefix=frame-fan/ --mtime="$(git log -1 --format=%cI "$tag")" "$tree" | gzip -n > dist/frame-fan.tar.gz
cr=$(tar -xOzf dist/frame-fan.tar.gz | tr -cd '\r' | wc -c)
[ "$cr" -eq 0 ] || { rm -f dist/frame-fan.tar.gz; echo "refused: the tarball has CR bytes (CRLF line endings); build the release from an LF tag" >&2; exit 1; }
ssh-keygen -Y sign -f "$key" -n framey-fan-release dist/frame-fan.tar.gz
signers=$(mktemp)
trap 'rm -f "$signers"' EXIT
git show "$tag:${folder}release-signing/allowed_signers" > "$signers"
ssh-keygen -Y verify -f "$signers" -I framey-release -n framey-fan-release -s dist/frame-fan.tar.gz.sig < dist/frame-fan.tar.gz
echo "sha256:$(sha256sum dist/frame-fan.tar.gz | cut -d" " -f1)"
echo "To publish: create release v$version in chaosfox26/frame-fan (where headsets look), then in $(pwd):"
echo "gh release upload v$version dist/frame-fan.tar.gz dist/frame-fan.tar.gz.sig --repo chaosfox26/frame-fan"
