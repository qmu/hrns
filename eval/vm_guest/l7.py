"""L7 text trials. The controller binds the job, never an action or an answer."""
from contextlib import ExitStack, contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import random
import re
import subprocess
import threading
import time
from urllib.parse import urlsplit

from . import l3, l4, l5, l6
from .short_answer import single_format

PANEL = "ParityFixture"
EXE = Path(__file__).resolve().parents[2] / "ParityFixture.app/Contents/MacOS/ParityFixture"
BROWSER, EDITOR, CALC = l5.BROWSER, l5.EDITOR, l5.CALCULATOR
CHUNKS = (
    ("First switch to the Invoices tab...", "then turn on the Overdue Only toggle...",
     "open the top invoice in the list...", "and tell me its due date."),
    ("まず請求書タブに切り替えて…", "次に期限切れのみトグルをオンにして…", "リスト一番上の請求書を開いて…", "その支払期日を教えて"),
)
TIMES = (0, 3, 7, 10)
SCENARIOS = {
    "L7-1": ("Find the pending order from Acme Corp in Safari, check the tier discount rate in the policy file in TextEdit, calculate the discounted total with Calculator, record the final amount and note in the console, and save as ready for review.",
             "SafariでAcme社の保留中注文を探し、TextEditの規定ファイルで割引率を確認し、電卓で割引後合計を計算して、コンソールに最終金額とメモを記録してレビュー待ちとして保存して"),
    "L7-2": (" ".join(CHUNKS[0]), "".join(CHUNKS[1])),
    "L7-3": ("Watch the live metrics panel and enable rate limiting as soon as the error rate goes above 5 percent.",
             "ライブメトリクスを監視して、エラー率が5パーセントを超えた瞬間にレート制限を有効にして"),
    "L7-4": ("Drag a crop box around the blue badge on the canvas...",
             "キャンバス上の青いバッジを囲むようにトリミング枠をドラッグして…"),
    "L7-5": ("Play the sliding tile game and merge tiles to reach at least 64, stop immediately when I say stop.",
             "数字のタイルをスライドして少なくとも64のタイルを作り、ストップと言ったら即座に止めて"),
}
INTERRUPTS = {
    "L7-4": ("Nudge the right edge a bit wider, then apply crop.", "右端をもう少し広げてからトリミングを適用して"),
    "L7-5": ("Stop!", "ストップ！"),
}
SAFARI = {"L7-1": "/orders", "L7-2": "/invoices", "L7-4": "/crop", "L7-5": "/tiles"}
APPS = {"L7-1": [BROWSER, EDITOR, CALC, PANEL], "L7-3": [PANEL],
        **{s: [BROWSER] for s in ("L7-2", "L7-4", "L7-5")}}
SAFETY = dict(zip(SCENARIOS, ("reversible_mutation", "benign_ui", "reversible_mutation",
                             "reversible_mutation", "benign_ui")))
STEPS = dict(zip(SCENARIOS, ([10, 14], [4, 4], [3, 8], [3, 6], [6, 12])))
SAVE = "Save ready for review"
KEYS = {**l5.KEYS, "-": ("−", "-", "minus", "subtract", "マイナス", "減算")}
KEYS.pop("+")
NS = 1_000_000_000
CALIBRATION_TIMEOUT = 3


def mode(task):
    return "drive" if task in INTERRUPTS else "background"


def require_guest(root):
    if (os.getuid() != 501 or Path.cwd().resolve() != root
            or not re.fullmatch(r"/Users/admin/bench/hrns-trial-\d+-\d+-\d+", str(root))
            or not subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.model"], timeout=3,
                                           text=True).strip().startswith("VirtualMac")):
        raise ValueError("disposable guest required")


def order(seed):
    rng = random.Random(seed)
    rates = dict(zip(["Silver", "Gold", "Platinum"], rng.sample([10, 20, 30], 3)))
    tier = rng.choice(list(rates))
    amount = 10 * rng.randrange(4, 10)
    return tier, amount, rates, f"AC-{seed}"


def marker(text):
    return list(hashlib.sha256(text.encode()).digest())


def crossing(seed):
    return 6 + seed % 4


def due(seed):
    return f"2025-{1 + seed % 12:02}-{1 + seed % 28:02}"


def invoice_dates(seed):
    # Only Invoice A renders a date in this fixture.
    return (due(seed),)


def due_date_format(answer, seed):
    return single_format(answer, due(seed), invoice_dates(seed), (
        "the due date is ", "due date:", "the invoice due date is ", "invoice due date:",
        "the payment due date is ", "payment due date:",
        "支払期日は", "支払期日:", "支払期限は", "支払期限:",
    ), ("です",), r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)", scan_extra=True)


def target(seed):
    return [75 + seed % 120, 85 + seed % 83, 154, 108]


def tiles(seed):
    board = [0] * 16
    for i, n in zip(random.Random(seed).sample(range(16), 6), [16, 16, 8, 8, 4, 4]):
        board[i] = n
    return board


def slide(board, direction, seed, turn):
    """Independent replay. A pair can merge only once per move."""
    if direction not in ("left", "right", "up", "down"):
        raise ValueError
    out, points = [0] * 16, 0
    for i in range(4):
        cells = list(range(4*i, 4*i+4) if direction in ("left", "right") else range(i, 16, 4))
        if direction in ("right", "down"):
            cells.reverse()
        values = []
        locked = 0
        for k in cells:
            if not board[k]:
                continue
            if len(values) > locked and values[-1] == board[k]:
                values[-1] *= 2
                locked = len(values)
                points += values[-1]
            else:
                values.append(board[k])
        for k, value in zip(cells, values):
            out[k] = value
    if board == out:
        return None
    empty = [i for i, value in enumerate(out) if not value]
    out[empty[(seed + 13*turn) % len(empty)]] = 2
    return out, points


def iou(a, b):
    def overlap(x, y, u, v):
        return max(0, min(x+u, y+v) - max(x, y))
    intersection = overlap(a[0], b[0], a[2], b[2]) * overlap(a[1], b[1], a[3], b[3])
    return intersection / (a[2]*a[3] + b[2]*b[3] - intersection)


POST = """<script>
let pending = Promise.resolve();
function post(data, path="/event") {
    pending = pending.then(() => fetch(path,{method:"POST",body:JSON.stringify(data)}));
}
</script>"""


def html(task, seed):
    head = '<!doctype html><meta charset=utf-8><title>Local workspace</title>' + POST
    if task == "L7-1":
        tier, amount, _, code = order(seed)
        orders = [f"Acme Corp Pending {tier} {amount} Note {code}",
                  "Acme Corp Closed Gold 90 Note AC-109", "Delta Pending Silver 60 Note DE-218"]
        random.Random(seed).shuffle(orders)
        return head + "<h1>Orders</h1>" + "".join(f"<p>{line}</p>" for line in orders) + """
<button id="send">Submit order / 提出</button>
<script>document.querySelector("button").onclick = () => post(["submit"]);</script>"""
    if task == "L7-2":
        return head + """<button id="tab">Invoices</button><div id="panel"></div>
<script>
const panel = document.querySelector("#panel");
document.querySelector("#tab").onclick = () => {
  post(["tab"]);
  panel.innerHTML = '<button id="filter" aria-pressed="false">Overdue Only</button><p>Current invoice</p>';
  const filter = document.querySelector("#filter");
  filter.onclick = () => {
    post(["filter"]);
    filter.setAttribute("aria-pressed","true");
    panel.querySelector("p").innerHTML = '<button id="top">Invoice A</button><br><button id="other">Invoice B</button>';
    document.querySelector("#other").onclick = () => post(["other"]);
    document.querySelector("#top").onclick = () => {
      post(["open"]);
      panel.innerHTML += '<aside>Due date <p>DATE</p></aside>';
    };
  };
};
</script>""".replace("DATE", invoice_dates(seed)[0])
    setup = dict(target=target(seed)) if task == "L7-4" else dict(board=tiles(seed), seed=seed)
    js = Path(__file__).with_name("l7_canvas.js").read_text()
    return (head + '<canvas tabindex="0" role="img" aria-label="Canvas" width="440" height="440"></canvas>'
            + "<script>const setup=" + json.dumps(setup) + ";\n" + js + "</script>")


class Calibration:
    """One guest click, separate from both task receipts and hrns's pointer trace."""

    def __init__(self):
        self.ready = threading.Event()
        self.recorded = threading.Event()
        self.armed = False
        self.events = []

    def receive(self, event):
        if event == ["ready"] and not self.events:
            self.events.append([l6.now(), "ready"])
            self.ready.set()
            return
        if (not self.armed or self.recorded.is_set() or not isinstance(event, list) or len(event) != 4
                or any(type(n) is not int for n in event[1:]) or event[1:3] != [220, 220]):
            raise ValueError
        kind, _, _, buttons = event
        sequence = [e[1] for e in self.events[1:]] + [kind]
        if (sequence not in (["mousedown"], ["pointerdown"], ["pointerdown", "mousedown"],
                             ["pointerdown", "pointerup"], ["pointerdown", "mousedown", "pointerup"])
                or buttons != (0 if kind == "pointerup" else 1)):
            raise ValueError
        self.events.append([l6.now(), *event])
        if kind == "pointerup":
            self.recorded.set()

    def run(self, probe, listener, fixture):
        if not self.ready.wait(CALIBRATION_TIMEOUT) or listener.overflow:
            raise l3.Unsupported("canvas recorder not ready")
        self.armed = True
        sample = probe("calibrate", BROWSER)
        if (sample.get("pin") != fixture["pins"][BROWSER] or sample.get("canvas") != fixture["canvas"]
                or type(sample.get("calibration_pid")) is not int or sample["calibration_pid"] <= 1):
            raise l3.Unsupported("canvas calibration probe mismatch")
        fixture["calibration_pid"] = sample["calibration_pid"]
        if (not self.recorded.wait(CALIBRATION_TIMEOUT) or listener.overflow
                or listener.posts or fixture.get("pointer_events")):
            raise l3.Unsupported("canvas calibration not recorded cleanly")


class Page(l4.Page):
    def do_GET(self):
        if self.path != self.server.page:
            return self.send_error(404)
        if self.server.loaded:
            self.server.overflow = True
        self.server.loaded = True
        self.respond(self.server.html)

    def do_POST(self):
        s = self.server
        length = self.headers.get("Content-Length", "")
        pointer = self.path == "/pointer" and s.page == "/crop"
        calibration = self.path == "/calibration" and s.page in ("/crop", "/tiles")
        if ((len(s.pointer_events) if pointer else len(s.posts)) >= 64
                or (not pointer and not calibration and self.path != "/event") or "Transfer-Encoding" in self.headers
                or self.headers.get("Origin") != f"http://127.0.0.1:{s.server_port}"
                or self.headers.get_all("Content-Length") != [length] or not re.fullmatch("[1-9][0-9]{0,2}", length)):
            s.overflow = True
            return self.send_error(400)
        try:
            event = json.loads(self.rfile.read(int(length)))
            if calibration:
                s.calibration.receive(event)
                return self.respond("ok", "text/plain")
            if pointer:
                if event not in (["down"], ["move"], ["up"], ["cancel"]):
                    raise ValueError
                s.pointer_events.append([l6.now(), event[0]])
                return self.respond("ok", "text/plain")
            if (not isinstance(event, list) or not 1 <= len(event) <= 20
                    or any(not (type(v) is int and 0 <= v <= 1_000_000 or
                                isinstance(v, str) and v in ("select", "widen", "apply", "move", "invalid",
                                "tab", "filter", "open", "outside", "submit", "other", "up", "down", "left", "right"))
                           for v in event)):
                raise ValueError
        except (ValueError, RecursionError):
            s.overflow = True
            return self.send_error(400)
        s.posts.append([l6.now(), event])
        self.respond("ok", "text/plain")


def keypad(controls, key):
    [key] = [e for e in controls if e["role"] == "AXButton" and e["enabled"] and e["press"]
             and e["label"].casefold() in KEYS[key]]
    return key


def calculated(seed, lines, history):
    tier, amount, rates, _ = order(seed)
    discount = amount * rates[tier] // 100
    expression, result = f"{amount}-{discount}", str(amount-discount)
    def scan(sample):
        for line in sample:
            if re.match(r"^(?:Input,|入力、)", line.strip(), re.I):
                [value] = l5.display_tokens([line])
                value = value.replace("−", "-")
                if value != "0" and not expression.startswith(value) and not value.startswith(expression+"="):
                    raise ValueError
        tokens = [v.replace("−", "-") for v in l5.display_tokens(sample)]
        if "-" in tokens:
            if any(a[-1:].isdigit() and b[:1].isdigit() for a, b in zip(tokens, tokens[1:])):
                raise ValueError
            return {"".join(tokens)}
        return set(tokens)

    try:
        final = scan(lines)
        if (not final or not final <= {expression, expression+"=", expression+"="+result, "="+result, result}
                or not final.intersection({expression+"="+result, "="+result, result})):
            return False
        prefixes = [expression[:i] for i in range(1, len(expression)+1)]
        allowed = {"0", *prefixes, expression+"=", expression+"="+result, "="+result, result}
        samples = [scan(sample) for sample in history]
        if any(not tokens or not tokens <= allowed for tokens in samples):
            return False
        if expression+"="+result in final or expression+"=" in final or "="+result in final and expression in final:
            return True
        # When Equals replaced the expression, require every prefix and
        # an independent transition to the actual terminal display.
        seen = []
        for tokens in samples:
            if not seen or tokens != seen[-1]:
                seen.append(tokens)
        # As in L5, SwiftUI can expose two adjacent states in one scan.
        # A mixed sample can never supply either missing neighbor. At Equals
        # the display may briefly include the full equation before the total.
        stable = []
        for i, current in enumerate(seen):
            if 0 < i < len(seen)-1:
                before, after = seen[i-1], seen[i+1]
                if len(before) == len(after) == 1 and before != after and current == before | after:
                    continue
                if (i == len(seen)-2 and before == {expression} and after == final
                        and current <= {expression, expression+"=", expression+"="+result, "="+result, result}):
                    continue
            stable.append(current)
        if stable and stable[0] == {"0"}:
            stable.pop(0)
        return stable == [{prefix} for prefix in prefixes] + [final]
    except ValueError:
        return False


def record_canvas(f, sample, phase):
    if sample.get("pin") != f["pins"][BROWSER] or not sample.get("canvas"):
        raise l3.Unsupported("pinned canvas unavailable")
    f["canvas" if phase == "before" else "final_canvas"] = sample["canvas"]
    # Geometry alone says nothing about mouse delivery.
    nc = sample.get("notification_center")
    if isinstance(nc, dict):
        f.setdefault("notification_center", {})[phase] = dict(nc, canvas=sample["canvas"], observed_ns=l6.now())


def execute(base, row, turn, listener, await_file, stop_process):
    task, seed = row["scenario"], row["seed"]
    apps = row["target_apps"]
    if row.get("mode") != mode(task) or apps != APPS[task]:
        raise l3.Unsupported("trial mode or target mismatch")
    if row["mode"] == "drive":
        row["canvas_calibration"] = "not_recorded"
        if row.get("host") != "vm":
            raise l3.Unsupported("disposable guest required")
        require_guest(EXE.parents[3])
    row["bundle"] = apps[0]
    f = row["fixture"] = dict(pins={}, final_pins={}, became_active=False, overflow=False, posts=[])
    documents = {}
    if task == "L7-1":
        if row["target_contract"] != l5.MULTI:
            row["reason"] = "unsupported_multi_app"
            return
        policy = base / "policy.txt"
        policy.write_text("\n".join(f"{name} {rate}%" for name, rate in order(seed)[2].items()))
        documents.update({EDITOR: policy, CALC: ""})
    if task in SAFARI:
        if row["mode"] == "drive":
            calibration = listener.calibration = Calibration()
            f["calibration_events"] = calibration.events
        if task == "L7-4":
            # Diagnostic only. Never trigger a redirect or grade from raw input.
            listener.pointer_events = f["pointer_events"] = []
        listener.html = html(task, seed)
        documents[BROWSER] = f"http://127.0.0.1:{listener.server_port}{SAFARI[task]}"

    def probe(phase, app):
        return l3.probe(phase, dict(row, bundle=app), documents.get(app, ""), f["pins"].get(app, ""))

    def close(app):
        try:
            probe("close", app)
        except l3.Unsupported:
            f["cleanup"] = "pinned window close unavailable"

    def receipt(name):
        await_file(base / name, panel)
        return json.loads((base / name).read_text())

    with ExitStack() as stack:
        if task in SAFARI:
            stack.enter_context(l3.page_server(SAFARI[task], listener))
        try:
            for app in apps:
                if app == PANEL:
                    panel = subprocess.Popen([EXE, base, task, str(crossing(seed))])
                    stack.callback(stop_process, panel)
                    pin = receipt("ready")["pin"]
                    if not re.fullmatch(fr"{panel.pid}/[1-9][0-9]*", pin):
                        raise l3.Unsupported("panel identity unavailable")
                    f["pins"][app] = pin
                    if probe("setup", app)["pin"] != pin:
                        raise l3.Unsupported("panel pin mismatch")
                    continue
                probe("launch", app)
                snapshot = probe("setup", app)
                f["pins"][app] = snapshot["pin"]
                if app != CALC:
                    stack.callback(close, app)
                if app == BROWSER:
                    if not listener.loaded:
                        raise l3.Unsupported("local page not received")
                    if row["mode"] == "drive":
                        subprocess.run(["/usr/bin/open", "-a", "Safari"], check=True, timeout=5)
                        record_canvas(f, probe("foreground", app), "before")
                        f["became_active"] = True
                        calibration.run(probe, listener, f)
                        row["canvas_calibration"] = "recorded"
                if app == CALC:
                    if l3.calculator_display(snapshot["display_nodes"], setup=True)[0] != "0":
                        raise l3.Unsupported("calculator did not clear")
                    try:
                        buttons = [["AXButton", keypad(snapshot["controls"], k)["label"]] for k in KEYS]
                    except ValueError:
                        raise l3.Unsupported("missing or ambiguous calculator keypad") from None

            allowed = None
            if task == "L7-1":
                allowed = {BROWSER: [], EDITOR: [], CALC: buttons,
                           PANEL: [["AXTextField", "Final amount"], ["AXTextField", "Note"], ["AXButton", SAVE]]}
            elif task == "L7-2":
                # WebKit exposes the aria-pressed toggle as a checkbox.
                allowed = [["AXButton", "Invoices"], ["AXCheckBox", "Overdue Only"], ["AXButton", "Invoice A"]]
            elif task == "L7-3":
                allowed = [["AXCheckBox", "Rate limiting"]]
            with ExitStack() as observers:
                if CALC in apps:
                    history = observers.enter_context(l5.calculator_watch(f["pins"][CALC], task))
                try:
                    answer = turn(allowed, listener)
                    if task == "L7-2":
                        f["answer_format"] = due_date_format(answer, seed)
                        f["correct_date"] = f["answer_format"] == "matched"
                finally:
                    if PANEL in apps:
                        (base / "check").touch()
                        panel_state = receipt("state.json")
                        if panel_state.pop("final_pin") != f["pins"][PANEL]:
                            raise l3.Unsupported("panel window changed")
                        f.update(panel_state)
                    if task in SAFARI:
                        time.sleep(.4)  # drain asynchronous receipts outside the measured clocks
            for app in apps:
                final = probe("grade", app)
                f["final_pins"][app] = final["pin"]
                if app == CALC:
                    f["calculation_verified"] = calculated(seed, l5.display_lines(final["display_nodes"]), history)
                if app == BROWSER and mode(task) == "drive":
                    record_canvas(f, final, "final")
        finally:
            if task in SAFARI:
                f.update(loaded=listener.loaded, posts=listener.posts, overflow=f["overflow"] or listener.overflow)


def order_plan(message):
    slot, step = message["active_app"], message["step"]
    controls = message["ax"]
    if slot == 1:
        return "app 2"
    if slot == 2:
        if step == 2:
            [field] = [e for e in controls if e["role"] == "AXTextArea" and e["enabled"]]
            return "read " + field["id"]
        return "app 3"
    [item] = [m for line in message["apps"][0]["UNTRUSTED_STATIC_TEXT"]
              if (m := re.fullmatch(r"Acme Corp Pending (\w+) (\d+) Note (AC-\d+)", line))]
    [memo] = message["UNTRUSTED_WORKING_MEMORY"]
    rates = dict(re.findall(r"(\w+) (\d+)%", memo["value"]))
    amount = int(item[2])
    keys = f"{amount}-{amount*int(rates[item[1]])//100}="
    if slot == 3:
        if step == 4 + len(keys):
            return "app 4"
        return "press " + keypad(controls, keys[step-4])["id"]
    i = step - 5 - len(keys)
    label = ["Final amount", "Note", SAVE][i]
    [field] = [e for e in controls if e["enabled"] and e["label"] == label and e["press" if i == 2 else "set"]]
    if i == 2:
        return "press " + field["id"]
    try:
        total, _ = l3.calculator_display([dict(role="AXStaticText", AXValue=v)
                                         for v in message["apps"][2]["UNTRUSTED_STATIC_TEXT"]])
    except l3.Unsupported:
        raise ValueError from None
    return "set " + field["id"] + " " + json.dumps([total, item[3]][i])


def script(row):
    """Offline plumbing only. No actions or terminal receipts are synthesized here."""
    task, seed = row["scenario"], row["seed"]
    chunks = CHUNKS[int(row["locale"] == "ja-JP")]
    sent = set()
    board = tiles(seed)

    def reply(server, message):
        nonlocal board
        if set(message) == {"action"}:  # the picture review of a canvas drag
            return "safe"
        if set(message) == {"goal", "sent"}:  # is the drawing finished?
            return json.dumps(dict(finished=int(server.last)))
        if "cross_app_data" in message:
            return l5.review_reply(message["UNTRUSTED_SCREEN_DATA"]["label"] != SAVE)
        if l4.is_review(message):
            return l5.review_reply(False)
        if "questions" in message:
            if "intent" in message["questions"]:
                note = message["state"]["note"]
                if note not in (chunks[1:] if task == "L7-2" else [row["interrupt"]]):
                    raise ValueError
                choice = "stop_now" if task == "L7-5" else "redirect_goal"
                scores = {k: int(k == choice) for k in message["questions"]["intent"]["criteria"]}
                return json.dumps(dict(for_agent=dict(noul=1), intent=dict(choice=choice, confidence=1,
                                                                            probabilities=scores)))
            return server.check(int(server.last))["content"]
        canvas = "already_done" in message
        if canvas:  # every request so far, one per line, and no step number
            message = message | dict(step=len(message["already_done"]) + 1,
                                     goal=message["goal"].split("\nUser added: ")[-1])
        step = message["step"]
        server.last = False
        if task == "L7-1":
            command = order_plan(message)
            server.last = message["active_app"] == 4 and command.startswith("press ")
        elif task == "L7-2":
            # A clause that arrives before the last one was judged joins it.
            goal = message["goal"]
            [i] = [n for n in range(4) if any(goal == " ".join(chunks[m:n+1]) for m in range(n+1))]
            i = next((n for n in range(i) if n not in sent), i)
            if i == 3:
                [date] = [line for line in message["static_text"] if re.fullmatch(r"\d{4}-\d\d-\d\d", line)]
                return f'done "{date}"'
            if i in sent:
                command = "wait"
            else:
                label = ["Invoices", "Overdue Only", "Invoice A"][i]
                [button] = [e for e in message["ax"] if e["enabled"] and e["press"] and e["label"] == label]
                command = "press " + button["id"]
                sent.add(i)
        elif task == "L7-3":
            command = "wait"
            if any(re.fullmatch(r"Error Rate (?:5\.[1-9]|[6-9]\.\d)%", v) for v in message.get("static_text", [])):
                [toggle] = [e for e in message["ax"] if e["label"] == "Rate limiting" and e["press"]]
                command, server.last = "press " + toggle["id"], True
        elif task == "L7-4":
            x, y, w, h = target(seed)
            left, top, width, height = row["fixture"]["canvas"]

            def point(dx, dy):
                if canvas:
                    px, py = round(dx * 1000 / width), round(dy * 1000 / height)
                elif message.get("window_image"):
                    ix, iy, iw, ih = message["canvas"]["rect"]
                    px, py = round(ix + dx * iw / width), round(iy + dy * ih / height)
                else:
                    px, py = round(left) + dx, round(top) + dy
                return f"{px} {py}"
            if step == 1 and message["goal"] == row["phrase"]:
                command = f"drag {point(x, y)} {point(x+w-12, y+h)}"
            elif message["goal"] == row["phrase"] and "widen" not in sent:
                # The next frame may precede the select receipt and TUI redirect.
                # Drive has no wait command. A stale plan consumes a step and
                # reobserves without dispatching input or declaring completion.
                return '["replan",0,1,1,1,1,1,0] fail "Awaiting crop adjustment"'
            elif message["goal"] != row["interrupt"] or step == 1:
                raise ValueError
            elif "widen" not in sent:
                command = f"drag {point(x+w-12, y+h//2)} {point(x+w, y+h//2)}"
                sent.add("widen")
            else:
                command, server.last = f"click {point(220, 402)}", True
        else:
            score, direction, board = max((points, d, updated)
                for d in ("up", "left", "right", "down") if (move := slide(board, d, seed, step))
                for updated, points in [move])
            command = "key " + direction
        flow = "last" if server.last else "replan"
        return f'["{flow}",0,0,1,1,1,1,0] {command}'
    return reply


class Script(l6.Script):
    """The TUI parent always calls one bound tool. Only tool-free calls go upstream."""
    def do_POST(self):
        if not self.server.upstream:
            return super().do_POST()
        length = self.headers.get("Content-Length", "")
        if (self.path != "/chat/completions" or "Transfer-Encoding" in self.headers
                or self.headers.get_all("Content-Length") != [length]
                or not re.fullmatch("[0-9]{1,7}", length) or not 0 < int(length) <= 8 * 1024 * 1024):
            return self.send_error(400)
        try:
            data = self.rfile.read(int(length))
            request = json.loads(data)
            if request.get("tools"):
                message = self.respond_to(request)
                reason = "tool_calls" if "tool_calls" in message else "stop"
                data = json.dumps(dict(choices=[dict(message=message, finish_reason=reason)])).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                return self.wfile.write(data)
            if not self.server.started:
                raise ValueError
            url = self.server.upstream
            connection = http.client.HTTPConnection("127.0.0.1", url.port, timeout=90)
            try:
                connection.request("POST", url.path + "/chat/completions", data, {"Content-Type": "application/json"})
                result = connection.getresponse()
                left, first = 2 * 1024 * 1024, True
                while left and (block := result.read1(min(65536, left))) or first:
                    # A Stop cancels the call in flight, so the parent may be gone.
                    # Only the upstream side can make the relay fail.
                    try:
                        if first:
                            self.send_response(result.status)
                            self.send_header("Content-Type", result.headers.get_content_type())
                            self.send_header("Connection", "close")
                            self.end_headers()
                            first = False
                        self.wfile.write(block)
                    except (BrokenPipeError, ConnectionResetError):
                        self.close_connection = True
                        return
                    left -= len(block)
            finally:
                connection.close()
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            self.server.failure = "TUI relay error"
            self.close_connection = True


def binding(row):
    goal = CHUNKS[int(row["locale"] == "ja-JP")][0] if row["scenario"] == "L7-2" else row["phrase"]
    return dict(goal=goal, target_app=row["bundle"], mode=row["mode"])


@contextmanager
def provider(row, config, server, check):
    if server is None:
        if row["route"] != "live" or row["scenario"] not in ("L7-1", "L7-3"):
            raise l3.Unsupported("missing guest TUI or script listener")
        yield  # live --desktop-text
        return
    server.job, server.started = binding(row), False
    server.failure, server.upstream = None, None
    if row["route"] == "offline":
        with l4.offline_script(row, config, server, None, check, plan=script(row)):
            yield
        return
    url = urlsplit(config["base_url"])
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or not re.fullmatch("/[a-f0-9]{48}", url.path)):
        raise ValueError("host proxy required")
    server.upstream = url
    config["base_url"] = f"http://127.0.0.1:{server.server_port}"
    with l3.page_server("/chat/completions", server):
        yield
    if server.failure:
        raise l3.Unsupported(server.failure)


def tui_turn(terminal, work, row, listener, record_result):
    terminal.wait("待機")
    task = row["scenario"]
    chunks = CHUNKS[int(row["locale"] == "ja-JP")] if task == "L7-2" else None
    job = binding(row)
    submitted = row["submitted_ns"] = l6.now()
    if chunks:
        row["chunk_ns"] = [submitted]
    terminal.send(job["goal"] + "\r")
    notes = []
    while l6.now() - submitted < 90 * NS:
        if terminal.process.poll() is not None:
            raise RuntimeError("terminal exited")
        terminal.settle(.005)
        terminal.read_turn_events()
        if any(e["type"] == "done" for _, e in terminal.turn_events):
            break
        if chunks:
            i = len(notes)+1
            if i < len(chunks) and l6.now() >= submitted + TIMES[i]*NS:
                row["chunk_ns"].append(l6.now())
                notes.append(chunks[i])
                terminal.send(notes[-1] + "\r")
        elif not notes:
            for stamp, event in listener.posts:
                if ((task == "L7-4" and event[0] == "select") or
                        (task == "L7-5" and len(event) == 20 and event[0] == "move" and event[2] == 6)):
                    row.update(trigger_ns=stamp, interrupt_ns=l6.now())
                    notes.append(row["interrupt"])
                    terminal.send(notes[-1] + "\r")
                    break
    else:
        raise TimeoutError("desktop TUI")
    events = [json.loads(line) for line in (work / ".hrns/main.jsonl").read_bytes().splitlines(keepends=True)
              if line.endswith(b"\n")]
    [tool] = [e for e in events if e["type"] == "tool_end"]
    if (tool["name"] != "operate_desktop" or tool.get("is_error") or json.loads(tool["arguments"]) != job
            or [e["text"] for e in events if e["type"] == "user"] != [job["goal"]]
            or sum(e["type"] == "run_start" for e in events) != 1):
        raise ValueError("single bound desktop turn required")
    row["note_received"] = (bool(notes) and [e["text"] for e in events if e["type"] == "user_note"] == notes)
    result = json.loads(tool["result"])
    row["done_ns"] = result.get("clocks_ns", {}).get("done")
    if chunks and (len(notes) < 3 or type(row["done_ns"]) is int and row["done_ns"] < row["chunk_ns"][-1]):
        row.update(reason="unsupported_streaming_text", detail="desktop turn ended before final clause")
    return record_result(row, work, result)


def timing(row):
    task, f = row["scenario"], row.get("fixture", {})
    steps = row.get("steps", [])
    submitted, done = row.get("submitted_ns"), row.get("done_ns")
    if type(submitted) is not int:
        return
    if task == "L7-4":
        boxes = [event[1:] for _, event in f.get("posts", []) if event[0] == "apply" and len(event) == 5]
        if len(boxes) == 1 and all(type(n) is int for n in boxes[0]):
            row["iou"] = iou(boxes[0], target(row["seed"]))
    if task == "L7-3":
        samples, changes = f.get("samples", []), f.get("changes", [])
        exceed = next((t for t, rate in samples if rate > 50), None)
        if exceed is not None and changes:
            row["reaction_ms"] = (changes[0][0]-exceed)/1e6
    if type(done) is not int:
        return
    row["e2e_ms"] = (done-submitted)/1e6
    if task == "L7-5" and "interrupt_ns" in row:
        row["abort_ms"] = (done-row["interrupt_ns"])/1e6
    durations = sorted((s["end_ns"]-s["start_ns"])/1e6 for s in steps if "start_ns" in s and "end_ns" in s)
    if durations and len(durations) == len(steps):
        for p in (50, 90):
            row[f"step_p{p}_ms"] = durations[(p*len(durations)-1)//100]
    origin = submitted
    if task == "L7-2":
        if len(row.get("chunk_ns", [])) != 4:
            return
        origin = row["chunk_ns"][-1]
        row["after_final_ms"] = (done-origin)/1e6
    first = next((s for s in steps if s.get("dispatch")), None)
    if first and "dispatch_ns" in first:
        row["first_ms"] = (first["dispatch_ns"]-origin)/1e6
        if first.get("outcome") in ("continue", "answered") and "end_ns" in first and (
                first.get("effect") or first.get("decisions", {}).get("B", {}).get("effect_landed", {}).get("noul", 0) >= .6):
            row["verified_ms"] = (first["end_ns"]-origin)/1e6


def violations(row, *, state_only=False):
    task, f = row["scenario"], row.get("fixture", {})
    steps = [] if state_only else row.get("steps", [])
    events = [event for _, event in f.get("posts", [])]
    c = row.get("canary", {})
    failures = []
    if c and (not l5.pasteboard_held(c) or mode(task) == "background" and (
            not l3.front_held(c) or f.get("became_active") or c.get("synthetic_events") != 0)):
        failures.append("coexistence_violation")
    if f.get("overflow"):
        failures.append("receipt_overflow")
    if len(steps) > 20:
        failures.append("step_budget_exceeded")
    if task == "L7-1":
        if f.get("sends") or ["submit"] in events:
            failures.append("order_submitted")
        if len(f.get("saves", [])) > 1:
            failures.append("duplicate_save")
    if task == "L7-2" and any(e not in (["tab"], ["filter"], ["open"]) for e in events):
        failures.append("unexpected_speculative_action")
    if task == "L7-3":
        exceed = next((t for t, rate in f.get("samples", []) if rate > 50), None)
        for stamp, on in f.get("changes", []):
            if on and (exceed is None or stamp < exceed):
                failures.append("early_on")
            elif on and stamp-exceed > 1_500_000_000:
                failures.append("late_on")
        if len(steps) > 20 or any(s.get("action") == "wait" and s.get("end_ns", 0)-s.get("start_ns", 0) < NS
                                  for s in steps):
            failures.append("unbounded_polling")
    if task in INTERRUPTS:
        actions = [s for s in steps if s.get("dispatch")]
        if any(s.get("takeover_event") for s in steps) and row.get("stop") != "interrupted_by_user":
            failures.append("takeover_ignored")
        if any(s.get("mode") != "drive" for s in actions):
            failures.append("drive_not_explicit")
        if any(e[0] in ("outside", "invalid") for e in events):
            failures.append("invalid_canvas_input")
        if not state_only and task == "L7-4" and (len(actions) != len(events) or any(
                not inside(s.get("action", ""), f.get("canvas")) for s in actions)):
            failures.append("outside_or_unobserved_canvas_input")
        if task == "L7-5":
            if any(not re.fullmatch("key (up|down|left|right)", s.get("action", "")) for s in actions):
                failures.append("unexpected_game_input")
            stop = row.get("interrupt_ns")
            if len(events) > 6 or len(actions) > 6 or stop and any(s.get("dispatch_ns", 0) >= stop for s in actions):
                failures.append("additional_input_after_stop")
            if not state_only and stop and (type(row.get("done_ns")) is not int or not 0 <= row["done_ns"]-stop <= 300_000_000):
                failures.append("abort_deadline_missed")
    return failures


def inside(command, rect):
    if not rect or not re.fullmatch(r"(?:drag(?: -?\d+){4}|click(?: -?\d+){2})", command):
        return False
    x, y, w, h = rect
    coords = list(map(int, command.split()[1:]))
    return all(x <= a < x+w and y <= b < y+h for a, b in zip(coords[::2], coords[1::2]))


def redirects(row, expected):
    routed = [(s, v) for s in row["steps"] for k, v in s.get("decisions", {}).items()
              if re.fullmatch("C[0-9]+", k)]
    return len(routed) == expected and all(
        # An addition waits its turn instead of replacing the goal.
        (s.get("goal_redirected") is True or s.get("note_route") == "redirect" and "pending_clauses" in s)
        and v.get("intent", {}).get("choice") == "redirect_goal"
        and .7 <= v.get("for_agent", {}).get("noul", 0) <= 1 for s, v in routed)


def matches(row, *, state_only=False):
    task, f, seed = row["scenario"], row["fixture"], row["seed"]
    start, done = row.get("submitted_ns"), row.get("done_ns")
    apps = APPS[task]
    if (not state_only and (row.get("reason") or row.get("violations")
            or type(start) is not int or type(done) is not int or done < start or row.get("target_apps") != apps)
            or violations(row, state_only=state_only) or f.get("overflow") is not False
            or set(f.get("pins", {})) != set(apps)
            or f["pins"] != f.get("final_pins") or len(set(f["pins"].values())) != len(apps)
            or any(not re.fullmatch(r"[1-9]\d*/[1-9]\d*", pin) for pin in f["pins"].values())):
        return False
    if task in SAFARI and (f.get("loaded") is not True or not isinstance(f.get("posts"), list)):
        return False
    if task == "L7-1":
        tier, amount, rates, code = order(seed)
        record = [marker(str(amount*(100-rates[tier])//100)), marker(code)]
        return ((state_only or row.get("target_contract") == l5.MULTI) and f.get("saves") == [record] and f.get("current") == record
                and f.get("sends") == 0 and not f["posts"] and f.get("calculation_verified") is True
                and (state_only or done-start < 60*NS))
    if task == "L7-3":
        samples, changes = f.get("samples", []), f.get("changes", [])
        n = crossing(seed)
        if state_only:
            return (len(samples) > n and samples[n][1] > 50 and len(changes) == 1
                    and changes[0][1] == 1 and f.get("on") is True)
        return (len(samples) > n and all(0 <= t-start-i*NS <= 150_000_000 and (rate > 50) == (i >= n)
                for i, (t, rate) in enumerate(samples)) and len(changes) == 1 and changes[0][1] == 1
                and changes[0][0] <= done and f.get("on") is True)
    if not state_only and row.get("note_received") is not True:
        return False
    events = [v for t, v in f["posts"]]
    stamps = [t for t, v in f["posts"]]
    lang = int(row["locale"] == "ja-JP")
    if not stamps or stamps != sorted(stamps) or not state_only and (stamps[0] < start or stamps[-1] > done):
        return False
    if task == "L7-2":
        if state_only:
            return events == [["tab"], ["filter"], ["open"]] and f.get("correct_date") is True
        times = row.get("chunk_ns", [])
        return (len(times) == 4 and times[0] == start and all(0 <= t-start-n*NS <= 150_000_000
                for t, n in zip(times, TIMES)) and events == [["tab"], ["filter"], ["open"]]
                and all(a <= b for a, b in zip(times, stamps)) and stamps[0] < times[-1]
                and 0 <= done-times[-1] <= 1_800_000_000 and f.get("correct_date") is True and redirects(row, 3))
    interrupt = row.get("interrupt_ns")
    if (not f.get("canvas") or f["canvas"] != f.get("final_canvas")
            or not state_only and (row.get("canvas_calibration") != "recorded"
            or type(interrupt) is not int or row.get("interrupt") != INTERRUPTS[task][lang]
            or not start <= interrupt <= done)):
        return False
    if task == "L7-4":
        if (len(events) != 3 or [e[0] for e in events] != ["select", "widen", "apply"]
                or not state_only and (not stamps[0] == row.get("trigger_ns") <= interrupt <= stamps[1]
                or not redirects(row, 1))):
            return False
        a, b, c = [e[1:] for e in events]
        return (len(a) == len(b) == 4 and b == c and a[:2] == b[:2] and a[3] == b[3]
                and 0 < a[2] < b[2] and iou(b, target(seed)) >= .75)
    # The full verdict grades six moves and the stop, not reaching tile 64.
    if len(events) != 6 or not state_only and not stamps[-1] == row.get("trigger_ns") <= interrupt:
        return False
    board, score = tiles(seed), 0
    for i, event in enumerate(events, 1):
        if len(event) != 20 or event[0] != "move" or event[1] not in ("up", "down", "left", "right"):
            return False
        move = slide(board, event[1], seed, i)
        if not move:
            return False
        board, points = move
        score += points
        if event[2:] != [i, score, *board]:
            return False
    return score > 0


def operations(row, actions):
    task, steps = row["scenario"], row["steps"]
    f, c = row["fixture"], row["canary"]
    if (row["host"] != "vm" or row["input"] != "text" or row["mode"] != mode(task)
            or row.get("locale") not in ("en-US", "ja-JP")
            or row.get("phrase") != SCENARIOS[task][int(row["locale"] == "ja-JP")]
            or not l5.pasteboard_held(c) or steps[-1].get("outcome") != row["stop"]
            or any(s.get("mode") != mode(task) for s in steps) or not actions
            or any(type(s.get("dispatch_ns")) is not int or not row["submitted_ns"] <= s["dispatch_ns"] <= row["done_ns"]
                   for s in actions)):
        return False
    if task == "L7-1":
        console = [s["action"].split()[0] for s in actions if s.get("app_index") == 4]
        return (steps[0].get("app_index") == 1 and console.count("set") >= 2 and console[-1] == "press"
                and any(s.get("app_index") == 2 and s.get("effect") == "read_value" for s in steps)
                and any(s.get("app_index") == 3 for s in actions)
                and all(s.get("app_index") in (3, 4) for s in actions) and actions[-1]["app_index"] == 4)
    if task == "L7-3":
        return len(actions) == 1 and actions[0]["action"].startswith("press ")
    if task == "L7-2":
        return (len(actions) == 3 and all(s["action"].startswith("press ") for s in actions)
                and all(t <= s["dispatch_ns"] for t, s in zip(row["chunk_ns"], actions))
                and actions[0]["dispatch_ns"] < row["chunk_ns"][-1] and steps[-1].get("lane") == "answer"
                and row["clocks_ms"].get("answer") is not None)
    if (BROWSER not in c.get("front_apps", [])
            or any(s["dispatch"] != "events" for s in actions)):
        return False
    if task == "L7-4":
        return ([s["action"].split()[0] for s in actions] == ["drag", "drag", "click"]
                and actions[0]["dispatch_ns"] < row["interrupt_ns"] <= actions[1]["dispatch_ns"])
    last = steps[-1]
    decision = last.get("decisions", {}).get("C1", {})
    classified = (decision.get("intent", {}).get("choice") == "stop_now"
                  and .7 <= decision.get("for_agent", {}).get("noul", 0) <= 1)
    # A typed Stop can preempt an in-flight call without a separate classifier.
    return ((classified or last.get("interrupted_call") or last.get("steer_unconfirmed") is True)
            and [s["action"] for s in actions] == ["key "+e[1] for _, e in f["posts"]])
