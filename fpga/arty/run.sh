#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(hostname)" = pi7
exec 9>/tmp/pex-arty-use.lock
flock -n 9
sha256sum -c inputs.sha256
test -r "$HOME/Demos/counter_test/top.bit"
test "$(who|wc -l)" -le 1
test -z "$(tmux list-clients 2>/dev/null || true)"
test -z "$(pgrep -x 'tcpdump|openFPGALoader|tshark' || true)"
test -z "$(sudo -n ss -0 -a -n |grep eth-fpga || true)"
test -z "$(ip addr show dev eth-fpga |grep 'inet' || true)"
test -z "$(ip route show dev eth-fpga)"
test -z "$(ip -6 route show dev eth-fpga)"
test "$(cat /sys/class/net/eth-fpga/carrier)" = 0
test "$(cat /sys/class/net/eth-fpga/address)" = 00:05:1b:b0:46:51
test -z "$(sudo -n ip netns list)"
if sudo -n fuser /dev/ttyUSB*; then exit 3; fi
date -u
ip -br link show eth-fpga
ns=pex$$
sudo -n ip netns add "$ns"
net() { sudo -n ip netns exec "$ns" "$@"; }
programmed=0
restore() {
  set +e
  rc=0
  if ((programmed)); then
    openFPGALoader -b arty "$HOME/Demos/counter_test/top.bit" >restore.log 2>&1 || rc=1
  fi
  if net ip link show dev eth-fpga >/dev/null 2>&1; then
    net ip link set eth-fpga down
    net ip link set eth-fpga netns 1 || rc=1
  fi
  sudo -n ip netns del "$ns" || rc=1
  sudo -n ip link set eth-fpga up || rc=1
  ip -br link show eth-fpga
  date -u
  if ((rc)); then echo RESTORE_FAILED; exit 1; fi
  echo RESTORED
}
trap restore EXIT
sudo -n ip link set eth-fpga netns "$ns"
net sysctl -qw net.ipv6.conf.eth-fpga.disable_ipv6=1
net ip link set eth-fpga up
test "$(who|wc -l)" -le 1
programmed=1
openFPGALoader -b arty arty.bit >load.log 2>&1
for i in $(seq 1 15); do
  sleep 1
  if net ip -br link show eth-fpga |grep -q LOWER_UP; then break; fi
done
net ip -br link show eth-fpga |grep LOWER_UP
net ip -s link show eth-fpga
net timeout 20 python3 -u probe.py >results.jsonl
net ip -s link show eth-fpga
python3 check.py results.jsonl
