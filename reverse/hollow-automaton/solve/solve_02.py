import json, sys, hashlib
from collections import Counter, defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(2)

# --- Record 0 ---
def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    bal = by_name["balances.json"]
    clr = by_name["clearing.json"]
    mer = by_name["merchant.json"]

    # 1. Clock calibration
    offs = defaultdict(Counter)
    for rec in clr["clock_calibration"]:
        offs[rec["terminal"]][rec["raw"] - rec["trusted"]] += 1
    term_off = {}
    for t, c in offs.items():
        val, cnt = c.most_common(1)[0]
        assert cnt == 5, (t, c)
        term_off[t] = val

    # 2. Deduplicate by id
    def dedup(lst):
        seen = {}
        out = []
        for x in lst:
            i = x["id"]
            if i in seen:
                assert seen[i] == x, f"Non-identical dup {i}: {seen[i]} vs {x}"
            else:
                seen[i] = x
                out.append(x)
        return out

    events = dedup(mer["events"])
    credits = dedup(clr["credits"])
    refunds = dedup(mer["refunds"])
    print(f"Deduped: events={len(events)} credits={len(credits)} refunds={len(refunds)}")
    assert len(events) == len(credits)

    rates = clr["rates"]
    def conv(amt, rate_id):
        n, d = rates[rate_id]
        return (2 * n * amt + d) // (2 * d)

    # 3. Group and match
    ev_groups = defaultdict(list)
    for e in events:
        key = (e["terminal"], e["auth"], e["rate"], conv(e["minor"], e["rate"]))
        ev_groups[key].append(e)

    cr_groups = defaultdict(list)
    for c in credits:
        key = (c["terminal"], c["auth"], c["rate"], c["settled_minor"])
        c2 = dict(c)
        c2["corr_time"] = c["raw_time"] - term_off[c["terminal"]]
        cr_groups[key].append(c2)

    assert set(ev_groups.keys()) == set(cr_groups.keys())
    pay_match = {}
    for key, evs in ev_groups.items():
        crs = cr_groups[key]
        assert len(evs) == len(crs)
        evs_s = sorted(evs, key=lambda x: (x["time"], x["id"]))
        crs_s = sorted(crs, key=lambda x: (x["corr_time"], x["id"]))
        # Check if time ties exist within group
        if len(evs) > 1:
            ev_times = [x["time"] for x in evs_s]
            cr_times = [x["corr_time"] for x in crs_s]
            if len(set(ev_times)) < len(ev_times) or len(set(cr_times)) < len(cr_times):
                print("Time tie in group:", key, ev_times, cr_times)
        for e, c in zip(evs_s, crs_s):
            dt = c["corr_time"] - e["time"]
            assert dt in (0, 1), f"Bad dt={dt} in {key}: {e} vs {c}"
            pay_match[e["id"]] = (e, c)

    # 4. Compute closing balances
    comp = dict(bal["opening"])
    for pid, (e, c) in pay_match.items():
        comp[e["source"]] -= e["minor"]
        comp[c["destination"]] += c["settled_minor"]
    for r in refunds:
        e, c = pay_match[r["payment"]]
        comp[e["source"]] += r["minor"]
        comp[c["destination"]] -= conv(r["minor"], e["rate"])

    diffs = []
    for acc in sorted(comp.keys()):
        d = bal["reported_close"][acc] - comp[acc]
        if d != 0:
            diffs.append(f"{acc}:{d}")
    print(f"Found {len(diffs)} diffs:", diffs)
    assert len(diffs) == 11
    return ",".join(diffs)

# --- Record 1 ---
def solve_rec1(data):
    j = data[0]["json"]
    p = j["p"]
    exps = []
    for g, y in j["calibration"]:
        # Brute force odd e in [1, 65535] (only 32768 values!)
        cur = g % p
        g2 = (g * g) % p
        found = None
        for e in range(1, p - 1, 2):
            if cur == y:
                found = e
                break
            cur = (cur * g2) % p
        assert found is not None
        exps.append(found)
    print("Rec1 exponents:", exps)
    invs = [pow(e, -1, p - 1) for e in exps]
    chars = []
    for idx, val in enumerate(j["target"]):
        m = pow(val, invs[idx % len(invs)], p)
        chars.append(chr(m))
    msg = "".join(chars)
    print("Rec1 msg:", msg)
    assert hashlib.sha256(msg.encode("utf-8")).hexdigest() == j["answer_sha256"]
    return msg

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(2, [a0, a1])
