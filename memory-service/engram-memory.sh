#!/bin/bash
# engram-memory.sh install | start | stop | status | remove       run on the machine that lends its memory, in this folder, after build.sh and service.env
# install: writes ONE unit file, /etc/systemd/system/engram-memory.service, not enabled at boot. remove: takes it away again.
# start: loads both Sparks' Engram tables into memory (189 GiB; refused if less than LEAVE_GIB would be left) and returns when they are ready.
# stop: gives the memory back; the Sparks go on from their own drives. status: exit 0 ready, 3 not running, 4 loading or refusing.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd); U=engram-memory.service
[[ -e $D/service.env ]] || { echo "no $D/service.env (see service.env.example)"; exit 2; }
source "$D/service.env"
status() {
  local s; s=$(systemctl show -p ActiveState --value $U)
  [[ $s == active || $s == activating ]] || { echo "$U: $s"; return 3; }
  "$D/engram-probe" --ask "$ADDRESS_RANK0:$PORT" && "$D/engram-probe" --ask "$ADDRESS_RANK1:$PORT" || return 4
}
case "${1:-}" in
  install)
    [[ $(systemctl show -p ActiveState --value $U) != active ]] || { echo "it runs: stop it first"; exit 1; }
    [[ -x $D/engram-memory && -x $D/engram-probe ]] || { echo "run build.sh first"; exit 1; }
    sed -e "s|@USER@|$(id -un)|; s|@DIR@|$D|g" "$D/engram-memory.service.in" | sudo tee /etc/systemd/system/$U > /dev/null; sudo systemctl daemon-reload; echo "installed, not enabled at boot" ;;
  start) sudo systemctl start $U || { journalctl -u $U -n 5 --no-pager -o cat; exit 1; }; status ;;
  stop) sudo systemctl stop $U; echo "$U: $(systemctl show -p ActiveState --value $U); $(awk '/MemAvailable/{printf "%.0f GiB available", $2/1048576}' /proc/meminfo)" ;;
  status) status ;;
  remove) sudo systemctl stop $U; sudo rm /etc/systemd/system/$U; sudo systemctl daemon-reload; echo "removed; the programs stay in $D" ;;
  *) sed -n 2,5p "$0"; exit 2 ;;
esac
