import hashlib
import json
import os
import sqlite3
import zlib

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baa")
L2_DB = os.path.join(SCRATCH, "layer2.sqlite")
OUT_L3 = os.path.join(SCRATCH, "layer3.bin")

conn = sqlite3.connect(L2_DB)
cur = conn.cursor()
cfg = json.loads(cur.execute("SELECT value FROM configuration WHERE key='volume'").fetchone()[0])

P = cfg["modulus"]
cals = cur.execute("SELECT logical, physical FROM calibration").fetchall()
ab = None
for i in range(len(cals)):
    x1, y1 = cals[i]
    for j in range(i + 1, len(cals)):
        x2, y2 = cals[j]
        if (x1 - x2) % P == 0: continue
        a = ((y1 - y2) * pow((x1 - x2) % P, -1, P)) % P
        b = (y1 - a * x1) % P
        if sum(1 for x, y in cals if (a * x + b) % P != y) == 6:
            ab = (a, b); break
    if ab: break
assert ab is not None
a, b = ab
inv_a = pow(a, -1, P)
print(f"L2 Address map: phys = {a}*log + {b} mod {P}")

pmap = dict(cur.execute("SELECT physical, expected FROM page_map").fetchall())
jrows = cur.execute("SELECT physical, revision, parent, result, payload, crc FROM journal").fetchall()

by_phys = {}
crc_ok = 0
for phys, rev, par, res, pl, crc in jrows:
    if (zlib.crc32(pl) & 0xFFFFFFFF) != (crc & 0xFFFFFFFF):
        continue
    crc_ok += 1
    by_phys.setdefault(phys, []).append((rev, par, res, pl))

print(f"Journal rows={len(jrows)}, CRC-valid={crc_ok}, pages={len(pmap)}")

ZERO12 = b"\x00" * 12
pages = {}
for phys, exp in pmap.items():
    log_i = ((phys - b) * inv_a) % P
    entries = by_phys[phys]
    # BFS/DFS from parent=ZERO12 to result=exp
    by_par = {}
    for rev, par, res, pl in entries:
        by_par.setdefault(par, []).append((rev, res, pl))

    found_page = None
    # queue of (cur_digest, cur_bytes)
    stack = [(ZERO12, bytes(cfg["page_bytes"]))]
    visited = {ZERO12}
    while stack:
        cur_d, cur_b = stack.pop()
        for rev, res, pl in by_par.get(cur_d, ()):
            if rev == 0 and cur_d == ZERO12:
                nxt_b = pl
            else:
                nxt_b = bytes(x ^ y for x, y in zip(cur_b, pl))
            if hashlib.sha256(nxt_b).digest()[:12] != res:
                continue
            if res == exp:
                found_page = nxt_b
                break
            if res not in visited:
                visited.add(res)
                stack.append((res, nxt_b))
        if found_page is not None:
            break
    assert found_page is not None, f"Failed to restore page phys={phys} log={log_i}"
    pages[log_i] = found_page

assert sorted(pages.keys()) == list(range(len(pmap)))
comp = b"".join(pages[i] for i in range(len(pmap)))[:cfg["length"]]
raw = zlib.decompress(comp)
sha = hashlib.sha256(raw).hexdigest()
print(f"Decompressed Layer 3: {len(raw)} bytes, sha256={sha}, match={sha == cfg['volume_sha256']}")
assert sha == cfg["volume_sha256"]
print("Magic / preview:", repr(raw[:200]))

with open(OUT_L3, "wb") as f:
    f.write(raw)
