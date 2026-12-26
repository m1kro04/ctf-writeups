import base64
import csv
import hashlib
import hmac
import json
import os
import struct
import zlib
from collections import defaultdict, deque

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Seraphite_Headcount.csv")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PAGES_DIR = os.path.join(OUT_DIR, "pages")
os.makedirs(PAGES_DIR, exist_ok=True)

def load_csv():
    census = []
    notebook = None
    pages = {}
    bodies = defaultdict(list)
    with open(CSV_PATH) as f:
        for r in csv.DictReader(f):
            k, idx, d = r["kind"], r["index"], r["data"]
            if k == "census":
                census.append((int(idx), json.loads(d)))
            elif k == "notebook":
                notebook = json.loads(d)
            elif k == "page":
                p = json.loads(d)
                pages[p["number"]] = p
            elif k == "body":
                pnum, chunk = map(int, idx.split(":"))
                bodies[pnum].append((chunk, d))
    census.sort()
    for pnum, chunks in bodies.items():
        chunks.sort()
        pages[pnum]["body"] = "".join(c for _, c in chunks)
    return [c for _, c in census], notebook, pages

def decrypt_page(notebook, pages, page_num, prev_answer):
    salt_bytes = bytes.fromhex(notebook["salt"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt_bytes).digest()
    page = pages[page_num]
    ct = base64.b64decode(page["body"])
    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        msg = struct.pack(">HI", page_num, counter)
        stream.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
    comp = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    pt = zlib.decompress(comp)
    h = hashlib.sha256(pt).hexdigest()
    assert h == page["sha256"], f"SHA256 mismatch for page {page_num}: {h} != {page['sha256']}"
    return pt.decode("utf-8")

def solve_census0(c):
    n = c["size"]
    adj = defaultdict(list)
    for r1, c1, r2, c2, s in c["sums"]:
        adj[(r1, c1)].append(((r2, c2), s))
        adj[(r2, c2)].append(((r1, c1), s))
    sols = []
    for v0 in range(1, n + 1):
        grid = [[0] * n for _ in range(n)]
        grid[0][0] = v0
        q = deque([(0, 0)])
        ok = True
        while q and ok:
            r, col = q.popleft()
            for (nr, nc), s in adj[(r, col)]:
                nv = s - grid[r][col]
                if not (1 <= nv <= n):
                    ok = False
                    break
                if grid[nr][nc] == 0:
                    grid[nr][nc] = nv
                    q.append((nr, nc))
                elif grid[nr][nc] != nv:
                    ok = False
                    break
        if ok:
            # Verify Latin square
            if all(sorted(row) == list(range(1, n + 1)) for row in grid) and \
               all(sorted(grid[r][col] for r in range(n)) == list(range(1, n + 1)) for col in range(n)):
                sols.append(grid)
    assert len(sols) == 1, f"census0 sols={len(sols)}"
    return sols[0]

def solve_census1(c):
    n = c["residents"]
    adj = defaultdict(list)
    for a, b, d in c["offsets"]:
        adj[a].append((b, d))
        adj[b].append((a, -d))
    pos = {0: 0}
    q = deque([0])
    while q:
        u = q.popleft()
        for v, d in adj[u]:
            if v not in pos:
                pos[v] = pos[u] + d
                q.append(v)
            else:
                assert pos[v] == pos[u] + d
    assert len(pos) == n
    mn = min(pos.values())
    pos = {k: v - mn for k, v in pos.items()}
    assert sorted(pos.values()) == list(range(n))
    order = [0] * n
    for res, p in pos.items():
        order[p] = res
    return order

def solve_census2(c):
    n = c["witnesses"]
    counts = c["counts"]
    anchors = dict(c["anchors"])
    sols = []
    for mask in range(1 << n):
        ok = True
        for k, v in anchors.items():
            if ((mask >> k) & 1) != v:
                ok = False
                break
        if not ok:
            continue
        for grp, cnt in counts:
            if sum((mask >> i) & 1 for i in grp) != cnt:
                ok = False
                break
        if ok:
            sols.append([(mask >> i) & 1 for i in range(n)])
    assert len(sols) == 1, f"census2 sols={len(sols)}"
    return sols[0]

if __name__ == "__main__":
    census, notebook, pages = load_csv()
    a0 = solve_census0(census[0])
    a1 = solve_census1(census[1])
    a2 = solve_census2(census[2])
    print("a0:", a0)
    print("a1:", a1)
    print("a2:", a2)
    payload = json.dumps([a0, a1, a2], separators=(",", ":"), ensure_ascii=True)
    token = hashlib.sha256(payload.encode("ascii")).hexdigest()
    print("Native token:", token)
    p1_str = decrypt_page(notebook, pages, 1, token)
    with open(os.path.join(PAGES_DIR, "page_01.json"), "w") as f:
        f.write(p1_str)
    print("\n=== PAGE 1 ===")
    print(p1_str[:4000])
