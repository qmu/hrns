"""Independent model of the stack language, including its staged revisions."""

import re

SPACE = " \t\r\n\f"  # Rust's ASCII whitespace
LIMIT = 10**9
ARITIES = dict.fromkeys(
    "DUP SWAP DROP ADD SUB MUL DIV REM NEG ABS MIN MAX OVER ROT DEPTH CLEAR TOTAL".split(), 0
) | dict.fromkeys("PUSH SAVE LOAD FORGET HAS COUNT ROLL".split(), 1) | {"CLAMP": 2}
ESCAPES = {"n": "\n", "t": "\t", "\\": "\\"}


def fail(code):
    raise ValueError(code)


def bounded(number):
    if abs(number) > LIMIT:
        fail("RANGE")
    return number


def integer(token):
    if not re.fullmatch(r"-?[0-9]+", token):
        fail("ARG")
    magnitude = token.removeprefix("-").lstrip("0") or "0"
    if len(magnitude) > 10:
        fail("RANGE")
    return bounded(int(magnitude) * (-1 if token.startswith("-") else 1))


def unescape(payload):
    parts = re.split(r"(\\.?)", payload, flags=re.DOTALL)
    for index in range(1, len(parts), 2):
        code = parts[index][1:]
        if code not in ESCAPES:
            fail("ARG")
        parts[index] = ESCAPES[code]
    return "".join(parts)


def run(source, *, revision=30):
    stack, saved, output = [], {}, []

    def require(count):
        if len(stack) < count:
            fail("EMPTY")

    for number, raw in enumerate(source.split("\n"), 1):
        line = raw.strip(SPACE)
        if not line or revision >= 29 and line.startswith("#"):
            continue

        try:
            op, *words = re.split(r"[ \t\r\f]+", line)
            if op == "SAY":
                payload = line[3:].lstrip(SPACE)
                output.append("SAY " + (unescape(payload) if revision >= 27 else payload))
                continue
            if op not in ARITIES:
                fail("OP")
            if len(words) != ARITIES[op]:
                fail("ARG")

            if op == "PUSH":
                stack.append(integer(words[0]))
            elif op in ("DUP", "OVER"):
                index = 1 if op == "DUP" else 2
                require(index)
                stack.append(stack[-index])
            elif op == "DROP":
                require(1)
                stack.pop()
            elif op in ("SWAP", "ROT", "ROLL"):
                if op == "ROLL":
                    index = integer(words[0])
                    if index < 0:
                        fail("ARG")
                    count = index + 1
                else:
                    count = 2 if op == "SWAP" else 3
                require(count)
                stack.append(stack.pop(len(stack) - count))
            elif op in ("ADD", "SUB", "MUL", "DIV", "REM", "MIN", "MAX"):
                require(2)
                a, b = stack[-2:]
                if op in ("DIV", "REM"):
                    if not b:
                        fail("ZERO")
                    if op == "DIV" and revision >= 26:
                        result = a // b
                    else:
                        truncated = abs(a) // abs(b) * (-1 if (a < 0) != (b < 0) else 1)
                        result = a - truncated * b if op == "REM" else truncated
                else:
                    result = {"ADD": a + b, "SUB": a - b, "MUL": a * b,
                              "MIN": min(a, b), "MAX": max(a, b)}[op]
                stack[-2:] = [bounded(result)]
            elif op in ("NEG", "ABS"):
                require(1)
                stack[-1] = -stack[-1] if op == "NEG" else abs(stack[-1])
            elif op == "DEPTH":
                stack.append(bounded(len(stack)))
            elif op == "CLEAR":
                stack.clear()
            elif op in ("SAVE", "LOAD", "FORGET", "HAS"):
                key = words[0]
                if not re.fullmatch(r"[a-z][a-z0-9]{0,15}", key):
                    fail("ARG")
                if op == "SAVE":
                    require(1)
                    saved[key] = stack.pop()
                elif op == "HAS":
                    stack.append(int(key in saved))
                elif key not in saved:
                    fail("MISSING")
                elif op == "LOAD":
                    stack.append(saved[key])
                else:
                    del saved[key]
            elif op == "TOTAL":
                stack.append(bounded(sum(stack)))
            elif op == "COUNT":
                stack.append(bounded(stack.count(integer(words[0]))))
            elif op == "CLAMP":
                low, high = map(integer, words)
                if low > high:
                    fail("ARG")
                require(1)
                stack[-1] = min(max(stack[-1], low), high)
        except ValueError as error:
            prefix = f"ERR {number}" if revision >= 28 else "ERR"
            output.append(f"{prefix} {error}")

    output.append(f"STACK {stack}")
    return "\n".join(output) + "\n"
