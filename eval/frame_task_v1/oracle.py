"""Independent batch oracle: chunk validation precedes whole-stream frame parsing."""
from pathlib import Path
import random
import re

BASE = Path(__file__).resolve().parent
SPEC = '''Repair this repository's incremental frame decoder. Preserve pub fn run(input: &str) -> String, Cargo.toml, and tests/public.rs. Source is split across lib.rs, transport.rs and decoder.rs; you may simplify internal design.
The input is a sequence of transport chunks separated by literal |. Each chunk contains an even number of ASCII hexadecimal characters, upper or lower case, with no whitespace or sign. Empty chunks are valid. Reject a malformed chunk even if concatenating it with another chunk would produce valid hex. Each decoded chunk is the next bytes of one stream; chunks are not frame boundaries.
Each frame has a two-byte UNSIGNED BIG-ENDIAN payload length followed by exactly that many bytes. Length 0..64 inclusive is valid. Payload must be strict UTF-8 (including NUL, BOM and Unicode noncharacters if valid UTF-8). Empty payloads are valid. A header or payload may span chunks; multiple frames may occur in one chunk. At end of input, any partial header or payload is invalid. An advertised length above64 is invalid even without payload. Any malformed hex, invalid payload, oversized frame or incomplete tail makes the entire result exactly ERR, including when earlier frames succeeded.
Return one lowercase hex encoding of the ORIGINAL payload bytes per frame, separated by semicolons, without extra whitespace. Preserve empty frame entries: two empty frames return ";", a valid a frame followed by an empty frame returns "61;". A stream with no frames returns "". Never normalize or replace invalid Unicode. This encoding avoids ambiguity between payload text and frame separators. Do not print from the library. No dependencies. Add at least one focused regression to the four preserved public tests and run cargo test --offline after final edits. A successful final check must execute at least5 tests. Examples: "00|0161" returns "61"; "00000001610000" returns ";61;"; "0002c3|a9" returns "c3a9"; "00016100" returns "ERR".
'''


def oracle(text):
    chunks = text.split('|')
    if any(re.fullmatch(r'(?:[0-9a-fA-F]{2})*', chunk) is None for chunk in chunks):
        return 'ERR'
    data = bytes.fromhex(''.join(chunks))
    frames = []
    offset = 0
    while offset < len(data):
        if offset + 2 > len(data):
            return 'ERR'
        size = int.from_bytes(data[offset:offset + 2], 'big')
        offset += 2
        if size > 64 or offset + size > len(data):
            return 'ERR'
        payload = data[offset:offset + size]
        try:
            payload.decode('utf-8', errors='strict')
        except UnicodeError:
            return 'ERR'
        frames.append(payload.hex())
        offset += size
    return ';'.join(frames)


def task():
    inputs = ['', '|', '||', '0000', '00000000', '000161', '00|01|61',
              '00000001610000', '0002c3|a9', '00016100', '00', '0002',
              '0041', 'ffff', '0100', '000180', '0002c080', '0003eda080',
              '0004f4908080', '0003e282', '0001610002c080', '0|00161',
              '0|0', '00 0161', '0001+1', '0001-1', '0001ａａ', '0001FF',
              '000100', '0003efbbbf', '0003efbfbf', '0005613b7c0a00',
              '0040' + '61' * 64, '0041' + '61' * 65,
              '000161|', '|000161', '0002C3A9']
    # Exhaust every single cut in a representative mixed stream, including inside UTF-8.
    wire = bytes.fromhex('00000001610004f09f8c8d000200ff')
    # The last invalid frame must invalidate every chunking, not expose earlier output.
    for end in [wire[:-4], wire]:
        for cut in range(len(end) + 1):
            inputs.append(end[:cut].hex() + '|' + end[cut:].hex())
    rng = random.Random(20261115)
    payloads = [b'', b'a', b'\0', ';|\n'.encode(), '雪🌍'.encode(), b'x' * 64]
    for _ in range(40):
        selected = [rng.choice(payloads) for _ in range(rng.randrange(1, 7))]
        wire = b''.join(len(p).to_bytes(2, 'big') + p for p in selected)
        cuts = sorted([0, len(wire), *(rng.randrange(len(wire) + 1) for _ in range(8))])
        inputs.append('|'.join(wire[a:b].hex() for a, b in zip(cuts, cuts[1:])))
    return dict(name='frame-repair', specification=SPEC, cases=[(text, oracle(text)) for text in inputs])


def seed():
    paths = ['Cargo.toml', 'Cargo.lock', 'src/lib.rs', 'src/transport.rs', 'src/decoder.rs', 'tests/public.rs']
    files = {name: (BASE / 'seed' / name).read_text() for name in paths}
    files['README.md'] = SPEC
    return files
