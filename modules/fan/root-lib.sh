ff_put() {
  install -m "$1" "$2" "$3.new"
  sync "$3.new"
  mv -f "$3.new" "$3"
}

ff_sudoers() {
  local t=/etc/sudoers.d/.frame-fan-update.new
  printf '%s\n' 'steamos ALL=(root) NOPASSWD: /etc/frame-fan/update-helper update' 'steamos ALL=(root) NOPASSWD: /etc/frame-fan/update-helper rollback' > $t
  chown root:root $t
  chmod 0440 $t
  visudo -cf $t || { rm -f $t; exit 1; }
  mv -f $t /etc/sudoers.d/frame-fan-update
}

# SteamOS updates drop everything in /etc that is not on a list. This adds our files to it.
ff_keep() {
  mkdir -p /etc/atomic-update.conf.d
  cat > /etc/atomic-update.conf.d/frame-fan.conf <<'EOT'
/etc/frame-fan/**
/etc/systemd/system/frame-fan.path
/etc/sudoers.d/frame-fan-update
EOT
}

ff_marker() {
  [[ $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
  echo "$1" > /etc/frame-fan/.version.new
  chown root:root /etc/frame-fan/.version.new
  chmod 644 /etc/frame-fan/.version.new
  sync /etc/frame-fan/.version.new
  mv -f /etc/frame-fan/.version.new /etc/frame-fan/.version
}

ff_activate() {
  rm -f /run/frame-fan.stamp
  systemctl daemon-reload
  systemctl reset-failed frame-fan-stock.service 2>/dev/null || true
  if [ -f /home/steamos/.config/frame-fan/fan.json ]; then
    /usr/bin/python3 /etc/frame-fan/fan-apply.py || /usr/bin/python3 /etc/frame-fan/fan-apply.py --stock settings
  else
    systemctl reset-failed deckard-fan-control 2>/dev/null || true
    systemctl restart deckard-fan-control
    echo '{"stock": true}' > /etc/frame-fan/fan/applied.json
  fi
  sleep 15
  systemctl is-active deckard-fan-control
  if ! systemctl enable --now frame-fan.path || ! systemctl is-active --quiet frame-fan.path; then
    echo "The watcher for new settings (frame-fan.path) is not running, or will not start with the headset. A profile chosen on the page would do nothing, so this does not count as installed." >&2
    return 1
  fi
}

ff_install() {
  local S=$1 D=/etc/systemd/system/deckard-fan-control.service.d
  umask 022
  /usr/bin/python3 "$S/fan-apply.py" --guard
  rm -f /run/frame-fan.stamp
  systemctl stop frame-fan.path 2>/dev/null || true
  rm -f $D/frame-fan.conf
  systemctl daemon-reload
  mkdir -p /etc/frame-fan
  rm -rf /etc/frame-fan/fan
  cp -r /usr/share/deckard-fan-control /etc/frame-fan/fan
  ff_put 755 "$S/fan-apply.py" /etc/frame-fan/fan-apply.py
  ff_put 755 "$S/update-helper.sh" /etc/frame-fan/update-helper
  ff_put 644 "$S/root-lib.sh" /etc/frame-fan/root-lib.sh
  ff_put 755 "$S/uninstall-root.sh" /etc/frame-fan/uninstall-root.sh
  ff_put 755 "$S/selftest-root.sh" /etc/frame-fan/selftest-root.sh
  chown -R root:root /etc/frame-fan
  chmod -R go-w /etc/frame-fan
  cat > /etc/systemd/system/frame-fan.path <<'EOT'
[Path]
PathChanged=/home/steamos/.config/frame-fan/fan.json
[Install]
WantedBy=multi-user.target
EOT
  cat > /etc/systemd/system/frame-fan.service <<'EOT'
[Unit]
StartLimitIntervalSec=0
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /etc/frame-fan/fan-apply.py
EOT
  cat > /etc/systemd/system/frame-fan-stock.service <<'EOT'
[Unit]
StartLimitIntervalSec=0
[Service]
Type=oneshot
# The second half does the same by itself, for when fan-apply.py is missing or damaged.
ExecStart=/bin/sh -c '/usr/bin/python3 /etc/frame-fan/fan-apply.py --stock stopped && [ ! -e /etc/systemd/system/deckard-fan-control.service.d/frame-fan.conf ] && exit 0; rm -f /etc/systemd/system/deckard-fan-control.service.d/frame-fan.conf; /usr/bin/systemctl daemon-reload; /usr/bin/systemctl reset-failed deckard-fan-control; /usr/bin/systemctl restart deckard-fan-control'
EOT
  cat > /etc/systemd/system/frame-fan-boot.service <<'EOT'
[Unit]
Description=Bring the chosen fan profile back after a SteamOS update or a rollback
After=deckard-fan-control.service
[Service]
Type=simple
ExecStart=/usr/bin/python3 /etc/frame-fan/fan-apply.py --start
[Install]
WantedBy=multi-user.target
EOT
  ff_keep
  ff_sudoers
  systemctl enable frame-fan-boot.service
  ff_activate
}
