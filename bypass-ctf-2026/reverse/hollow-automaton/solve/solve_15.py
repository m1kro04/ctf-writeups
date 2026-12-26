import json, sys, hashlib
from collections import Counter, defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(15)

# --- Record 0: Drift Register ---
def solve_rec0(data):
    j = data[0]["json"]
    gains = j["gain_options"]
    b_lo, b_hi = j["bias_bounds"]
    p_lo, p_hi = j["step_period_bounds"]
    bad = j["bad_per_device"]

    by_dev = defaultdict(list)
    for rec in j["calibration"]:
        by_dev[rec["device"]].append((rec["reference"], rec["raw"]))

    params = {}
    for dev in sorted(by_dev.keys()):
        obs = by_dev[dev]
        cands = []
        for g in gains:
            for per in range(p_lo, p_hi + 1):
                cnt = Counter()
                for t, raw in obs:
                    b = raw - g * t - (t // per)
                    if b_lo <= b <= b_hi:
                        cnt[b] += 1
                if cnt:
                    b, c = cnt.most_common(1)[0]
                    if len(obs) - c == bad:
                        cands.append((g, b, per))
        assert len(cands) == 1, (dev, cands)
        params[dev] = cands[0]
    print("Rec0 params:", params)

    def invert_raw(dev, raw):
        g, b, per = params[dev]
        # f(t) = g*t + b + t//per, strictly increasing
        lo = (raw - b) // (g + 1) - 100
        hi = (raw - b) // g + 100
        while lo <= hi:
            mid = (lo + hi) // 2
            val = g * mid + b + (mid // per)
            if val == raw:
                return mid
            elif val < raw:
                lo = mid + 1
            else:
                hi = mid - 1
        raise ValueError(f"Cannot invert {dev} raw={raw}")

    ev_list = []
    for ev in j["events"]:
        t = invert_raw(ev["device"], ev["raw"])
        ev_list.append((t, ev["id"]))
    ev_list.sort()
    assert len(set(t for t, _ in ev_list)) == len(ev_list)
    ids = ",".join(eid for _, eid in ev_list)
    cal_str = ";".join(f"{dev}:{params[dev][0]},{params[dev][1]},{params[dev][2]}" for dev in sorted(params))
    ans = f"{ids}|{cal_str}"
    print("Rec0 ans head:", ans[:100], "...")
    return ans

# --- Record 1: State Bus ---
def solve_rec1(data):
    j = data[0]["json"]
    # row = [state, inp, out, next_state]
    trans = {}
    for st, inp, out, nxt in j["probes"]:
        key = (st, out)
        assert key not in trans
        trans[key] = (inp, nxt)
    cur = 0
    inps = []
    for o in j["target"]:
        inp, nxt = trans[(cur, o)]
        inps.append(str(inp))
        cur = nxt
    ans = "".join(inps)
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(15, [a0, a1])
