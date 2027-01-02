#!/usr/bin/env python3
"""The Misfiled Dispatch — weighted union-find for spacings, then backtracking over components."""
import hashlib, json
d = json.load(open("misfiled/trays.json")); ids, n = d["ids"], len(d["ids"])
diffs = {}
for a, b, k in d["spacing"]: diffs.setdefault(a, []).append((b, k)); diffs.setdefault(b, []).append((a, -k))
seen, comps = set(), []
for x in ids:
    if x in seen: continue
    rel, stack = {x: 0}, [x]
    while stack:
        u = stack.pop()
        for v, k in diffs.get(u, []):
            if v not in rel: rel[v] = rel[u] + k; stack.append(v)
    seen.update(rel); comps.append(rel)
comps.sort(key=len, reverse=True); pos = {}
def rec(ci):
    if ci == len(comps): return len(pos) == n
    rel = comps[ci]; lo, hi = min(rel.values()), max(rel.values())
    for base in range(-lo, n - hi):
        cand = {x: base + v for x, v in rel.items()}
        if any(p in pos.values() for p in cand.values()): continue
        if any((a in cand and b in pos and not cand[a] < pos[b]) or (b in cand and a in pos and not pos[a] < cand[b]) for a, b in d["edges"]): continue
        pos.update(cand)
        if rec(ci + 1): return True
        for x in cand: del pos[x]
    return False
assert rec(0)
order = [None] * n
for k, v in pos.items(): order[v] = k
print("flag: 0xV01D{" + hashlib.sha256(":".join(order).encode()).hexdigest()[:32] + "}")
