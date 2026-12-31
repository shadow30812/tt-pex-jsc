#!/bin/bash
# Run from a unique upload directory on the documented Welland Pi 5 setup.
set -euo pipefail
cd "$(dirname "$0")"
test "$(hostname)" = pi-sw2-p43
ready=/usr/share/fpgas-online/acorn-pcie/images/acorn-cle-215p-sqrl_acorn.bit
pci=0001:01:00.0
exec 9>/tmp/pex-acorn-use.lock
flock -n 9
sha256sum -c inputs.sha256
test -r "$ready" && test -r /dev/ttyAMA0 || exit 2
test "$(readlink -f /dev/gpiochip0)" = "/dev/$(gpiodetect | awk '/pinctrl-rp1/{print $1;exit}')"
test -z "$(tmux list-clients -F '#{client_activity}')"
test "$(who | wc -l)" -le 1
if sudo -n fuser /dev/ttyAMA0 /dev/gpiochip0; then exit 3; fi
lspci -vnn -s "$pci" | sed -n '1,2p'
lspci -nn -s "$pci" | grep -F '[10ee:7021]'
lspci -vnn -s "$pci" | grep -F '[1e24:021f]'
! grep -q 'console=ttyAMA0' /proc/cmdline || exit 4
test -w /dev/gpiochip0
test "$(gpioinfo gpiochip0 | grep -Ec 'line +[34]:.*unused +input +active-high')" = 2
test "$(pinctrl get 3,4 | grep -Ec ': ip +pn +\| hi ')" = 2
pinctrl get 3,4
load() {
  local rc=0
  openFPGALoader --cable libgpiod --pins 10:9:11:8 "$1" > "$2" 2>&1 || rc=$?
  for p in 8 9 10 11; do sudo -n pinctrl set "$p" ip pd || rc=1; done
  tr '\r' '\n' < "$2" | tail -8
  grep -q 'done 1' "$2" && test "$rc" = 0
}
restore() {
  set +e
  gpioget -B pull-up gpiochip0 3 4
  for p in 3 4; do sudo -n pinctrl set "$p" ip pn; done
  pinctrl get 3,4
  gpioinfo gpiochip0 | grep -E "line +[34]:"
  echo "Restoring lab ready image in volatile SRAM"
  if load "$ready" restore.log; then
    sleep 1
    echo 1 | sudo -n tee /sys/bus/pci/rescan
    sleep 1
    lspci -nn -s "$pci" | grep -F '[10ee:7021]' && echo RESTORED
  fi
  date -u
}
date -u
hostname
test -z "$(tmux list-sessions -F '#{session_attached}' | grep -v '^0$')"
trap restore EXIT
echo 1 | sudo -n tee /sys/bus/pci/devices/"$pci"/remove
test -z "$(lspci -nn -s "$pci")"
load gateway.bit load.log
sleep 1
timeout 60 python3 -u probe.py | tee results.jsonl
python3 check.py results.jsonl
