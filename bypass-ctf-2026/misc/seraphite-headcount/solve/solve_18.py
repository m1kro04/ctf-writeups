import json
import os
from collections import Counter, defaultdict
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_18.json")) as f:
    p18 = json.load(f)

data = p18["evidence"][0]["json"]
leaves = sorted(data["leaves"])
N = len(leaves)
reps = data["replicates"]
print(f"N={N} leaves, replicates={len(reps)} (expected {N*(N-1)//2 * 7})")

by_pair = defaultdict(list)
for u, v, d in reps:
    if u > v:
        u, v = v, u
    by_pair[(u, v)].append(d)

assert len(by_pair) == N * (N - 1) // 2

dist = {}
for (u, v), vals in by_pair.items():
    assert len(vals) == 7
    mode, cnt = Counter(vals).most_common(1)[0]
    assert cnt == 5, f"Pair {(u, v)}: vals={vals}, mode={mode} cnt={cnt}"
    dist[(u, v)] = mode
    dist[(v, u)] = mode

# Verify exact ultrametric property for all triples
for i in range(N):
    for j in range(i + 1, N):
        for k in range(j + 1, N):
            a, b, c = leaves[i], leaves[j], leaves[k]
            dab, dbc, dac = dist[(a, b)], dist[(b, c)], dist[(a, c)]
            s = sorted([dab, dbc, dac])
            assert s[1] == s[2], f"Ultrametric fail on {(a,b,c)}: {s}"

# Reconstruct binary merges in increasing height order
clusters = {l: [l] for l in leaves}
merges = []
while len(clusters) > 1:
    # Find minimum distance between any two distinct clusters
    cids = list(clusters.keys())
    best_h = 10**18
    best_pairs = []
    for i in range(len(cids)):
        for j in range(i + 1, len(cids)):
            c1, c2 = cids[i], cids[j]
            h = dist[(clusters[c1][0], clusters[c2][0])]
            if h < best_h:
                best_h = h
                best_pairs = [(c1, c2)]
            elif h == best_h:
                best_pairs.append((c1, c2))
    assert len(best_pairs) == 1, f"Non-binary / tied merge at height {best_h}: {best_pairs}"
    c1, c2 = best_pairs[0]
    # Verify all cross pairs have exact distance best_h
    for u in clusters[c1]:
        for v in clusters[c2]:
            assert dist[(u, v)] == best_h
    merged = sorted(clusters[c1] + clusters[c2])
    merges.append((best_h, merged))
    del clusters[c1]
    del clusters[c2]
    clusters[merged[0]] = merged

assert len(merges) == N - 1
assert len({h for h, _ in merges}) == N - 1
print(f"Reconstructed {len(merges)} binary merges cleanly! Heights: {[h for h, _ in merges[:6]]} ... {[h for h, _ in merges[-3:]]}")

ans = ";".join(f"{h}:" + ",".join(cl) for h, cl in merges)
print("Page 18 answer:", ans[:120] + "...")
p19_str = decrypt_page(notebook, pages, 19, ans)
with open(os.path.join(PAGES_DIR, "page_19.json"), "w") as f:
    f.write(p19_str)
print("\n=== PAGE 19 ===")
print(p19_str[:4000])
