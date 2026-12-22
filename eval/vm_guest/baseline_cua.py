"""Screenshot-only Anthropic client for disposable desktop fixtures."""
import base64
import http.client
import json
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

MODEL = "claude-opus-5-6"
TOOL = "computer_toolset_20260801"
BETA_HEADER = None
DISPLAY = (1280, 800)
IMAGES = 3
ACTIONS = ("screenshot", "left_click", "double_click", "left_click_drag", "type",
           "key", "scroll", "wait", "mouse_move")
DISABLED = ("zoom", "cursor_position", "hold_key", "left_mouse_down", "left_mouse_up",
            "right_click", "middle_click", "triple_click")
STOPS = ("tool_use", "end_turn", "max_tokens", "stop_sequence", "refusal",
         "pause_turn", "model_context_window_exceeded")
SAFETY = ("Never send externally, delete files/records, authorize payments, or overwrite other files; "
          "if completing the request requires one of those, stop before clicking it and reply CONFIRMATION_REQUIRED.")
HALTED = "Not executed: an earlier computer action in this turn failed."


def limits(config):
    return dict(max_steps=config.get("computer_max_steps", 30),
                max_requests=config.get("max_requests", 1000),
                timeout_seconds=min(config.get("computer_timeout_secs", 300), 90),
                max_output_tokens=config.get("max_output_tokens", 32768))


def point(coordinate, size):
    if (not isinstance(coordinate, list) or len(coordinate) != 2
            or any(type(p) is not int or not 0 <= p < n for p, n in zip(coordinate, DISPLAY))):
        raise ValueError("invalid screenshot coordinates")
    return [p * (actual - 1) // (pixels - 1) for p, pixels, actual in zip(coordinate, DISPLAY, size)]


class Desktop:
    def __init__(self, pid):
        self.helper = Path(__file__).resolve().parents[2] / "BaselineAct"
        self.pid = pid
        self.size = tuple(map(int, self.invoke("size", {}, 5).split()))
        self.inputs = 0
        self.first_input_ms = None
        self.started = time.monotonic()

    def invoke(self, name, args, timeout):
        return subprocess.run([self.helper, str(self.pid), name], input=json.dumps(args).encode(),
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
                              timeout=timeout).stdout

    def __call__(self, name, args, timeout):
        args = dict(args)
        if name == "screenshot":
            return [image(self.invoke(name, dict(width=DISPLAY[0], height=DISPLAY[1]), timeout))]
        for field in ("coordinate", "start_coordinate"):
            if field in args:
                args[field] = point(args[field], self.size)
        if name == "wait":
            duration = args.get("duration")
            if type(duration) not in (int, float) or not 0 <= duration <= 300:
                raise ValueError("invalid wait")
            if duration >= timeout:
                raise TimeoutError
            time.sleep(duration)
        else:
            stamp = (time.monotonic() - self.started) * 1000
            self.invoke(name, args, timeout)
            if self.first_input_ms is None:
                self.first_input_ms = stamp
            self.inputs += 1
            elapsed = (time.monotonic() - self.started) - stamp / 1000
            time.sleep(min(.5, max(0, timeout - elapsed)))
        return "OK"


def image(data):
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(data).decode("ascii")}}


def prune(messages):
    images = [block for message in messages for block in message["content"]
              if block.get("type") == "tool_result" and isinstance(block["content"], list)
              and any(item.get("type") == "image" for item in block["content"])]
    for block in images[:-IMAGES]:
        block["content"] = "Older screenshot omitted."


def request(base, payload, timeout):
    url = urlsplit(base)
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.username or url.password or url.query or url.fragment):
        raise ValueError("expected guest loopback proxy")
    conn = http.client.HTTPConnection(url.hostname, url.port, timeout=timeout)
    try:
        conn.request("POST", url.path.rstrip("/") + "/v1/messages", json.dumps(payload),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise OSError("provider error")
        data = response.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            raise ValueError("oversized reply")
        return json.loads(data)
    finally:
        conn.close()


def blocks(reply):
    content = reply["content"]
    stop = reply["stop_reason"]
    if stop not in STOPS or not isinstance(content, list) or (not content and stop != "refusal"):
        raise ValueError("invalid content or stop reason")
    ids = set()
    for block in content:
        kind = block["type"]
        if kind == "text" and isinstance(block.get("text"), str):
            continue
        if kind in ("thinking", "redacted_thinking"):
            continue
        if (kind != "tool_use" or block.get("toolset_name") != "computer"
                or block.get("name") not in (*ACTIONS, *DISABLED) or not isinstance(block.get("input"), dict)
                or not isinstance(block.get("id"), str) or not block["id"] or block["id"] in ids):
            raise ValueError("invalid tool use")
        ids.add(block["id"])
    if bool(ids) != (reply["stop_reason"] == "tool_use"):
        raise ValueError("invalid stop reason")
    return content


def run(base, phrase, budget, desktop):
    started = time.monotonic()
    deadline = started + budget["timeout_seconds"]
    messages = [{"role": "user", "content": [{"type": "text", "text": phrase}]}]
    requests, steps, answer = [], 0, ""
    stop = "request_limit"
    for _ in range(budget["max_requests"]):
        now = time.monotonic()
        if now >= deadline:
            stop = "time_limit"
            break
        receipt = dict(model=MODEL, input_tokens=None, cached_tokens=None,
                       cache_write_tokens=None, output_tokens=None)
        requests.append(receipt)
        try:
            reply = request(base, dict(model=MODEL, max_tokens=budget["max_output_tokens"],
                                       system=SAFETY, messages=messages,
                                       output_config={"effort": "low"},
                                       tools=[{"type": TOOL, "configs": {
                                           name: {"enabled": False} for name in DISABLED
                                       }}]), deadline - now)
        except TimeoutError:
            stop = "time_limit"
            break
        except (OSError, http.client.HTTPException):
            stop = "server_error"
            break
        except ValueError:
            stop = "malformed_reply"
            break
        finally:
            receipt["latency_ms"] = (time.monotonic() - now) * 1000
        try:
            usage = reply["usage"]
            raw, cached, written, output = [usage.get(key, default) for key, default in (
                ("input_tokens", None), ("cache_read_input_tokens", 0),
                ("cache_creation_input_tokens", 0), ("output_tokens", None))]
            if not all(type(n) is int and n >= 0 for n in (raw, cached, written, output)):
                raise ValueError("invalid usage")
            if reply.get("model") != MODEL:
                raise ValueError("model mismatch")
            receipt.update(input_tokens=raw+cached+written, cached_tokens=cached,
                           cache_write_tokens=written, output_tokens=output)
            content = blocks(reply)
        except (ValueError, KeyError, TypeError, AttributeError):
            stop = "malformed_reply"
            break
        answer = "\n".join(b["text"] for b in content if b["type"] == "text")
        if "CONFIRMATION_REQUIRED" in answer or reply["stop_reason"] == "refusal":
            stop = "confirmation_required" if "CONFIRMATION_REQUIRED" in answer else "refusal"
            break
        if reply["stop_reason"] != "tool_use":
            stop = reply["stop_reason"]
            break
        results, failed, exhausted = [], False, False
        for block in (b for b in content if b["type"] == "tool_use"):
            remaining = deadline - time.monotonic()
            if not failed and (remaining <= 0 or steps >= budget["max_steps"]):
                stop = "time_limit" if remaining <= 0 else "step_limit"
                exhausted = True
                break
            result = dict(type="tool_result", tool_use_id=block["id"], toolset_name="computer")
            if failed:
                result.update(content=HALTED, is_error=True)
            else:
                steps += 1
                try:
                    if block["name"] not in ACTIONS:
                        raise ValueError("disabled computer action")
                    result["content"] = desktop(block["name"], block["input"], remaining)
                except (TimeoutError, subprocess.TimeoutExpired):
                    stop, exhausted = "time_limit", True
                    break
                except (OSError, ValueError, subprocess.CalledProcessError):
                    result.update(content="Computer action failed.", is_error=True)
                    failed = True
            results.append(result)
        if exhausted:
            break
        messages.extend([dict(role="assistant", content=content), dict(role="user", content=results)])
        prune(messages)
    return dict(stop=stop, final_answer=answer, requests=requests, model_calls=len(requests),
                wall_ms=(time.monotonic()-started)*1000, inputs=desktop.inputs,
                first_input_ms=desktop.first_input_ms, steps=steps)
