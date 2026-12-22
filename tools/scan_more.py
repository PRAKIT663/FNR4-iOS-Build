#!/usr/bin/env python3
"""Functions that exist only as pointers and that codegen swallowed into a neighbour.

r4_scan_functions.py (xav12k, Apache-2.0) drops every pointer that lands on a label or inside a translated
function. Small leaf functions (no .pdata entry) reached by a plain branch from next door look exactly like that,
and the game then calls an address nobody registered. Here .pdata decides: an address strictly inside a .pdata
range is a real interior address; anything else needs a neighbour in its table that is a known function.

Prints counts and addresses only. Usage:
  scan_more.py R4_REPO XEX GENERATED_DIR HELPER OUT [--expect 0x...]... [--closed]
"""
import argparse, bisect, collections, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("r4"); ap.add_argument("xex"); ap.add_argument("gen"); ap.add_argument("helper"); ap.add_argument("out")
ap.add_argument("--expect", action="append", default=[], help="address that has to be found or registered")
ap.add_argument("--look", action="append", default=[], help="START-END: show the kinds of instruction there")
ap.add_argument("--closed", action="store_true", help="fail when something is still missing")
a = ap.parse_args()
sys.path.insert(0, str(Path(a.r4) / "scripts"))
import r4_scan_functions as r4

img = r4.decode_xex(a.xex, a.helper)
base, secs = r4.parse_pe(img)
for s in secs:  # the image inside an XEX is laid out by virtual address; parse_pe reads it by file offset
    b = img[s["va"] - base: s["va"] - base + s["size"]]
    s["moved"] = b != s["data"]; s["data"] = b + bytes(s["size"] - len(b))
print("sections that parse_pe read from the wrong place:", [s["name"] for s in secs if s["moved"]])
code = [s for s in secs if s["exec"]]
lo, hi = min(s["va"] for s in code), max(s["va"] + s["size"] for s in code)
funcs, labels = r4.load_known(a.gen)
words = [(s["va"], r4.words_of(s["data"]), s) for s in secs]
codew = [(va, w) for va, w, s in words if s["exec"]]


def at(x):
    for va, w in codew:
        if va <= x < va + 4 * len(w):
            return w[(x - va) >> 2]


# .pdata: begin address; prolog length (8 bits), function length in instructions (22 bits), 2 flags.
ranges = {}
for va, w, s in words:
    if s["name"] == ".pdata":
        for i in range(0, len(w) - 1, 2):
            if lo <= w[i] < hi and not w[i] & 3:
                ranges[w[i]] = w[i] + 4 * ((w[i + 1] >> 8) & 0x3FFFFF)
begins = sorted(ranges)
print(f"pdata: {len(begins)} functions; registered: {len(funcs)}; labels: {len(labels)}")
if len(begins) < 1000:
    raise SystemExit("ERROR: .pdata was not understood")


def owner(x):
    i = bisect.bisect_right(begins, x) - 1
    return begins[i] if i >= 0 and x < ranges[begins[i]] else None


def terminated(x):
    p = at(x - 4)
    return p is not None and (p in (0x4E800020, 0x4E800420, 0, 0x60000000) or base <= p < base + len(img) or (p & 0xFC000003) == 0x48000000)


good = sum(terminated(b) for b in begins[1:]) / (len(begins) - 1)
print(f"pdata functions that start right after an end: {good:.1%}")


def iscode(v):
    return lo <= v < hi and not v & 3


def reject(x):
    w = at(x)
    if not w or (w >> 26) not in r4.VALID_PRIMARY:
        return "not an instruction"
    o = owner(x)
    if o is not None and o != x:
        return "inside a .pdata function"
    return None


found, why = {}, collections.Counter()
known = lambda v: v in funcs or v in found

# 1. Tables in the data sections. A neighbour in the table has to be a function; repeated until nothing changes.
slots = []
for va, w, s in words:
    if s["exec"] or s["name"] == ".pdata":
        continue
    for i, v in enumerate(w):
        if iscode(v) and v not in funcs:
            r = reject(v)
            if r: why["data: " + r] += 1
            else: slots.append((w, i, v))
changed = True
while changed:
    changed = False
    for w, i, v in slots:
        if v in found: continue
        near = [w[j] for j in (i - 1, i + 1) if 0 <= j < len(w)]
        if terminated(v) and (any(iscode(n) and known(n) for n in near) or v not in labels):
            found[v] = "table"; changed = True
for w, i, v in slots:
    if v not in found: why["data: no end before it, or a lone label"] += 1

# 2. Addresses built in code (lis + addi/ori): callbacks and thread entries. Not from inside the same function.
starts = sorted(funcs)
def holder(x):
    i = bisect.bisect_right(starts, x) - 1
    return starts[i] if i >= 0 else None
for va, w in codew:
    for i, x in enumerate(w):
        if x >> 26 != 15 or (x >> 16) & 31: continue
        rd = (x >> 21) & 31
        for j in range(i + 1, min(i + 9, len(w))):
            y = w[j]; op = y >> 26
            if op in (14, 24) and (y >> 16) & 31 == rd:
                l = y & 0xFFFF
                if op == 14 and l & 0x8000: l -= 0x10000
                v = (((x & 0xFFFF) << 16) + l) & 0xFFFFFFFF
                if iscode(v) and not known(v):
                    r = reject(v)
                    if r is None and holder(v) == holder(va + 4 * i): r = "same function"
                    if r is None and not terminated(v): r = "no end before it"
                    if r: why["code: " + r] += 1
                    else: found[v] = "code"
                break
            if (y >> 21) & 31 == rd and op in (14, 15, 31, 32, 34, 36, 38): break

kinds = collections.Counter()
for v, src in found.items():
    kinds[src + (", label in a neighbour" if v in labels else "") + ("" if terminated(v) else ", no end before it")] += 1
print(f"new: {len(found)}", dict(kinds)); print("left out:", dict(why))
names = {14: "addi", 15: "lis", 10: "cmplwi", 11: "cmpwi", 24: "ori", 32: "lwz", 36: "stw", 34: "lbz", 37: "stwu", 40: "lhz", 58: "ld", 62: "std", 48: "lfs", 50: "lfd", 31: "alu", 21: "rlwinm"}
def kind(w):
    if w == 0x4E800020: return "blr"
    if w == 0x4E800420: return "bctr"
    if w == 0: return "zero"
    if w == 0x60000000: return "nop"
    if w >> 26 == 18: return "bl" if w & 1 else "b"
    if w >> 26 == 16: return "bc"
    if w >> 26 == 19: return "bclr/bcctr/cr"
    return "addis" if w >> 26 == 15 and (w >> 16) & 31 else names.get(w >> 26, f"op{w >> 26}")
def show(x0, x1, mark=()):
    out = []
    for x in range(x0, x1, 4):
        w = at(x); t = kind(w) if w is not None else "?"
        if t in ("b", "bl"): t += f"->{(x + ((w & 0x3FFFFFC) ^ 0x2000000) - 0x2000000) & 0xFFFFFFFF:08X}"
        if t == "bc": t += f"->{(x + ((w & 0xFFFC) ^ 0x8000) - 0x8000) & 0xFFFFFFFF:08X}"
        flag = ("*" if x in funcs else "+" if x in found else "") + ("p" if x in ranges else "") + ("L" if x in labels else "")
        out.append((f"[{x:08X}{flag}]" if flag or x in mark else "") + t)
    print("   ", " ".join(out))
print("before the new ones:", dict(collections.Counter(kind(at(v - 4)) for v in found)))
print("all:", " ".join(f"{v:08X}{found[v][0]}{'' if terminated(v) else '~'}" for v in sorted(found)))
where = collections.defaultdict(list)
for va, w, s in words:
    if s["name"] == ".pdata": continue
    if s["exec"]:
        for i, x in enumerate(w):
            if x >> 26 == 15 and not (x >> 16) & 31:
                for j in range(i + 1, min(i + 12, len(w))):
                    y = w[j]
                    if y >> 26 in (14, 24) and (y >> 16) & 31 == (x >> 21) & 31:
                        l = y & 0xFFFF
                        if y >> 26 == 14 and l & 0x8000: l -= 0x10000
                        where[(((x & 0xFFFF) << 16) + l) & 0xFFFFFFFF].append(f"code {va + 4 * i:08X}+{j - i}")
    else:
        for i, x in enumerate(w):
            if iscode(x): where[x].append(f"{s['name']} {va + 4 * i:08X}")
for e in a.expect:
    x = int(e, 16); print(f"  {e} used at:", where.get(x)); show(x - 32, x + 32, (x,))
some = [v for v in sorted(found) if not terminated(v)]
for v in some[:: max(1, len(some) // 8)]:
    print(f"  {v:08X} used at:", where[v][:3]); show(v - 24, v + 24, (v,))
for t, vs in (("code", [v for v in found if found[v] == "code"]),):
    for v in vs: print(f"  {t} {v:08X}", where[v][:3]); show(v - 24, v + 24, (v,))
lone = sorted({v for w, i, v in slots if v not in found}); print("lone:", " ".join(f"{v:08X}" for v in lone))
for v in lone[:6]: print(f"  {v:08X} used at:", where[v][:3]); show(v - 24, v + 24, (v,))
for r in a.look:
    x0, x1 = (int(q, 16) for q in r.split("-")); print("  look", r); show(x0, x1)
bad = 0
for e in a.expect:
    x = int(e, 16)
    state = "registered" if x in funcs else "found" if x in found else "NOT FOUND"
    bad += state == "NOT FOUND"
    print(f"  {e}: {state}; label={x in labels} terminated={terminated(x)} pdata={owner(x) and hex(owner(x))}")
Path(a.out).write_text("".join(f"0x{v:08X}  # {found[v]}\n" for v in sorted(found)))
print("sample:", " ".join(f"{v:08X}" for v in sorted(found)[:: max(1, len(found) // 24)]))
if bad: raise SystemExit("ERROR: a known missing function was not found")
if a.closed and found: raise SystemExit(f"ERROR: {len(found)} still missing")
