import json, sys
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(43)

# --- Record 0: Latent Channel ---
def solve_rec0(data):
    j = data[0]["json"]
    states = j["states"]
    S = len(states)
    tc = j["transition_cost"]
    ec = j["emission_cost"]
    start = j["start"]
    term = j["terminal"]
    obs = j["observations"]
    T = len(obs)
    INF = 10**18

    # Backward DP: dp[t][s] = min cost to assign states for observations t..T-1 given state[t] = s
    # Wait: let's define dp[t][s] = min cost of obs[t..T-1] starting at state[t] = s, NOT counting transition INTO s,
    # INCLUDING emission_cost[s][obs[t]] and transitions t->t+1 .. T-2->T-1!
    dp = [[INF] * S for _ in range(T)]
    dp[T - 1][term] = ec[term][obs[T - 1]]
    for t in range(T - 2, -1, -1):
        ot = obs[t]
        nxt = dp[t + 1]
        for s in range(S):
            best = INF
            tcs = tc[s]
            for ns in range(S):
                v = tcs[ns] + nxt[ns]
                if v < best:
                    best = v
            dp[t][s] = ec[s][ot] + best

    # Total min cost from start to obs[0]
    min_cost = min(tc[start][s] + dp[0][s] for s in range(S))
    # Reconstruct lexicographically smallest path (order states by label character)
    state_order = sorted(range(S), key=lambda s: states[s])
    path = []
    prev = start
    for t in range(T):
        target = min_cost if t == 0 else (dp[t - 1][prev] - ec[prev][obs[t - 1]])
        chosen = None
        for s in state_order:
            if tc[prev][s] + dp[t][s] == target:
                chosen = s
                break
        assert chosen is not None
        path.append(states[chosen])
        prev = chosen
    assert prev == term
    ans = f"{min_cost}|{''.join(path)}"
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Reversible Loom ---
def step_F(row, rule, W, mask):
    # left = bit[(i-1)%W], center = bit[i], right = bit[(i+1)%W]
    # Note: left of bit i is bit (i-1)%W => shifting row LEFT by 1 puts bit (i-1) at bit i!
    # Wait: let's check carefully!
    # If bit 0 is at LSB (2^0), bit 1 at 2^1, ..., bit W-1 at 2^(W-1):
    # At position i:
    #   left = (row >> ((i - 1) % W)) & 1  -> this is bit i of ((row << 1) | (row >> (W - 1))) & mask!
    #   center = (row >> i) & 1            -> bit i of row
    #   right = (row >> ((i + 1) % W)) & 1 -> bit i of ((row >> 1) | ((row & 1) << (W - 1)))
    left = ((row << 1) | (row >> (W - 1))) & mask
    right = (row >> 1) | ((row & 1) << (W - 1))
    out = 0
    for idx in range(8):
        if (rule >> idx) & 1:
            ml = left if (idx & 4) else (mask ^ left)
            mc = row if (idx & 2) else (mask ^ row)
            mr = right if (idx & 1) else (mask ^ right)
            out |= (ml & mc & mr)
    return out

def rot_bit_left(x, r, W, mask):
    # Bitwise integer rotate left (bit i -> bit (i+r)%W)
    r %= W
    if r == 0: return x
    return ((x << r) | (x >> (W - r))) & mask

def rot_arr_left(x, r, W, mask):
    # Array rotate left when bit 0 is leftmost (bit (i+r)%W -> bit i)
    r %= W
    if r == 0: return x
    return ((x >> r) | (x << (W - r))) & mask

def solve_rec1(data, rot_mode="arr"):
    j = data[0]["json"]
    W = j["width"]
    mask = (1 << W) - 1
    cal = j["calibration"]
    rot_fn = rot_arr_left if rot_mode == "arr" else rot_bit_left
    unrot_fn = rot_bit_left if rot_mode == "arr" else rot_arr_left

    matches = []
    for rule in range(256):
        # Run calibration 0 to get candidate rotations
        c0 = cal[0]
        A, B = c0["initial"]
        for _ in range(c0["steps"]):
            A, B = B, A ^ step_F(B, rule, W, mask)
        eA, eB = c0["exported"]
        cand_rots = [r for r in range(W) if rot_fn(A, r, W, mask) == eA and rot_fn(B, r, W, mask) == eB]
        if not cand_rots:
            continue
        for r in cand_rots:
            ok = True
            for c in cal[1:]:
                a, b = c["initial"]
                for _ in range(c["steps"]):
                    a, b = b, a ^ step_F(b, rule, W, mask)
                if rot_fn(a, r, W, mask) != c["exported"][0] or rot_fn(b, r, W, mask) != c["exported"][1]:
                    ok = False
                    break
            if ok:
                matches.append((rule, r))

    print(f"Rec1 ({rot_mode}) matches:", matches)
    assert len(matches) == 1
    rule, rot = matches[0]
    eA, eB = j["exported_terminal"]
    A = unrot_fn(eA, rot, W, mask)
    B = unrot_fn(eB, rot, W, mask)
    for _ in range(j["main_steps"]):
        A, B = B ^ step_F(A, rule, W, mask), A
    # Forward verify
    ca, cb = A, B
    for _ in range(j["main_steps"]):
        ca, cb = cb, ca ^ step_F(cb, rule, W, mask)
    assert rot_fn(ca, rot, W, mask) == eA and rot_fn(cb, rot, W, mask) == eB
    ans = f"{rule},{rot},{A},{B}"
    print(f"Rec1 ({rot_mode}) ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1_arr = solve_rec1(recs[1][1], "arr")
if not cvm.submit(43, [a0, a1_arr]):
    a1_bit = solve_rec1(recs[1][1], "bit")
    cvm.submit(43, [a0, a1_bit])
