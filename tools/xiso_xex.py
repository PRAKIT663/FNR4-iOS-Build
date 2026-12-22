#!/usr/bin/env python3
"""Takes default.xex out of an Xbox 360 disc image (XDVDFS) and checks it.

usage: xiso_xex.py <disc.iso> <out/default.xex>
Prints names, sizes and hashes only."""
import hashlib, os, struct, sys

# Fight Night Round 4 (USA, Europe), title 45410894: the executable the public Round 4 manifest was made with.
WANT_SIZE, WANT_SHA1, WANT_TITLE = 16723968, "8fcb690a3c6b3fb179f692a0a914fb6435fcc3da", 0x45410894
MAGIC = b"MICROSOFT*XBOX*MEDIA"
SECTOR = 2048

iso, out = sys.argv[1], sys.argv[2]
size = os.path.getsize(iso)
print(f"file: {size:,} bytes ({'whole' if size % SECTOR == 0 else 'NOT a whole'} number of 2048-byte sectors)")
with open(iso, "rb") as f:
    head = f.read(8)
    if head[:4] in (b"PK\x03\x04", b"Rar!") or head[:6] == b"7z\xbc\xaf\x27\x1c":
        sys.exit("::error::GAME_URL gives an archive (ZIP, RAR or 7z). Upload the .iso itself.")
    if head[:1] == b"<":
        sys.exit("::error::GAME_URL gives a web page, not the .iso (a share page, or the host's download limit).")
    for base in (0, 0xFD90000, 0x2080000, 0x18300000):
        f.seek(base + 32 * SECTOR)
        vd = f.read(28)
        if vd[:20] == MAGIC:
            break
    else:
        sys.exit("::error::No Xbox 360 file system in this file: not a disc image, or a damaged one.")
    root, root_size = struct.unpack("<II", vd[20:28])
    print(f"game partition at {base:#x}")

    def walk(sector, length):
        f.seek(base + sector * SECTOR)
        d = f.read(length)
        seen, todo, found = set(), [0], []
        while todo:
            at = todo.pop()
            if at in seen or at + 14 > len(d):
                continue
            seen.add(at)
            left, right, sec, sz, attr, n = struct.unpack("<HHIIBB", d[at:at + 14])
            if left == 0xFFFF:
                continue
            found.append((d[at + 14:at + 14 + n].decode("latin1"), sec, sz, attr))
            todo += [x * 4 for x in (left, right) if x]
        return found

    top = walk(root, root_size)
    for name, sec, sz, attr in sorted(top, key=lambda e: e[0].lower()):
        print(f"  {name}{'/' if attr & 0x10 else f'  {sz:,}'}")
        if base + sec * SECTOR + sz > size:
            print("::warning::this entry reaches past the end of the file: the image is cut short")
    hit = [e for e in top if e[0].lower() == "default.xex"]
    if not hit:
        sys.exit("::error::No default.xex in the image.")
    f.seek(base + hit[0][1] * SECTOR)
    xex = f.read(hit[0][2])
if len(xex) != hit[0][2] or xex[:4] != b"XEX2":
    sys.exit("::error::default.xex is cut short or not an Xbox 360 executable.")
count, = struct.unpack(">I", xex[20:24])
opt = dict(struct.unpack(">II", xex[24 + 8 * i:32 + 8 * i]) for i in range(count))
title = struct.unpack(">I", xex[opt[0x40006] + 12:opt[0x40006] + 16])[0] if 0x40006 in opt else 0
sha1 = hashlib.sha1(xex).hexdigest()
print(f"default.xex: {len(xex):,} bytes, title ID {title:08X}, SHA-1 {sha1}")
if title != WANT_TITLE:
    sys.exit("::error::This disc is not Fight Night Round 4 (45410894).")
same = sha1 == WANT_SHA1 and len(xex) == WANT_SIZE
print("RESULT disc:", "matches the known USA/Europe executable" if same else "Round 4, but a different executable from the known one")
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
with open(out, "wb") as f:
    f.write(xex)
