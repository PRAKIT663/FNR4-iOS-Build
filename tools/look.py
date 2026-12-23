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
roots = {starts[bisect.bisect_right(starts, int(x, 16)) - 1] for x in sys.argv[5:]}
want = dict.fromkeys(roots, "root")
for step, table, name in ((up, callers, "caller"), (down, calls, "callee")):
    edge = set(roots)
    for n in range(step):
        edge = {t for a in edge for t in table.get(a, ()) if t in funcs and t not in want}
        if len(edge) > 60: edge = set(sorted(edge, key=lambda t: len(funcs[t]))[:60])
        for t in edge: want.setdefault(t, f"{name} {n + 1}")
text = "".join(f"// #### {want[a]} | callers: {' '.join(f'{c:08X}' for c in sorted(callers[a])[:12])}\n{funcs[a]}\n" for a in sorted(want))
out.write_text(text)
print(f"{len(want)} functions, {len(text) // 1024} KB")
