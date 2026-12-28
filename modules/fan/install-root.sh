#!/bin/bash
[ "$#" = 2 ] && [ "$1" = --signer-fp ] && [[ "$2" =~ ^SHA256:[A-Za-z0-9+/]{43}$ ]] || { echo "usage: install-root.sh --signer-fp SHA256:<fingerprint>" >&2; exit 2; }
[ -n "$FRAME_FAN_LOCKED" ] || { umask 077; chmod 600 /run/frame-fan.lock 2>/dev/null; FRAME_FAN_LOCKED=1 exec flock -w 60 /run/frame-fan.lock /bin/bash "$0" "$@"; }
set -e
umask 022
S=$(cd "$(dirname "$0")" && pwd -P)
# Everything here runs as root. So only root may be able to change it, or swap a folder above it.
trusted() {
  local p=$1
  [ -z "$(find "$p" \( -type l -o ! -uid 0 -o -perm /022 \) -print -quit)" ] || return 1
  while [ "$p" != / ]; do
    p=$(dirname "$p")
    [ -n "$(find "$p" -maxdepth 0 -uid 0 \( ! -perm /022 -o -perm -1000 \))" ] || return 1
  done
}
trusted "$S" || { echo "refused: other users can change $S. Copy the package to a folder that only root can write to; see README.md" >&2; exit 1; }
L=$(cat "$S/release-signing/allowed_signers")
re='^framey-release namespaces="framey-fan-release" (ssh-ed25519 [A-Za-z0-9+/]+=*)$'
[[ $L =~ $re ]] || { echo "release-signing/allowed_signers is not the expected single line" >&2; exit 1; }
[ "$(echo "${BASH_REMATCH[1]}" | ssh-keygen -lf - | cut -d' ' -f2)" = "$2" ] || { echo "signing key fingerprint does not match $2" >&2; exit 1; }
V=$(/usr/bin/python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$S/plugin.json")
ok=
trap '[ -n "$ok" ] || /bin/bash "$S/uninstall-root.sh"' EXIT
trap 'exit 1' INT TERM HUP
. "$S/root-lib.sh"
mkdir -p /etc/frame-fan
echo "$L" > /etc/frame-fan/.allowed_signers.new
sync /etc/frame-fan/.allowed_signers.new
mv -f /etc/frame-fan/.allowed_signers.new /etc/frame-fan/allowed_signers
# The Framey App takes this file as proof that all of this worked. So it is gone until it has.
rm -f /etc/frame-fan/.version
ff_install "$S"
ff_marker "$V"
ok=1
echo "fan sensor pulses a minute (two a turn): $(cat $(dirname $(grep -l '^slg4ax46073v$' /sys/class/hwmon/hwmon*/name))/fan1_input)"
cat /etc/frame-fan/fan/applied.json
