#!/bin/bash
[ -n "$FRAME_FAN_LOCKED" ] || { umask 077; chmod 600 /run/frame-fan.lock 2>/dev/null; FRAME_FAN_LOCKED=1 exec flock -w 60 /run/frame-fan.lock /bin/bash "$0" "$@"; }
set -e
D=/etc/systemd/system/deckard-fan-control.service.d
rm -f /etc/sudoers.d/frame-fan-update /etc/sudoers.d/.frame-fan-update.new
rm -f /etc/atomic-update.conf.d/frame-fan.conf
rm -f /run/frame-fan.stamp
if [ -e /etc/systemd/system/frame-fan.path ]; then systemctl disable --now frame-fan.path; fi
if [ -e /etc/systemd/system/frame-fan-boot.service ]; then systemctl disable --now frame-fan-boot.service; fi
rm -f /etc/systemd/system/frame-fan-boot.service /etc/systemd/system/frame-fan.path /etc/systemd/system/frame-fan.service /etc/systemd/system/frame-fan-stock.service $D/frame-fan.conf
systemctl daemon-reload
systemctl reset-failed deckard-fan-control || true
# The guard stays until Valve's own service has proved that it keeps running.
systemctl restart deckard-fan-control || true
running() { systemctl show -p ActiveState -p NRestarts deckard-fan-control; }
before=$(running)
sleep 3
if [ "$(running)" != "$before" ] || ! systemctl is-active deckard-fan-control; then
  [ -e $D/frame-fan-guard.conf ] || systemctl stop deckard-fan-control || true
  for d in /sys/class/hwmon/*; do
    if [ "$(cat "$d/name" 2>/dev/null)" = slg4ax46073v ]; then echo 98 > "$d/pwm1"; fi
  done
  echo "The fan service from Valve does not stay up, so the fan is held at full speed. Restart the headset, then run this again." >&2
  exit 1
fi
rm -f $D/frame-fan-guard.conf
if [ -d $D ]; then rmdir --ignore-fail-on-non-empty $D; fi
systemctl daemon-reload
rm -rf /etc/frame-fan /var/lib/frame-fan
