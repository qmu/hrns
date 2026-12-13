#!/usr/bin/env python3
"""Probe for the `claude` command route: does one persistent `claude -p --input-format stream-json`
process answer several turns, each with structured output, and how long do startup and each turn take?
Run: python3 eval/stream_probe.py [model]"""
import json, subprocess, sys, time, os

SCHEMA = json.dumps({"type":"object","properties":{"text":{"type":"string"},"tool_calls":{"type":"array","items":{"type":"object","properties":{"name":{"type":"string"},"arguments":{"type":"object"}},"required":["name","arguments"]}}},"required":["text","tool_calls"]})
SYSTEM = ("You are the model for the hrns harness. Your only callable function is StructuredOutput. "
          "To use a tool, call StructuredOutput with its name and arguments in tool_calls. Tools: "
          '[{"name":"read","description":"read a file","parameters":{"type":"object","properties":{"path":{"type":"string"}}}}]')
env = dict(os.environ); env.pop("CLAUDECODE", None)
t0 = time.time()
p = subprocess.Popen(["claude","-p","--tools","","--strict-mcp-config","--setting-sources","","--disable-slash-commands",
    "--no-session-persistence","--input-format","stream-json","--output-format","stream-json","--verbose",
    "--json-schema",SCHEMA,"--model",sys.argv[1] if len(sys.argv)>1 else "claude-haiku-5-5","--system-prompt",SYSTEM],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, cwd="/tmp", text=True)

def turn(text):
    t = time.time()
    p.stdin.write(json.dumps({"type":"user","message":{"role":"user","content":[{"type":"text","text":text}]}})+"\n"); p.stdin.flush()
    while True:
        line = p.stdout.readline()
        if not line: print("EOF"); return None
        ev = json.loads(line)
        kind = ev.get("type")
        if kind == "system": print(f"  system/{ev.get('subtype')} at +{time.time()-t0:.2f}s")
        if kind == "result":
            u = ev.get("usage", {})
            print(f"  result in {time.time()-t:.2f}s is_error={ev.get('is_error')} structured={json.dumps(ev.get('structured_output'))[:200]} "
                  f"usage in={u.get('input_tokens')} cache_read={u.get('cache_read_input_tokens')} out={u.get('output_tokens')}")
            return ev

print("turn 1"); turn("[user]\nRead the file a.txt and tell me its first word.")
print("turn 2"); turn("[tool result call_0]\nhello world")
print("turn 3"); turn("[user]\nNow read b.txt too.")
rss = subprocess.run(["ps","-o","rss=","-p",str(p.pid)],capture_output=True,text=True).stdout.strip()
print(f"rss KiB {rss}; total {time.time()-t0:.2f}s")
p.stdin.close(); p.wait(timeout=20)
