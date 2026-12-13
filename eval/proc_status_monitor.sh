expected=$1
samples=$2
shift 2
"$@" &
worker=$!
(
 started=0
 count=0
 while kill -0 "$worker" 2>/dev/null; do
  actual=$(readlink "/proc/$worker/exe" 2>/dev/null) || actual=
  if [ "$actual" = "$expected" ]; then
   if [ "$started" = 0 ]; then head -c 16384 "/proc/$worker/limits" > "$samples.limits"; fi
   started=1
   printf '@@ sample pid=%s\n' "$worker" >> "$samples"
   status_ok=0
   if head -c 8192 "/proc/$worker/status" >> "$samples"; then status_ok=1; fi
   # A successful read can still race exit_mm and lack Vm fields. Verify ownership
   # again after every read; a still-owned incomplete frame remains invalid.
   actual=$(readlink "/proc/$worker/exe" 2>/dev/null) || actual=
   if [ "$actual" != "$expected" ]; then
    printf '\n@@ vanished\n' >> "$samples"
   elif [ "$status_ok" != 1 ]; then
    printf '\n@@ error live_read_failure\n' >> "$samples"
   fi
   printf '\n@@ end\n' >> "$samples"
  elif [ "$started" = 1 ]; then break; fi
  count=$((count + 1))
  if [ "$count" -ge 750 ]; then break; fi
  sleep 0.02
 done
) &
observer=$!
wait "$worker"
result=$?
wait "$observer"
printf '%s\n' "$?" > "$samples.observer-exit"
exit "$result"
