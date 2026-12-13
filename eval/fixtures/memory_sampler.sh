#!/bin/sh
# Sidecar sampler sharing the candidate's pid namespace. Every ~100 ms prints one line:
#   <VmHWM of pid 1 in KiB> <sum of VmRSS over all other processes in KiB> <process count>
# It skips itself and its own transient children. It ends when pid 1 leaves the namespace.
while [ -d /proc/1 ]; do
  hwm=0; sum=0; n=0
  for p in /proc/[0-9]*; do
    pid=${p#/proc/}
    [ "$pid" = "$$" ] && continue
    h=0; r=0; pp=0
    while IFS=' 	' read -r k v u; do
      case $k in VmHWM:) h=$v;; VmRSS:) r=$v;; PPid:) pp=$v;; esac
    done < "$p/status" 2>/dev/null || continue
    [ "$pp" = "$$" ] && continue
    [ "$pid" = "1" ] && hwm=$h
    sum=$((sum + r)); n=$((n + 1))
  done
  echo "$hwm $sum $n"
  sleep 0.1
done
