import json, sys, hashlib, base64, struct, zlib
from collections import defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(25)

# --- Record 0: Integer Lifts ---
def solve_rec0(data):
    j = data[0]["json"]
    cells = [int(x) for x in j["terminal"]]
    for i, k, c in reversed(j["operations"]):
        assert i != k
        cells[i] -= c * cells[k] * cells[k]
    ans = ",".join(map(str, cells))
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Archive of Echoes: Broken Directory ---
def decode_frag(raw):
    if len(raw) < 8:
        return []
    hdr = raw[:8]
    body = raw[8:]
    res = []
    # Try Rev A (<BBHI) and Rev B (>IBBH)
    for rev in ("A", "B"):
        if rev == "A":
            ptag, ord_, plen, crc = struct.unpack("<BBHI", hdr)
        else:
            crc, ord_, ptag, plen = struct.unpack(">IBBH", hdr)
        if ord_ >= 8:
            continue
        if len(body) % 2 != 0:
            continue
        # Note: plen could be len(body) or uncompressed length; check both
        mask = (ptag ^ (ord_ * 29)) & 0xff
        dec = bytes(b ^ mask for b in body)
        deltas = bytearray()
        ok = True
        for i in range(0, len(dec), 2):
            if rev == "A":
                cnt, val = dec[i], dec[i+1]
            else:
                val, cnt = dec[i], dec[i+1]
            if cnt == 0:
                ok = False
                break
            deltas.extend([val] * cnt)
        if not ok:
            continue
        if plen != len(body) and plen != len(deltas):
            continue
        # Undo XOR-delta
        pt = bytearray(len(deltas))
        prev = 0
        for i, d in enumerate(deltas):
            prev ^= d
            pt[i] = prev
        if (zlib.crc32(pt) & 0xffffffff) == crc:
            try:
                txt = pt.decode("ascii")
            except UnicodeDecodeError:
                continue
            res.append((ord_, ptag, crc, txt, rev))
    return res

def solve_rec1(data):
    card = [f["json"] for f in data if f["name"] == "directory-card.json"][0]
    n_blocks = card["blocks"]
    term_crc = card["terminal_crc32"]
    target_sha = card["archive_sha256"]

    by_key = defaultdict(list) # (ord, ptag) -> list of (crc, txt)
    seen = set()
    for f in data:
        if f["name"].startswith("fragments/"):
            raw = base64.b64decode(f["base64"])
            for ord_, ptag, crc, txt, rev in decode_frag(raw):
                item = (ord_, ptag, crc, txt)
                if item not in seen:
                    seen.add(item)
                    by_key[(ord_, ptag)].append((crc, txt))

    print(f"Rec1 unique valid blocks: {len(seen)}")
    # Chain blocks 0..n_blocks-1 using DFS with memoization?
    # Wait: backwards reachability from terminal_crc first!
    # Forward DFS checking (ord = idx%8, ptag = prev_crc_low)
    sols = []
    chosen = [None] * n_blocks
    def dfs(idx, ptag):
        if idx == n_blocks:
            cat = "".join(chosen)
            if hashlib.sha256(cat.encode("ascii")).hexdigest() == target_sha:
                sols.append(cat)
            return
        ord_ = idx % 8
        for crc, txt in by_key.get((ord_, ptag), ()):
            if idx == n_blocks - 1 and crc != term_crc:
                continue
            chosen[idx] = txt
            dfs(idx + 1, crc & 0xff)

    dfs(0, 0)
    print(f"Rec1 archive solutions: {len(sols)}")
    assert len(sols) == 1
    print("Rec1 ans head:", sols[0][:100], "len:", len(sols[0]))
    return sols[0]

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(25, [a0, a1])
