#!/usr/bin/env python3
"""The Morrow Annex — BFS over (x, y, minute % 20, token, stamps); moves tried D,L,R,U,W."""
import hashlib, json, re
from collections import deque
src = open("morrow/case.js").read()
data = json.loads(re.search(r"window\.CASE=(\{.*\})\s*;?\s*$", src, re.S).group(1))["data"]
m, deadline = data["map"], data["deadline"]
q = deque([((1, 1), 0, 0, 0, "")]); seen = {(1, 1, 0, 0, 0)}
while q:
    (x, y), minute, token, stamps, path = q.popleft()
    if m[y][x] == "E": print("WIN", len(path), path); print("flag: 0xV01D{" + hashlib.sha256(path.encode()).hexdigest()[:32] + "}"); break
    if minute >= deadline: continue
    for mv, (dx, dy) in {"D": (0, 1), "L": (-1, 0), "R": (1, 0), "U": (0, -1), "W": (0, 0)}.items():
        nx, ny, nm = x + dx, y + dy, minute + 1
        if nm > deadline: continue
        t = m[ny][nx] if 0 <= ny < len(m) and 0 <= nx < len(m[0]) else "#"
        if t == "#" or (t == "D" and (not token or (nm + 2) % 5 > 1)) or (t == "C" and nm % 4 != 3) or (t == "E" and stamps != 7): continue
        ns = stamps | (1 << (int(t) - 1)) if t in "123" else stamps
        nt = token or t == "B"
        key = (nx, ny, nm % 20, nt, ns)
        if key not in seen: seen.add(key); q.append(((nx, ny), nm, nt, ns, path + mv))
