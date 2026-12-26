import itertools
import json
import os
from collections import Counter
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_12.json")) as f:
    p12 = json.load(f)

data = p12["evidence"][0]["json"]
G = [tuple(p) for p in data["global"]]
G_set = set(G)
scans = data["scans"]
print(f"Global points: {len(G)}, scans: {len(scans)}")

results = []
for sc in scans:
    sid = sc["id"]
    L = sc["points"]
    matches = []
    for perm in itertools.permutations([0, 1, 2]):
        p0, p1, p2 = perm
        for s0, s1, s2 in itertools.product([-1, 1], repeat=3):
            votes = Counter()
            rl = [(s0 * pt[p0], s1 * pt[p1], s2 * pt[p2]) for pt in L]
            for gx, gy, gz in G:
                for rx, ry, rz in rl:
                    votes[(gx - rx, gy - ry, gz - rz)] += 1
            best_t, cnt = votes.most_common(1)[0]
            if cnt == 21:
                # Double check distinct global points matched
                tx, ty, tz = best_t
                matched_g = {(rx + tx, ry + ty, rz + tz) for rx, ry, rz in rl} & G_set
                if len(matched_g) == 21:
                    matches.append((perm, (s0, s1, s2), best_t))
    print(f"  {sid}: matches={matches}")
    assert len(matches) == 1
    perm, signs, trans = matches[0]
    vals = list(perm) + list(signs) + list(trans)
    results.append((sid, f"{sid}:" + ",".join(str(x) for x in vals)))

results.sort()
ans = ";".join(s for _, s in results)
print("Page 12 answer:", ans)
p13_str = decrypt_page(notebook, pages, 13, ans)
with open(os.path.join(PAGES_DIR, "page_13.json"), "w") as f:
    f.write(p13_str)
print("\n=== PAGE 13 ===")
print(p13_str[:4000])
