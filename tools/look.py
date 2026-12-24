#!/usr/bin/env python3
"""Cuts the few translated functions around a crash out of the generated code, for reading.

Usage: look.py GENERATED_DIR OUT_FILE UP DOWN ADDR [ADDR...]   (UP = levels of callers, DOWN = levels of callees)
The caller encrypts the output; it never goes into the log.
"""
import bisect, collections, re, sys
from pathlib import Path

gen, out, up, down = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
funcs, calls, callers = {}, {}, collections.defaultdict(set)
for f in sorted(gen.rglob("*.cpp")):
    for part in re.split(r"(?m)^(?=DEFINE_REX_FUNC\()", f.read_text(errors="replace"))[1:]:
        m = re.match(r"DEFINE_REX_FUNC\((?:__imp__)?sub_([0-9A-F]{8})\)", part)
        if not m: continue
        a = int(m[1], 16); funcs[a] = part
        calls[a] = {int(x, 16) for x in re.findall(r"\bsub_([0-9A-F]{8})\(ctx", part)}
        for t in calls[a]: callers[t].add(a)
starts = sorted(funcs)
# "@ADDR" means: every function that touches that global. Stores first; reads are only listed.
def touched(part):
    regs, got = {}, []
    for m in re.finditer(r"(?m)^\s*// (\S+) (.*)$", part):
        op, args = m[1], m[2].strip()
        q = re.match(r"(r\d+),(-?\d+)$", args) if op == "lis" else None
        if q: regs[q[1]] = (int(q[2]) << 16) & 0xFFFFFFFF; continue
        q = re.match(r"([rfv]\d+),(-?\d+)\((r\d+)\)$", args)
        if q:
            if q[3] in regs: got.append((op, (regs[q[3]] + int(q[2])) & 0xFFFFFFFF))
            if op.startswith("l") and op != "lfs" and q[1][0] == "r" and not op.startswith("lf"): regs.pop(q[1], None)
            continue
        q = re.match(r"(r\d+),(r\d+),(-?\d+)$", args) if op == "addi" else None
        if q and q[2] in regs:
            regs[q[1]] = (regs[q[2]] + int(q[3])) & 0xFFFFFFFF; got.append(("addr", regs[q[1]])); continue
        q = re.match(r"(r\d+),", args)
        if q and not op.startswith(("st", "cmp", "mt")): regs.pop(q[1], None)
    return got
refs = {a: touched(p) for a, p in funcs.items()}
roots, head = set(), []
by_addr = collections.defaultdict(list)
for a, r in refs.items():
    for t in {t for op, t in r if op == "addr"}: by_addr[t].append(a)
for x in sys.argv[5:]:
    if x[0] == "@":
        g = int(x[1:], 16)
        for a, r in refs.items():
            ops = sorted({op for op, t in r if t == g})
            if ops: head.append(f"// GLOBAL {g:08X} {a:08X} {' '.join(ops)}")
            if any(op.startswith("st") or op == "addr" for op in ops): roots.add(a)
    elif x[0] == "~":  # every function whose text matches (imports: ~XMA)
        hit = [a for a, p in funcs.items() if re.search(x[1:], p, re.M)]
        head.append(f"// MATCH {x[1:]}: " + " ".join(f"{a:08X}" for a in hit)); roots.update(hit)
    elif x[0] == "+":  # the functions that load a string that matches
        img = Path("image.bin").read_bytes()
        for m in re.finditer(rb"[\x20-\x7e]{4,}", img):
            t = m.start() + 0x82000000
            if by_addr.get(t) and re.search(x[1:].encode(), m[0], re.I):
                head.append(f"// TEXT {t:08X} {m[0][:100].decode()} | " + " ".join(f"{a:08X}" for a in by_addr[t])); roots.update(by_addr[t])
    elif x[0] == "=":  # list the strings of the image that match, with the functions that load their address
        img = Path("image.bin").read_bytes()
        for m in re.finditer(rb"[\x20-\x7e]{4,}", img):
            if re.search(x[1:].encode(), m[0], re.I):
                t = m.start() + 0x82000000
                head.append(f"// TEXT {t:08X} {m[0][:100].decode()} | " + " ".join(f"{a:08X}" for a in by_addr.get(t, ())))
    elif x[0] == "$":  # $ADDR+LEN: words of the image
        img = Path("image.bin").read_bytes(); a, n = (int(v, 16) for v in x[1:].split("+"))
        for t in range(a, a + n, 16):
            b = img[t - 0x82000000:t - 0x82000000 + 16]
            head.append(f"// DATA {t:08X} {b.hex(' ', 4)} " + "".join(chr(c) if 31 < c < 127 else "." for c in b))
    elif "-" in x:  # every function between two addresses
        lo, hi = (int(v, 16) for v in x.split("-")); roots.update(a for a in starts if lo <= a < hi)
    else: roots.add(starts[bisect.bisect_right(starts, int(x, 16)) - 1])
want = dict.fromkeys(roots, "root")
if Path("image.bin").exists():  # who is called through a table: where the image holds the address of a function that was asked for
    img = Path("image.bin").read_bytes()
    for (v,), t in zip(__import__("struct").iter_unpack(">I", img[:len(img) & ~3]), range(0x82000000, 0x83000000, 4)):
        if v in roots: head.append(f"// POINTER {t:08X} -> {v:08X}")
for step, table, name in ((up, callers, "caller"), (down, calls, "callee")):
    edge = set(roots)
    for n in range(step):
        edge = {t for a in edge for t in table.get(a, ()) if t in funcs and t not in want}
        if len(edge) > 60: edge = set(sorted(edge, key=lambda t: len(funcs[t]))[:60])
        for t in edge: want.setdefault(t, f"{name} {n + 1}")
text = "".join(f"// #### {want[a]} | callers: {' '.join(f'{c:08X}' for c in sorted(callers[a])[:12])}\n{funcs[a]}\n" for a in sorted(want))
strings = {}
if Path("image.bin").exists():
    img = Path("image.bin").read_bytes()
    for a in want:
        for op, t in refs[a]:
            o = t - 0x82000000
            if op == "addr" and 0 <= o < len(img):
                b = img[o:o + 120].split(b"\0")[0]
                if len(b) > 3 and all(31 < c < 127 for c in b): strings[t] = f"// STRING {a:08X} {t:08X} {b.decode()}"
text = "\n".join(head + sorted(strings.values())) + "\n" + text
out.write_text(text)
print(f"{len(want)} functions, {len(text) // 1024} KB")
