#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Inside an ephemeral benchmark pod. Never replace a configured root qdisc.
set -euo pipefail
action=$1
iface=$2
[[ "$iface" =~ ^[[:alnum:]_.-]{1,15}$ ]]
state="/tmp/netem-$iface"
exec 9>"$state.lock"
flock -x 9

cleanup() {
  [[ -f "$state" ]] || return 0
  # Keep the watchdog armed if tc fails, even after printing a partial listing.
  local qdiscs
  qdiscs=$(tc qdisc show dev "$iface") || return 1
  if grep -q '^qdisc netem 7b1: root' <<< "$qdiscs"; then
    tc qdisc del dev "$iface" root handle 7b1:
  fi
  rm -f "$state"
}

case "$action" in
  start)
    [[ ! -e "$state" ]]
    read -r generation < /proc/sys/kernel/random/uuid
    printf '%s\n' "$generation" > "$state"
    if ! tc qdisc add dev "$iface" root handle 7b1: netem delay "$3" "$4" loss "$5"; then
      rm -f "$state"
      exit 1
    fi
    # Release the lock in the child. Generation prevents an older watchdog
    # removing a later run's shaping after an early successful cleanup.
    # shellcheck disable=SC2016 # positional arguments belong to the child shell
    nohup sh -c 'sleep 660; exec /tools/netem.sh expire "$1" "$2"' sh \
      "$iface" "$generation" </dev/null >/dev/null 2>&1 9>&- &
    ;;
  stop) cleanup ;;
  expire)
    if [[ -f "$state" && "$(< "$state")" == "$3" ]]; then cleanup; fi
    ;;
  *) exit 2 ;;
esac
