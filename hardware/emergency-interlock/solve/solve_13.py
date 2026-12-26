import json
import os
from collections import Counter, defaultdict
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_13.json")) as f:
    p13 = json.load(f)

print("Evidence:", [e["name"] for e in p13["evidence"]])
ev = {e["name"]: e["json"] for e in p13["evidence"]}
for k, v in ev.items():
    print(k, list(v.keys()))

obs = ev["observations.json"]
P = obs["p"]
probes = obs["probes"]
N = len(probes[0][1])
print(f"P={P}, N={N}, probes={len(probes)}")

by_letter = defaultdict(list)
for lbl, bef, aft in probes:
    by_letter[lbl].append((bef, aft))

rules = {}
for lbl in sorted(by_letter):
    plist = by_letter[lbl]
    # Majority changed cell -> i
    chg_counts = Counter()
    for bef, aft in plist:
        for idx in range(N):
            if bef[idx] != aft[idx]:
                chg_counts[idx] += 1
    i = chg_counts.most_common(1)[0][0]
    best = None  # (matches, j, a, b)
    for j in range(N):
        if j == i:
            continue
        # Try pairs of probes to solve delta = a*x + b mod P
        pair_votes = Counter()
        for p1_idx in range(len(plist)):
            b1, a1 = plist[p1_idx]
            x1 = b1[j]
            d1 = (a1[i] - b1[i]) % P
            for p2_idx in range(p1_idx + 1, len(plist)):
                b2, a2 = plist[p2_idx]
                x2 = b2[j]
                d2 = (a2[i] - b2[i]) % P
                if x1 == x2:
                    continue
                a = ((d2 - d1) * pow((x2 - x1) % P, -1, P)) % P
                if a == 0:
                    continue
                b = (d1 - a * x1) % P
                pair_votes[(a, b)] += 1
        if pair_votes:
            (a, b), _ = pair_votes.most_common(1)[0]
            # Count exact matches (all N cells match!)
            exact = 0
            for bef, aft in plist:
                exp = list(bef)
                exp[i] = (exp[i] + a * bef[j] + b) % P
                if exp == aft:
                    exact += 1
            if best is None or exact > best[0]:
                best = (exact, j, a, b)
    exact, j, a, b = best
    print(f"  {lbl}: i={i}, j={j}, a={a}, b={b} (exact {exact}/{len(plist)})")
    rules[lbl] = (i, j, a, b)

# Verify total faulty probes
bad_probes = 0
for lbl, bef, aft in probes:
    i, j, a, b = rules[lbl]
    exp = list(bef)
    exp[i] = (exp[i] + a * bef[j] + b) % P
    if exp != aft:
        diffs = [k for k in range(N) if exp[k] != aft[k]]
        assert len(diffs) == 1, f"More than 1 false cell? {lbl} diffs={diffs}"
        bad_probes += 1
print("Total bad probes:", bad_probes)
assert bad_probes == 10

# Inspect sequence / terminal state
for k, v in obs.items():
    if k not in ("p", "probes"):
        print("obs extra:", k, str(v)[:120])
for name, data in ev.items():
    if name != "observations.json":
        print("other ev:", name, {k: str(v)[:120] for k, v in data.items()})

# Rewind!
prog_ev = ev[[k for k in ev if k != "observations.json"][0]] if len(ev) > 1 else obs
seq = prog_ev.get("sequence") or prog_ev.get("program") or prog_ev.get("steps") or prog_ev.get("ops")
final = prog_ev.get("final") or prog_ev.get("terminal") or prog_ev.get("end") or prog_ev.get("after")
if seq is not None and final is not None:
    cur = list(final)
    for lbl in reversed(seq):
        i, j, a, b = rules[lbl]
        cur[i] = (cur[i] - a * cur[j] - b) % P
    # Forward check
    chk = list(cur)
    for lbl in seq:
        i, j, a, b = rules[lbl]
        chk[i] = (chk[i] + a * chk[j] + b) % P
    assert chk == list(final)
    ans = ",".join(str(x) for x in cur)
    print("Page 13 answer:", ans)
    p14_str = decrypt_page(notes, 14, ans)
    with open(os.path.join(PAGES_DIR, "page_14.json"), "w") as f:
        f.write(p14_str)
    print("\n=== PAGE 14 ===")
    print(p14_str[:4000])
