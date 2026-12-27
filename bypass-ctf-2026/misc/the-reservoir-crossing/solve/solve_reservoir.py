import json, hashlib, hmac, base64, zlib, struct, heapq, itertools, os, sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "reverse", "jackson-gatekeeper", "solve")))
import pitt_runner as PR

RES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "The_Reservoir_Crossing.txt")
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reservoir")
os.makedirs(OUT_DIR, exist_ok=True)

def solve_fuel_route(task):
    n = task["nodes"]
    edges = task["edges"]
    portals = set(task["portals"])
    budget = task["budget"]
    adj = [[] for _ in range(n)]
    for u, v, t, f in edges:
        adj[u].append((v, t, f))
    # State: (node, fuel, used_portal) -> min time
    # Minimize lex [time, fuel, used_portal]
    INF = 10**18
    dist = {}
    pq = [(0, 0, 0, 0)] # (time, fuel, used, node)
    dist[(0, 0, 0)] = 0
    while pq:
        t, f, used, u = heapq.heappop(pq)
        if dist.get((u, f, used), INF) < t:
            continue
        if u == n - 1:
            return [t, f, used]
        for v, dt, df in adj[u]:
            nf = f + df
            if nf <= budget:
                nt = t + dt
                if nt < dist.get((v, nf, used), INF):
                    dist[(v, nf, used)] = nt
                    heapq.heappush(pq, (nt, nf, used, v))
        if used == 0 and u in portals:
            for v in portals:
                if v == u: continue
                nt = t + 4
                if nt < dist.get((v, f, 1), INF):
                    dist[(v, f, 1)] = nt
                    heapq.heappush(pq, (nt, f, 1, v))
    raise RuntimeError("No fuel route found")

def solve_dispatch_jobs(task):
    durs = task["durations"]
    dls = task["deadlines"]
    profs = task["profits"]
    n = len(durs)
    order = sorted(range(n), key=lambda i: (dls[i], i))
    best = None # (-profit, finish, mask)
    for mask in range(1 << n):
        t = 0
        prof = 0
        ok = True
        for i in order:
            if (mask >> i) & 1:
                t += durs[i]
                if t > dls[i]:
                    ok = False; break
                prof += profs[i]
        if ok:
            cand = (-prof, t, mask)
            if best is None or cand < best:
                best = cand
    return [-best[0], best[1], best[2]]

def solve_relief_assignment(task):
    costs = task["costs"]
    groups = task["groups"]
    quota = task["quota"]
    n = len(costs)
    best = None # (cost, perm_tuple)
    for perm in itertools.permutations(range(n)):
        g0 = sum(1 for i, j in enumerate(perm) if groups[i] == 0 and groups[j] == 0)
        if g0 != quota:
            continue
        c = sum(costs[i][j] for i, j in enumerate(perm))
        cand = (c, perm)
        if best is None or cand < best:
            best = cand
    return [best[0], list(best[1])]

def decrypt_nb_page(nb, page_num, prev_answer):
    salt = bytes.fromhex(nb["salt"])
    page = [p for p in nb["pages"] if p["number"] == page_num][0]
    ct = base64.b64decode(page["body"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt).digest()
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        stream.extend(hmac.new(key, struct.pack(">HI", page_num, ctr), hashlib.sha256).digest())
        ctr += 1
    pt_comp = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    pt = zlib.decompress(pt_comp)
    h = hashlib.sha256(pt).hexdigest()
    assert h == page["sha256"], f"Page {page_num} sha mismatch"
    with open(os.path.join(OUT_DIR, f"page_{page_num:02d}.txt"), "wb") as f:
        f.write(pt)
    return pt.decode("utf-8")

def main():
    obj = json.load(open(RES_PATH))
    nb = obj["notebook"]
    print("Title:", obj["title"], "register tasks:", [t["type"] for t in obj["register"]], "notebook pages:", len(nb["pages"]))
    results = []
    for t in obj["register"]:
        if t["type"] == "Fuel route":
            res = solve_fuel_route(t)
        elif t["type"] == "Dispatch jobs":
            res = solve_dispatch_jobs(t)
        elif t["type"] == "Relief assignment":
            res = solve_relief_assignment(t)
        else:
            raise ValueError(t["type"])
        print(" ", t["type"], "->", res)
        results.append(res)
    s = json.dumps(results, separators=(",", ":"))
    token = hashlib.sha256(s.encode("ascii")).hexdigest()
    print("Stage 0 token:", token)

    cache_path = os.path.join(OUT_DIR, "ans_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}

    prev = token
    total_pages = len(nb["pages"])
    for pnum in range(1, total_pages + 1):
        pt = decrypt_nb_page(nb, pnum, prev)
        if not pt.startswith("{"):
            print(f"=== PAGE {pnum} (FINAL) ===")
            print(pt)
            break
        if str(pnum) in cache:
            prev = cache[str(pnum)]
            print(f"--- Page {pnum}/{total_pages}: [cached] ---")
            continue
        pj = json.loads(pt)
        spec = pj["description"]
        data = pj["evidence"]
        names = [e["name"] for e in data]
        print(f"--- Page {pnum}/{total_pages} (files={names[:5]}{'...' if len(names)>5 else ''}) ---")
        try:
            ans = PR.dispatch_solve(spec, data)
            print(f"  -> solved: {ans[:90]}{'...' if len(ans)>90 else ''}")
        except NotImplementedError as e:
            print(f"\n!!! NEED NEW SOLVER at Page {pnum} !!!")
            print("DESCRIPTION:\n", spec)
            for item in data[:8]:
                if "json" in item:
                    j = item["json"]
                    print("  FILE:", item["name"], "keys:", {k: (len(v) if isinstance(v, (list, dict, str)) else v) for k, v in j.items()} if isinstance(j, dict) else type(j))
                    if isinstance(j, dict):
                        print("    sample:", {k: (v[:3] if isinstance(v, list) else (v[:60] if isinstance(v, str) else v)) for k, v in j.items()})
                else:
                    print("  FILE:", item["name"], {k: str(v)[:200] for k, v in item.items()})
            sys.exit(2)
        prev = ans
        cache[str(pnum)] = ans
        json.dump(cache, open(cache_path, "w"))

if __name__ == "__main__":
    main()
