import json, sys
import z3
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(44)

# --- Record 0: Fragmented Seating ---
def solve_rec0(data):
    j = data[0]["json"]
    names = j["names"]
    N = len(names)
    idx = {nm: i for i, nm in enumerate(names)}
    s = z3.Solver()
    pos = [z3.Int(f"p_{i}") for i in range(N)]
    for p in pos:
        s.add(p >= 0, p < N)
    s.add(z3.Distinct(pos))

    def zabs(e):
        return z3.If(e >= 0, e, -e)

    for c in j["constraints"]:
        a = pos[idx[c["a"]]]
        b = pos[idx[c["b"]]]
        kind = c["kind"]
        if kind == "distance":
            s.add(zabs(a - b) == c["value"])
        elif kind == "before":
            s.add(a < b)
        elif kind == "parity":
            s.add((a - b) % 2 == c["value"])
        elif kind == "gap":
            s.add(zabs(a - b) >= c["value"])
        else:
            raise ValueError(f"Unknown constraint {c}")

    assert s.check() == z3.sat
    m = s.model()
    vals = [m[p].as_long() for p in pos]
    s.add(z3.Or([pos[i] != vals[i] for i in range(N)]))
    assert s.check() == z3.unsat, "Non-unique seating!"
    order = [None] * N
    for i, v in enumerate(vals):
        order[v] = names[i]
    ans = ",".join(order)
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Red Dispatch: Shared Rig ---
def solve_rec1(data):
    j = data[0]["json"]
    jobs = j["jobs"]
    crews = j["crews"]
    fees = j["fees"]
    init_tr = j["initial_travel"]
    tr_time = j["transfer_time"]
    tr_fee = j["transfer_fee"]
    tr_chg = j["travel_charge"]

    C = len(crews)
    J = len(jobs)
    assert J == 2 * C

    # Precompute valid ordered pairs (j1, j2) for each crew c
    # Entry: (cost, j1_id, j2_id, job_mask, rig_mask)
    crew_pairs = []
    for c in range(C):
        ready = crews[c]["ready"]
        plist = []
        for j1 in range(J):
            f1 = fees[c][j1]
            if f1 is None:
                continue
            s1 = max(jobs[j1]["earliest"], ready + init_tr[c][j1])
            e1 = s1 + jobs[j1]["duration"]
            if e1 > jobs[j1]["latest_finish"]:
                continue
            rm1 = 0
            if jobs[j1]["equipment"]:
                for t in range(s1, e1):
                    rm1 |= (1 << t)
            for j2 in range(J):
                if j2 == j1:
                    continue
                f2 = fees[c][j2]
                if f2 is None:
                    continue
                s2 = max(jobs[j2]["earliest"], e1 + tr_time[j1][j2])
                e2 = s2 + jobs[j2]["duration"]
                if e2 > jobs[j2]["latest_finish"]:
                    continue
                rm2 = rm1
                if jobs[j2]["equipment"]:
                    for t in range(s2, e2):
                        rm2 |= (1 << t)
                cost = f1 + f2 + tr_fee[j1][j2] + init_tr[c][j1] * tr_chg
                jmask = (1 << j1) | (1 << j2)
                plist.append((cost, jobs[j1]["id"], jobs[j2]["id"], jmask, rm2))
        plist.sort() # sort by cost, then lex (j1_id, j2_id)
        crew_pairs.append(plist)
    print("Rec1 valid pairs per crew:", [len(x) for x in crew_pairs])

    # Suffix minimum cost lower bound
    min_c = [p[0][0] for p in crew_pairs]
    suf_min = [0] * (C + 1)
    for c in range(C - 1, -1, -1):
        suf_min[c] = suf_min[c + 1] + min_c[c]

    best_cost = 10**18
    best_vec = None
    cur_vec = [None] * C

    # Check if we can also order crews by fewest pairs while tracking exact lex tie-break
    order = sorted(range(C), key=lambda c: len(crew_pairs[c]))
    ord_min = [crew_pairs[c][0][0] for c in order]
    ord_suf = [0] * (C + 1)
    for i in range(C - 1, -1, -1):
        ord_suf[i] = ord_suf[i + 1] + ord_min[i]

    def dfs(idx, cur_cost, jmask, rmask):
        nonlocal best_cost, best_vec
        if cur_cost + ord_suf[idx] > best_cost:
            return
        if idx == C:
            vec = tuple(cur_vec)
            if cur_cost < best_cost or (cur_cost == best_cost and (best_vec is None or vec < best_vec)):
                best_cost = cur_cost
                best_vec = vec
            return
        c = order[idx]
        for cost, j1_id, j2_id, jm, rm in crew_pairs[c]:
            if cur_cost + cost + ord_suf[idx + 1] > best_cost:
                break
            if (jmask & jm) == 0 and (rmask & rm) == 0:
                cur_vec[c] = (j1_id, j2_id)
                dfs(idx + 1, cur_cost + cost, jmask | jm, rmask | rm)

    dfs(0, 0, 0, 0)
    assert best_vec is not None
    # Sort by crew ID order
    crew_ord = sorted(range(C), key=lambda c: crews[c]["id"])
    parts = [f"{crews[c]['id']}:{best_vec[c][0]}>{best_vec[c][1]}" for c in crew_ord]
    ans = "|".join(parts) + f"|{best_cost}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(44, [a0, a1])
