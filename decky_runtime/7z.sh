#!/bin/sh
# 7z.sh x|e -y -oFOLDER ARCHIVE: what Decky plugins ask of `7z`, which a Steam Deck has and this headset lacks. SteamOS's
# own bsdtar does the work. Lent only to a plugin that names 7z, and only where there is none: see decky_backend.py.
# 7: Framey's 7z cannot do that, as 7z itself says it for a wrong command.
cannot() {
	echo "Framey's 7z can only unpack a whole archive, and not: $1" >&2
	exit 7
}
way='' archive='' folder=.
for word; do
	case "$word" in
	-o?*) folder=${word#-o} ;;
	-y | -aoa | -bd | -bso0 | -bsp0) ;; # It never asks, writes over what is there and shows no progress.
	-*) cannot "$word" ;;
	*) if [ -z "$way" ]; then way=$word; elif [ -z "$archive" ]; then archive=$word; else cannot "$word"; fi ;;
	esac
done
[ -n "$archive" ] || cannot "nothing named"
case "$way" in
x) set -- ;;
e) set -- -s '|.*/||' ;; # Without the folders inside.
*) cannot "$way" ;;
esac
mkdir -p "$folder" && exec bsdtar -xf "$archive" -C "$folder" "$@"
