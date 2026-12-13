#!/usr/bin/env python3
"""Measure concurrent hrns CLI processes against a delayed Chat Completions mock."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import ssl
import threading
import time


def serve(args):
    lock = threading.Lock()
    stats = {"requests": 0, "active": 0, "peak": 0}
    tls = None
    if args.cert:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(args.cert, args.key)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            self.request.settimeout(30)
            if tls:
                self.request = self.connection = tls.wrap_socket(self.request, server_side=True)
            super().setup()

        def reply(self, status, value):
            body = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/stats":
                with lock:
                    snapshot = stats.copy()
                self.reply(200, snapshot)
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path not in ("/chat/completions", "/v1/chat/completions"):
                self.send_error(404)
                return
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 1024 * 1024:
                    raise ValueError
                request = json.loads(self.rfile.read(size))
                messages = request["messages"]
                prompt = next(msg["content"] for msg in messages if msg["role"] == "user")
                match = re.fullmatch(r"Pi fanout ([A-Za-z0-9._-]{1,100})", prompt)
                if not match or request.get("stream") is not False:
                    raise ValueError
                job = match[1]
                results = {msg["tool_call_id"] for msg in messages if msg["role"] == "tool"}
                turn = sum(f"call_{job}_{i}" in results for i in range(args.rounds))
                message, finish = {"role": "assistant", "content": f"Finished {job}"}, "stop"
                if turn < args.rounds:
                    command = f"echo '{job}' > note.txt && cat note.txt # round {turn + 1}"
                    message.update(content=None, tool_calls=[{
                        "id": f"call_{job}_{turn}", "type": "function", "function": {
                            "name": "exec", "arguments": json.dumps({"command": command}),
                        },
                    }])
                    finish = "tool_calls"
                response = {
                    "id": f"chatcmpl-{job}-{turn}", "object": "chat.completion",
                    "created": int(time.time()), "model": request["model"],
                    "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                }
            except (KeyError, StopIteration, TypeError, ValueError):
                self.reply(400, {"error": {"message": "Invalid Pi fanout request"}})
                return

            with lock:
                stats["requests"] += 1
                stats["active"] += 1
                stats["peak"] = max(stats["peak"], stats["active"])
            try:
                time.sleep(args.latency_ms / 1000)
                self.reply(200, response)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                with lock:
                    stats["active"] -= 1

    class Server(ThreadingHTTPServer):
        request_queue_size = 256

    with Server((args.host, args.port), Handler) as server:
        print(f"Listening on {server.server_address}", flush=True)
        server.serve_forever()


DEVICE_SCRIPT = r'''#!/bin/sh
set -eu
export LC_ALL=C
if [ "$#" -ne 3 ]; then
    echo 'Usage: sh run.sh HRNS_BINARY BASE_URL "1 4 8 16 32 64 96 128"' >&2
    exit 2
fi
case $1 in /*) binary=$1 ;; *) binary=$PWD/$1 ;; esac
[ -x "$binary" ] || { echo "Not executable: $binary" >&2; exit 2; }
base_url=$2
case $base_url in
    https://*) key=pi-fanout-dummy ;;
    http://127.0.0.1:*|http://127.0.0.1/*|http://127.0.0.1) key= ;;
    *) echo 'Use trusted HTTPS or HTTP on 127.0.0.1 via a controller forward' >&2; exit 2 ;;
esac
unset HRNS_API_KEY_FILE
set -f
set -- $3
[ "$#" -gt 0 ] || exit 2
for n do
    case $n in ''|0*|*[!0-9]*) echo "Invalid batch size: $n" >&2; exit 2 ;; esac
done
meminfo=${FANOUT_MEMINFO:-/proc/meminfo}
floor=${FANOUT_MEM_FLOOR_KIB:-65536}
case $floor in ''|0*|*[!0-9]*) echo "Invalid memory floor: $floor" >&2; exit 2 ;; esac
half_floor=$((floor / 2 + floor % 2))

run=$(mktemp -d "${TMPDIR:-/tmp}/pi-fanout.XXXXXXXX")
pids=
terminate_batch() {
    signaled=0
    for pid in $pids; do
        if kill -TERM "$pid" 2>/dev/null; then signaled=1; fi
    done
    [ "$signaled" -eq 1 ] || return 0
    sleep 2
    for pid in $pids; do kill -KILL "$pid" 2>/dev/null || :; done
}
cleanup() {
    terminate_batch
    for pid in $pids; do wait "$pid" 2>/dev/null || :; done
    rm -rf "$run"
}
trap cleanup 0
trap 'exit 130' INT
trap 'exit 143' TERM

clock() {
    if [ -r /proc/uptime ]; then
        read -r now idle </proc/uptime
        printf '%s\n' "$now"
    else
        date +%s
    fi
}
cpu() {
    if [ -r /proc/stat ]; then
        awk 'NR==1 {printf "%.0f %.0f\n", $2+$3+$4+$5+$6+$7+$8+$9, $5+$6; exit}' /proc/stat
    fi
}
mem_available() {
    if [ -r "$meminfo" ]; then
        awk '$1=="MemAvailable:" && $2 ~ /^(0|[1-9][0-9]*)$/ {print $2; exit}' "$meminfo"
    fi
}
sample_memory() {
    mem=$(mem_available)
    if [ -n "$mem" ] && { [ "$min_mem" = null ] || [ "$mem" -lt "$min_mem" ]; }; then
        min_mem=$mem
    fi
}

batch=0
passed=0
while [ "$#" -gt 0 ]; do
    n=$1
    # Insert intermediate batches before consuming the requested size.
    if [ "$n" -gt 128 ] && [ "$passed" -lt 128 ]; then
        n=128
    elif [ "$n" -gt 128 ] && [ "$n" -gt "$((passed + 16))" ]; then
        n=$((passed + 16))
    else
        shift
    fi
    batch=$((batch + 1))
    mkdir "$run/$batch"
    roots=$run/$batch
    started=0
    while [ "$started" -lt "$n" ]; do
        started=$((started + 1))
        root=$(mktemp -d "$roots/$started.XXXXXXXX")
        printf '%s\n' "$root" >"$roots/root.$started"
        mkdir -m 700 "$root/.hrns"
    done
    started=0
    cpu_start=$(cpu)
    min_mem=null
    stopped_mem=
    begin=$(clock)
    while [ "$started" -lt "$n" ]; do
        sample_memory
        if [ -n "$mem" ] && [ "$mem" -lt "$floor" ]; then
            stopped_mem=$mem
            break
        fi
        started=$((started + 1))
        read -r root <"$roots/root.$started"
        job=${run##*/}-$batch-$started
        # Exec authority is for the fixed mock commands, in disposable roots.
        env -i PATH="$PATH" HOME="$root" LC_ALL=C ${key:+HRNS_API_KEY="$key"} \
            "$binary" --root "$root" --access full --allow-exec \
            --base-url "$base_url" --model pi-fanout -p "Pi fanout $job" \
            >"$root/stdout" 2>"$root/stderr" &
        pids="$pids $!"
    done

    : >"$roots/rss"
    while [ -n "$pids" ]; do
        # Keep the triggering sample if memory was already critical at launch.
        if [ -z "$mem" ] || [ "$mem" -ge "$half_floor" ]; then
            sample_memory
        fi
        if [ -n "$mem" ] && [ "$mem" -lt "$half_floor" ]; then
            stopped_mem=$mem
            terminate_batch
            break
        fi
        if [ -r /proc/self/status ]; then
            awk -v pids="$pids" 'BEGIN {
                count=split(pids, ids)
                for (i=1; i<=count; i++) {
                    path="/proc/" ids[i] "/status"
                    while ((getline < path)>0) {
                        if ($1=="VmRSS:") {print ids[i], $2; break}
                    }
                    close(path)
                }
            }'
        else
            csv=$(printf '%s\n' "$pids" | awk '{$1=$1; gsub(/ /,","); print}')
            ps -o pid=,rss= -p "$csv" || :
        fi >>"$roots/rss"
        printf '%s\n' sample >>"$roots/rss"
        running=0
        for pid in $pids; do
            if kill -0 "$pid" 2>/dev/null; then running=1; break; fi
        done
        [ "$running" -eq 1 ] || break
        sleep 0.2
    done
    end=$(clock)
    cpu_end=$(cpu)

    exit0=0 notes_ok=0 i=0
    for pid in $pids; do
        i=$((i + 1))
        read -r root <"$roots/root.$i"
        if wait "$pid"; then
            exit0=$((exit0 + 1))
        else
            printf 'Batch %s agent %s failed\n' "$n" "$i" >&2
            tail -n 8 "$root/stderr" >&2
        fi
        job=${run##*/}-$batch-$i
        if printf '%s\n' "$job" | cmp -s - "$root/note.txt"; then
            notes_ok=$((notes_ok + 1))
        fi
    done
    pids=

    peaks=$(awk '$1=="sample" {if (sum>total) total=sum; sum=0; next}
        {sum+=$2; if ($2>peak[$1]) peak[$1]=$2}
        END {print total ? total : "null"; for (pid in peak) print peak[pid]}' "$roots/rss")
    peak_sum=$(printf '%s\n' "$peaks" | head -n 1)
    median=$(printf '%s\n' "$peaks" | tail -n +2 | sort -n | awk '
        {values[NR]=$1} END {
            if (!NR) print "null"
            else if (NR%2) print values[(NR+1)/2]
            else print (values[NR/2]+values[NR/2+1])/2
        }')
    wall=$(awk -v begin="$begin" -v end="$end" 'BEGIN {printf "%.2f", end-begin}')
    cpu_pct=$(printf '%s\n%s\n' "$cpu_start" "$cpu_end" | awk '
        NR==1 {total=$1; idle=$2}
        END {if ($1>total) printf "%.1f", 100*(1-($2-idle)/($1-total)); else print "null"}')
    stop_fields=
    if [ -n "$stopped_mem" ]; then
        stop_fields=$(printf ',"stopped":"memory","stopped_mem_available_kib":%s' "$stopped_mem")
    fi
    printf '{"n":%s,"started":%s,"exit0":%s,"notes_ok":%s,"wall_s":%s,"peak_sum_rss_kib":%s,"min_mem_available_kib":%s,"median_proc_peak_rss_kib":%s,"system_cpu_pct":%s%s}\n' \
        "$n" "$started" "$exit0" "$notes_ok" "$wall" "$peak_sum" "$min_mem" "$median" "$cpu_pct" "$stop_fields"
    if [ -n "$stopped_mem" ] || [ "$exit0" -ne "$n" ] || [ "$notes_ok" -ne "$n" ]; then
        break
    fi
    if [ "$n" -gt "$passed" ]; then passed=$n; fi
done
'''


def summarize(path):
    columns = ("n", "started", "exit0", "notes_ok", "wall_s", "peak_sum_rss_kib",
               "min_mem_available_kib", "median_proc_peak_rss_kib", "system_cpu_pct")
    with open(path, encoding="utf-8") as raw:
        rows = [[str(row[key]) if row.get(key) is not None else "-" for key in columns]
                for row in (json.loads(line) for line in raw if line.strip())]
    rows.insert(0, columns)
    widths = [max(map(len, column)) for column in zip(*rows)]
    for row in rows:
        print("  ".join(value.rjust(width) for value, width in zip(row, widths)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, required=True)
    server.add_argument("--latency-ms", type=int, default=1500)
    server.add_argument("--rounds", type=int, default=3)
    server.add_argument("--cert")
    server.add_argument("--key")
    commands.add_parser("device-script")
    commands.add_parser("summarize").add_argument("raw_jsonl")
    args = parser.parse_args()
    if args.command == "serve":
        if args.latency_ms < 0 or args.rounds < 0 or bool(args.cert) != bool(args.key):
            server.error("latency and rounds must be nonnegative; supply --cert and --key together")
        try:
            serve(args)
        except KeyboardInterrupt:
            pass
    elif args.command == "device-script":
        print(DEVICE_SCRIPT, end="")
    else:
        summarize(args.raw_jsonl)


if __name__ == "__main__":
    main()
