#!/bin/sh
# translate.sh PROGRAM ARGUMENT...: runs a plugin's program for PC processors through FEX, the translator that Steam
# brings for games. Without PROGRAM it only says whether that is possible here. 126: it is not, with the reason.
# All that Framey knows about FEX, and about where Steam and SteamOS keep it, is in this file.
fex="$HOME/.local/share/Steam/steamapps/common/FEX-Emu/usr/bin/FEX"
libraries=/usr/share/guestos/fex-mesa # SteamOS's own, for the same games.
if [ ! -x "$fex" ] || [ ! -e "$libraries/usr/lib/ld-linux-x86-64.so.2" ]; then
	echo "Steam's translator for PC programs (FEX) is not on this headset" >&2
	exit 126
fi
[ $# -gt 0 ] || exit 0
# Its own folder for each plugin. Without one FEX would write into Steam's. It is empty again after a restart.
plugin="${1%%/vendor/*}"
own="${XDG_RUNTIME_DIR:-/tmp}/framey-translator-${plugin##*/}"
mkdir -p -m 700 "$own" || exit 126
export FEX_PORTABLE=1 FEX_ROOTFS="$libraries" FEX_APP_DATA_LOCATION="$own/" FEX_APP_CONFIG_LOCATION="$own/"
# Programs written in Go interrupt themselves by a signal. Under FEX 2612.1 they then crash or go on with wrong numbers.
# This is Go's own switch for it; other programs do not read it.
export GODEBUG="${GODEBUG:+$GODEBUG,}asyncpreemptoff=1"
unset LD_PRELOAD
exec "$fex" "$@"
