import base64
import hashlib
import itertools
import json
import os
import random
import re
import struct
import subprocess
import sys
import zlib
from collections import Counter, defaultdict
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "steganography", "a-photograph-for-sarah", "solve")))
import auto_solve as sarah_solvers

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "silver_lake")
ARCH = os.path.join(BASE, "archive_out.bin")
RECS_DIR = os.path.join(BASE, "records")
os.makedirs(RECS_DIR, exist_ok=True)

def load_archive():
    lines = open(ARCH, "r", encoding="utf-8").read().splitlines()
    hdr = json.loads(lines[0])
    recs = {}
    for line in lines[1:]:
        s_seq, b85 = line.split("|", 1)
        recs[int(s_seq)] = b85
    return hdr, recs

def solve_dispatch(hdr):
    B = hdr["budget"]
    layers = hdr["layers"]
    glyphs = hdr["glyphs"]
    L = len(layers)
    K = len(glyphs[0])
    NEG = -10**18
    dp = [[[0] * (B + 1) for _ in range(K)] for _ in range(L + 1)]
    for t in range(L - 1, -1, -1):
        by_u = [[] for _ in range(K)]
        for pr, ds, c, rew in layers[t]:
            by_u[pr].append((ds, c, rew))
        nxt = dp[t + 1]
        cur = dp[t]
        for u in range(K):
            edges = by_u[u]
            cu = cur[u]
            for b in range(B + 1):
                best = NEG
                for ds, c, rew in edges:
                    if c <= b and nxt[ds][b - c] != NEG:
                        v = rew + nxt[ds][b - c]
                        if v > best:
                            best = v
                cu[b] = best
    tgt = dp[0][0][B]
    u = 0
    rem = B
    out = []
    for t in range(L):
        edges = sorted([(ds, c, rew) for pr, ds, c, rew in layers[t] if pr == u], key=lambda x: x[0])
        picked = False
        for ds, c, rew in edges:
            if c <= rem and dp[t + 1][ds][rem - c] != NEG and rew + dp[t + 1][ds][rem - c] == tgt:
                out.append(glyphs[t][ds])
                u = ds
                rem -= c
                tgt -= rew
                picked = True
                break
        assert picked
    return "".join(out)

def decrypt_rec(domain, seq, b85_str, prev_str):
    ct = base64.b85decode(b85_str)
    seed = domain.encode("ascii") + struct.pack(">I", seq) + prev_str.encode("utf-8")
    stream = hashlib.shake_256(seed).digest(len(ct))
    raw = bytes(a ^ b for a, b in zip(ct, stream))
    return zlib.decompress(raw).decode("utf-8")

def solve_sable_grammar(ev):
    pc = ev["parallel-corpus.json"]
    examples = pc["examples"]
    queries = pc["queries"]

    # Group examples by tense
    by_tense = defaultdict(list)
    for ex in examples:
        words = ex["utterance"].split()
        g = ex["gloss"]
        tense = g[5]
        if tense != "?":
            by_tense[tense].append((words, g))

    # For each tense, find which position (0,1,2) is S, O, V
    tense_order = {}  # tense -> (pos_S, pos_O, pos_V)
    for tense, items in by_tense.items():
        best_perm = None
        for pS, pO, pV in itertools.permutations([0, 1, 2]):
            # Check consistency: each word at pS -> unique (subj, snum), pO -> unique (obj, onum), pV -> unique verb
            mS, mO, mV = {}, {}, {}
            bad = 0
            for words, g in items:
                s, sn, v, o, on, _ = g
                if s != "?" and sn != "?":
                    w = words[pS]
                    if w in mS and mS[w] != (s, sn): bad += 1
                    mS[w] = (s, sn)
                if o != "?" and on != "?":
                    w = words[pO]
                    if w in mO and mO[w] != (o, on): bad += 1
                    mO[w] = (o, on)
                if v != "?":
                    w = words[pV]
                    if w in mV and mV[w] != v: bad += 1
                    mV[w] = v
            if bad == 0:
                best_perm = (pS, pO, pV)
                break
        assert best_perm is not None, f"Could not align roles for tense {tense}"
        tense_order[tense] = best_perm

    # Collect surface words for S, O, V
    s_words = defaultdict(set)  # (noun, num) -> set of surface S-words
    o_words = defaultdict(set)
    v_words = defaultdict(lambda: defaultdict(set))  # tense -> verb -> set of surface V-words
    all_S, all_O = set(), set()
    all_V_by_t = defaultdict(set)

    for tense, items in by_tense.items():
        pS, pO, pV = tense_order[tense]
        for words, g in items:
            s, sn, v, o, on, _ = g
            all_S.add(words[pS])
            all_O.add(words[pO])
            all_V_by_t[tense].add(words[pV])
            if s != "?" and sn != "?":
                s_words[(s, sn)].add(words[pS])
            if o != "?" and on != "?":
                o_words[(o, on)].add(words[pO])
            if v != "?":
                v_words[tense][v].add(words[pV])

    def lcp(strs):
        s = list(strs)
        p = s[0]
        for x in s[1:]:
            while not x.startswith(p):
                p = p[:-1]
        return p

    def lcs(strs):
        s = list(strs)
        p = s[0]
        for x in s[1:]:
            while not x.endswith(p):
                p = p[1:]
        return p

    # Determine role affix mode (prefix vs suffix)
    s_pre, o_pre = lcp(all_S), lcp(all_O)
    s_suf, o_suf = lcs(all_S), lcs(all_O)
    role_mode = None
    role_aff = None
    for mode, sa, oa in [("pre", s_pre, o_pre), ("suf", s_suf, o_suf)]:
        if not sa or not oa or sa == oa:
            continue
        def strip_r(w, a):
            return w[len(a):] if mode == "pre" else w[:-len(a)]
        # Verify bodies match between S and O for shared (noun, num)
        ok = True
        for key in set(s_words) & set(o_words):
            sb = {strip_r(w, sa) for w in s_words[key]}
            ob = {strip_r(w, oa) for w in o_words[key]}
            if sb != ob:
                ok = False
                break
        if ok:
            role_mode = mode
            role_aff = (sa, oa)
            break
    assert role_mode is not None, f"Could not determine role affixes: pre=({s_pre},{o_pre}) suf=({s_suf},{o_suf})"
    sa, oa = role_aff

    def strip_role(w, is_subj):
        a = sa if is_subj else oa
        if role_mode == "pre":
            return w[len(a):] if w.startswith(a) else None
        else:
            return w[:-len(a)] if w.endswith(a) else None

    # Determine verb tense affixes (prefix vs suffix)
    tenses = list(by_tense.keys())
    v_mode = None
    v_aff = None
    for mode in ("suf", "pre"):
        affs = {t: (lcs(all_V_by_t[t]) if mode == "suf" else lcp(all_V_by_t[t])) for t in tenses}
        if any(not a for a in affs.values()) or len(set(affs.values())) != len(tenses):
            continue
        def strip_v(w, t):
            a = affs[t]
            return w[:-len(a)] if mode == "suf" else w[len(a):]
        # Verify verb stems match across tenses
        v_stems = defaultdict(set)
        for t in tenses:
            for verb, ws in v_words[t].items():
                for w in ws:
                    v_stems[verb].add(strip_v(w, t))
        if all(len(st) == 1 for st in v_stems.values()):
            v_mode = mode
            v_aff = affs
            break
    assert v_mode is not None, "Could not determine verb tense affixes"

    verb_stem_to_gloss = {}
    for t in tenses:
        a = v_aff[t]
        for verb, ws in v_words[t].items():
            for w in ws:
                st = w[:-len(a)] if v_mode == "suf" else w[len(a):]
                verb_stem_to_gloss[st] = verb

    # Collect noun bodies -> (noun, num)
    body_to_gloss = {}
    noun_num_to_body = {}
    for (noun, num), ws in s_words.items():
        for w in ws:
            b = strip_role(w, True)
            body_to_gloss[b] = (noun, num)
            noun_num_to_body[(noun, num)] = b
    for (noun, num), ws in o_words.items():
        for w in ws:
            b = strip_role(w, False)
            body_to_gloss[b] = (noun, num)
            noun_num_to_body[(noun, num)] = b

    # Determine regular number affixes (one vs many) by comparing (noun, 'one') vs (noun, 'many')
    one_bodies = {n: b for (n, num), b in noun_num_to_body.items() if num == "one"}
    many_bodies = {n: b for (n, num), b in noun_num_to_body.items() if num == "many"}
    # Find most common (mode, one_aff, many_aff) across shared nouns
    num_votes = Counter()
    for n in set(one_bodies) & set(many_bodies):
        bo, bm = one_bodies[n], many_bodies[n]
        # Check suffix mode: longest common prefix is stem
        k = 0
        while k < len(bo) and k < len(bm) and bo[k] == bm[k]:
            k += 1
        if k > 0 and k < len(bo) and k < len(bm):
            num_votes[("suf", bo[k:], bm[k:])] += 1
        # Check prefix mode: longest common suffix is stem
        k2 = 0
        while k2 < len(bo) and k2 < len(bm) and bo[len(bo)-1-k2] == bm[len(bm)-1-k2]:
            k2 += 1
        if k2 > 0 and k2 < len(bo) and k2 < len(bm):
            num_votes[("pre", bo[:len(bo)-k2], bm[:len(bm)-k2])] += 1
    num_mode, one_aff, many_aff = num_votes.most_common(1)[0][0]

    # Build stem -> noun mapping from regular 'one' and 'many' bodies
    stem_to_noun = {}
    for (n, num), b in noun_num_to_body.items():
        aff = one_aff if num == "one" else many_aff
        if num_mode == "suf" and b.endswith(aff):
            stem_to_noun[b[:-len(aff)]] = n
        elif num_mode == "pre" and b.startswith(aff):
            stem_to_noun[b[len(aff):]] = n

    def decode_noun(body):
        if body in body_to_gloss:
            return body_to_gloss[body]
        for num, aff in (("one", one_aff), ("many", many_aff)):
            if num_mode == "suf" and body.endswith(aff):
                st = body[:-len(aff)]
                if st in stem_to_noun:
                    return (stem_to_noun[st], num)
            elif num_mode == "pre" and body.startswith(aff):
                st = body[len(aff):]
                if st in stem_to_noun:
                    return (stem_to_noun[st], num)
        raise RuntimeError(f"Unknown noun body: {body}")

    # Decode queries
    out = []
    for q in queries:
        words = q.split()
        decoded = None
        for tense in tenses:
            pS, pO, pV = tense_order[tense]
            wS, wO, wV = words[pS], words[pO], words[pV]
            bS = strip_role(wS, True)
            bO = strip_role(wO, False)
            if bS is None or bO is None:
                continue
            va = v_aff[tense]
            if v_mode == "suf":
                if not wV.endswith(va): continue
                vst = wV[:-len(va)]
            else:
                if not wV.startswith(va): continue
                vst = wV[len(va):]
            if vst not in verb_stem_to_gloss:
                continue
            try:
                subj, snum = decode_noun(bS)
                obj, onum = decode_noun(bO)
            except RuntimeError:
                continue
            verb = verb_stem_to_gloss[vst]
            decoded = f"{subj}-{snum}-{verb}-{obj}-{onum}-{tense}".lower()
            break
        assert decoded is not None, f"Failed query: {q}"
        out.append(decoded)
    return "|".join(out)

def solve_seq_alignment(ev):
    d = ev["alignment.json"]
    A, B = d["first"], d["second"]
    sub, dele, ins = d["substitution"], d["deletion"], d["insertion"]
    n, m = len(A), len(B)
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            best = INF
            if i < n:
                v = dele[A[i]] + dp[i + 1][j]
                if v < best: best = v
            if j < m:
                v = ins[B[j]] + dp[i][j + 1]
                if v < best: best = v
            if i < n and j < m:
                v = sub[A[i]][B[j]] + dp[i + 1][j + 1]
                if v < best: best = v
            dp[i][j] = best
    ops = []
    i = j = 0
    while i < n or j < m:
        cur = dp[i][j]
        if i < n and dele[A[i]] + dp[i + 1][j] == cur:
            ops.append("D"); i += 1
        elif j < m and ins[B[j]] + dp[i][j + 1] == cur:
            ops.append("I"); j += 1
        else:
            ops.append("M"); i += 1; j += 1
    return f"{dp[0][0]}|{''.join(ops)}"

def solve_postfix(ev):
    d = ev["experiments.json"]
    tags = d["operators"]
    faults = d["faults"]
    cal = d["calibration"]
    prog = d["program"]
    crc_exp = d["crc32"]
    ops = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]

    def eval_expr(expr, opmap):
        st = []
        for tok in expr:
            if isinstance(tok, int):
                st.append(tok & 0xFF)
            else:
                b = st.pop()
                a = st.pop()
                op = opmap[tok]
                if op == "ADD": v = (a + b) & 0xFF
                elif op == "SUB": v = (a - b) & 0xFF
                elif op == "MUL": v = (a * b) & 0xFF
                elif op == "XOR": v = a ^ b
                elif op == "ROL":
                    s = b & 7
                    v = ((a << s) | (a >> (8 - s))) & 0xFF
                elif op == "MIX": v = (3 * a + 5 * b) & 0xFF
                st.append(v)
        return st[0]

    for perm in itertools.permutations(ops):
        opmap = dict(zip(tags, perm))
        bad = 0
        for row in cal:
            if eval_expr(row["expression"], opmap) != row["result"]:
                bad += 1
                if bad > faults:
                    break
        if bad <= faults:
            msg = bytes(eval_expr(e, opmap) for e in prog)
            if (zlib.crc32(msg) & 0xFFFFFFFF) == crc_exp:
                pairs = ",".join(f"{t}:{op}" for t, op in sorted(opmap.items()))
                return msg.decode("ascii") + "|" + pairs
    raise RuntimeError("No postfix opmap found")

def solve_black_pendulum(ev):
    d = ev["sensor.json"]
    imp = d["impulses"]
    N = len(imp)
    fpos = d["final_position"]
    fv_lo, fv_hi = d["final_velocity_bounds"]
    ix_lo, ix_hi = d["initial_x_bounds"]
    iv_lo, iv_hi = d["initial_v_bounds"]
    d_lo, d_hi = d["divisors"]
    k_lo, k_hi = d["clock_shifts"]
    gains = d["gain_options"]
    b_lo, b_hi = d["bias_bounds"]
    corrupt_cnt = d["corrupt_count"]
    readings = d["readings"]
    n_read = len(readings)
    fvs = np.arange(fv_lo, fv_hi + 1, dtype=np.int64)

    hits = []
    for div in range(d_lo, d_hi + 1):
        x = np.full_like(fvs, fpos)
        v = fvs.copy()
        for t in range(N - 1, -1, -1):
            x = x - v
            v = v - imp[t] + (x // div)
        ok_idx = np.where((x >= ix_lo) & (x <= ix_hi) & (v >= iv_lo) & (v <= iv_hi))[0]
        for idx in ok_idx:
            ix = int(x[idx])
            iv = int(v[idx])
            fv = int(fvs[idx])
            # Re-simulate forward to get x_after[0..N-1]
            cx, cv = ix, iv
            x_after = [0] * N
            for t in range(N):
                cv = cv + imp[t] - (cx // div)
                cx = cx + cv
                x_after[t] = cx
            assert cx == fpos and cv == fv
            for k in range(k_lo, k_hi + 1):
                if any(r["tick"] + k < 0 or r["tick"] + k >= N for r in readings):
                    continue
                for g in gains:
                    biases = Counter(r["sensor"] - g * x_after[r["tick"] + k] for r in readings)
                    bias, cnt = biases.most_common(1)[0]
                    if cnt == n_read - corrupt_cnt and b_lo <= bias <= b_hi:
                        bad_ticks = sorted(r["tick"] for r in readings if r["sensor"] != g * x_after[r["tick"] + k] + bias)
                        hits.append(f"{ix},{iv},{div},{fv},{k},{g},{bias}|{','.join(map(str, bad_ticks))}")
    assert len(hits) == 1, f"Expected 1 pendulum hit, got {len(hits)}: {hits}"
    return hits[0]

def solve_shared_rig(ev):
    d = ev["schedule.json"]
    jobs = d["jobs"]
    crews = d["crews"]
    fees = d["fees"]
    init_tr = d["initial_travel"]
    tr_time = d["transfer_time"]
    tr_fee = d["transfer_fee"]
    tr_chg = d["travel_charge"]
    nc = len(crews)
    nj = len(jobs)

    # Generate all feasible (crew, j1, j2)
    vars_info = []  # (c, j1, j2, cost, rig_set)
    max_t = 0
    for c in range(nc):
        rdy = crews[c]["ready"]
        for j1 in range(nj):
            f1_fee = fees[c][j1]
            if f1_fee is None: continue
            s1 = max(jobs[j1]["earliest"], rdy + init_tr[c][j1])
            f1 = s1 + jobs[j1]["duration"]
            if f1 > jobs[j1]["latest_finish"]: continue
            for j2 in range(nj):
                if j2 == j1: continue
                f2_fee = fees[c][j2]
                if f2_fee is None: continue
                s2 = max(jobs[j2]["earliest"], f1 + tr_time[j1][j2])
                f2 = s2 + jobs[j2]["duration"]
                if f2 > jobs[j2]["latest_finish"]: continue
                cost = f1_fee + f2_fee + tr_fee[j1][j2] + init_tr[c][j1] * tr_chg
                rig = []
                if jobs[j1]["equipment"]:
                    rig.extend(range(s1, f1))
                if jobs[j2]["equipment"]:
                    rig.extend(range(s2, f2))
                if rig:
                    max_t = max(max_t, max(rig) + 1)
                vars_info.append((c, j1, j2, cost, rig))

    nv = len(vars_info)
    costs = np.array([v[3] for v in vars_info], dtype=np.float64)
    # Build constraint matrix: nc crew eqs + nj job eqs + max_t rig leqs
    nrows = nc + nj + max_t
    A = np.zeros((nrows, nv), dtype=np.float64)
    lb = np.zeros(nrows, dtype=np.float64)
    ub = np.ones(nrows, dtype=np.float64)
    lb[: nc + nj] = 1.0
    for vi, (c, j1, j2, _, rig) in enumerate(vars_info):
        A[c, vi] = 1.0
        A[nc + j1, vi] = 1.0
        A[nc + j2, vi] = 1.0
        for t in rig:
            A[nc + nj + t, vi] = 1.0

    def solve_milp(var_lb, var_ub, max_cost=None, obj=None):
        c_vec = costs if obj is None else obj
        A_use, lb_use, ub_use = A, lb, ub
        if max_cost is not None:
            A_use = np.vstack([A, costs[None, :]])
            lb_use = np.append(lb, -np.inf)
            ub_use = np.append(ub, float(max_cost) + 0.5)
        res = milp(
            c=c_vec,
            integrality=np.ones(nv, dtype=np.int8),
            bounds=Bounds(var_lb, var_ub),
            constraints=LinearConstraint(A_use, lb_use, ub_use),
        )
        return res

    res0 = solve_milp(np.zeros(nv), np.ones(nv))
    assert res0.success
    opt_cost = int(round(res0.fun))

    # Lexicographical tie-breaking in crew order
    vlb = np.zeros(nv)
    vub = np.ones(nv)
    chosen = []
    # Sort crew options by (jobs[j1]['id'], jobs[j2]['id'])
    for c in range(nc):
        c_vars = sorted(
            [vi for vi, v in enumerate(vars_info) if v[0] == c],
            key=lambda vi: (jobs[vars_info[vi][1]]["id"], jobs[vars_info[vi][2]]["id"]),
        )
        # Check current incumbent first? Actually test smallest lex pair that keeps cost <= opt_cost!
        # Optimize by assigning small weights proportional to rank for crew c
        obj = np.zeros(nv)
        for rnk, vi in enumerate(c_vars):
            obj[vi] = float(rnk)
        res_c = solve_milp(vlb, vub, max_cost=opt_cost, obj=obj)
        assert res_c.success
        picked_vi = next(vi for vi in c_vars if res_c.x[vi] > 0.5)
        vlb[picked_vi] = 1.0
        vub[picked_vi] = 1.0
        chosen.append(vars_info[picked_vi])

    # Format in crew ID order
    chosen.sort(key=lambda v: crews[v[0]]["id"])
    parts = [f"{crews[c]['id']}:{jobs[j1]['id']}>{jobs[j2]['id']}" for c, j1, j2, _, _ in chosen]
    parts.append(str(opt_cost))
    return "|".join(parts)

def solve_job_shop(ev):
    d = ev["job-shop.json"]
    M = d["machines"]
    jobs = d["jobs"]
    J = len(jobs)
    K = len(jobs[0])
    tot = J * K
    dat_path = os.path.join(BASE, "jsp_data.txt")
    c_path = os.path.join(BASE, "jsp_solve.c")
    bin_path = os.path.join(BASE, "jsp_solve")
    with open(dat_path, "w") as f:
        f.write(f"{J} {K} {M}\n")
        for j in range(J):
            for k in range(K):
                f.write(f"{jobs[j][k][0]} {jobs[j][k][1]}\n")
    with open(c_path, "w") as f:
        f.write(r"""
#include <stdio.h>
#include <stdlib.h>

static int J, K, M, TOT;
static int op_m[16][16], op_d[16][16];
static int rem_j_suf[16][17];
static int prog[16], jr[16], mr[16], rem_m[16];
static int seq[64], best_seq[64];
static int best_ms = 1000000000;

static void dfs(int depth, int cur_max) {
    if (cur_max >= best_ms) return;
    if (depth == TOT) {
        best_ms = cur_max;
        for (int i = 0; i < TOT; i++) best_seq[i] = seq[i];
        return;
    }
    /* Lower bound */
    for (int j = 0; j < J; j++) {
        if (jr[j] + rem_j_suf[j][prog[j]] >= best_ms) return;
    }
    for (int m = 0; m < M; m++) {
        if (rem_m[m] > 0) {
            int mn_st = 1000000000;
            for (int j = 0; j < J; j++) {
                int p = prog[j];
                if (p < K) {
                    int t = jr[j];
                    for (int q = p; q < K; q++) {
                        if (op_m[j][q] == m) {
                            if (t < mn_st) mn_st = t;
                            break;
                        }
                        t += op_d[j][q];
                    }
                }
            }
            int st = mr[m] > mn_st ? mr[m] : mn_st;
            if (st + rem_m[m] >= best_ms) return;
        }
    }
    /* Branch in strict lexicographic order j = 0..J-1 */
    for (int j = 0; j < J; j++) {
        int p = prog[j];
        if (p == K) continue;
        int m = op_m[j][p], dur = op_d[j][p];
        int old_jr = jr[j], old_mr = mr[m];
        int st = old_jr > old_mr ? old_jr : old_mr;
        int fin = st + dur;
        if (fin >= best_ms) continue;
        prog[j] = p + 1;
        jr[j] = fin;
        mr[m] = fin;
        rem_m[m] -= dur;
        seq[depth] = j;
        dfs(depth + 1, fin > cur_max ? fin : cur_max);
        prog[j] = p;
        jr[j] = old_jr;
        mr[m] = old_mr;
        rem_m[m] += dur;
    }
}

int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "r");
    fscanf(f, "%d %d %d", &J, &K, &M);
    TOT = J * K;
    for (int j = 0; j < J; j++) {
        for (int k = 0; k < K; k++) {
            fscanf(f, "%d %d", &op_m[j][k], &op_d[j][k]);
            rem_m[op_m[j][k]] += op_d[j][k];
        }
        rem_j_suf[j][K] = 0;
        for (int k = K - 1; k >= 0; k--) rem_j_suf[j][k] = rem_j_suf[j][k + 1] + op_d[j][k];
    }
    fclose(f);
    dfs(0, 0);
    printf("%d", best_ms);
    for (int i = 0; i < TOT; i++) printf(" %d", best_seq[i]);
    printf("\n");
    return 0;
}
""")
    subprocess.run(["gcc", "-O3", c_path, "-o", bin_path], check=True)
    out = subprocess.check_output([bin_path, dat_path], text=True).strip()
    parts = [int(x) for x in out.split()]
    return f"{parts[0]}|{','.join(map(str, parts[1:]))}"

def solve_trajectory_forge(ev):
    d = ev["tracks.json"]
    x0, y0 = d["anchored_position"]
    v_lo, v_hi = d["velocity_bounds"]
    a_lo, a_hi = d["acceleration_bounds"]
    frames = sorted(d["frames"], key=lambda fr: fr["tick"])
    ticks = [fr["tick"] for fr in frames]
    pt_sets = [set((p[0], p[1]) for p in fr["points"]) for fr in frames]
    xs_sets = [set(p[0] for p in fr["points"]) for fr in frames]
    ys_sets = [set(p[1] for p in fr["points"]) for fr in frames]
    t1 = ticks[1]

    cand_x = []
    for x1 in xs_sets[1]:
        for ax in range(a_lo, a_hi + 1):
            num = x1 - x0 - ax * t1 * (t1 - 1) // 2
            if num % t1 != 0: continue
            vx = num // t1
            if not (v_lo <= vx <= v_hi): continue
            if all((x0 + vx * t + ax * t * (t - 1) // 2) in xs_sets[k] for k, t in enumerate(ticks)):
                cand_x.append((vx, ax))

    cand_y = []
    for y1 in ys_sets[1]:
        for ay in range(a_lo, a_hi + 1):
            num = y1 - y0 - ay * t1 * (t1 - 1) // 2
            if num % t1 != 0: continue
            vy = num // t1
            if not (v_lo <= vy <= v_hi): continue
            if all((y0 + vy * t + ay * t * (t - 1) // 2) in ys_sets[k] for k, t in enumerate(ticks)):
                cand_y.append((vy, ay))

    hits = []
    for vx, ax in cand_x:
        for vy, ay in cand_y:
            coords = [(x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2) for t in ticks]
            if all(coords[k] in pt_sets[k] for k in range(len(ticks))):
                hits.append((vx, vy, ax, ay, coords))
    assert len(hits) == 1, f"Expected 1 trajectory, got {len(hits)}"
    vx, vy, ax, ay, coords = hits[0]
    return f"{x0},{y0},{vx},{vy},{ax},{ay}|" + ";".join(f"{x},{y}" for x, y in coords)

def solve_latent_channel(ev):
    d = ev["automaton.json"]
    states = d["states"]
    tr = d["transition_cost"]
    em = d["emission_cost"]
    start = d["start"]
    term = d["terminal"]
    obs = d["observations"]
    S = len(states)
    L = len(obs)
    INF = 10**18
    dp = [[INF] * S for _ in range(L)]
    dp[L - 1][term] = em[term][obs[L - 1]]
    for t in range(L - 2, -1, -1):
        ot = obs[t]
        nxt = dp[t + 1]
        cur = dp[t]
        for i in range(S):
            best = INF
            ti = tr[i]
            for j in range(S):
                v = ti[j] + nxt[j]
                if v < best: best = v
            cur[i] = em[i][ot] + best
    opt = min(tr[start][j] + dp[0][j] for j in range(S))
    order = sorted(range(S), key=lambda i: states[i])
    seq = []
    prev = start
    rem = opt
    for t in range(L):
        picked = None
        for j in order:
            if tr[prev][j] + dp[t][j] == rem:
                picked = j
                break
        assert picked is not None
        seq.append(states[picked])
        rem -= tr[prev][picked] + em[picked][obs[t]]
        prev = picked
    assert prev == term and rem == 0
    return f"{opt}|{''.join(seq)}"

def solve_state_bus(ev):
    obs = ev["observations.json"]
    tbl = {}
    for st, inp, out, nxt in obs["probes"]:
        tbl[(st, out)] = (inp, nxt)
    cur = 0
    res = []
    for o in obs["target"]:
        inp, cur = tbl[(cur, o)]
        res.append(str(inp))
    ans = "".join(res)
    assert hashlib.sha256(ans.encode()).hexdigest() == obs["answer_sha256"]
    return ans

def solve_numbered_shares(ev, spec):
    obs = ev["observations.json"]
    P = obs["p"]
    shares = obs["shares"]
    ans_sha = obs["answer_sha256"]
    # Parse degree from spec
    md = re.search(r"degree-(\d+)", spec)
    deg = int(md.group(1)) if md else 11
    k = deg + 1
    # Parse range [lo, hi]
    mr = re.search(r"\[(\d+),(\d+)\]", spec)
    x_lo, x_hi = (int(mr.group(1)), int(mr.group(2))) if mr else (1, 100)
    # Build (f1(x), f2(x)) lookup from spec (supports x²+17x+9 and x³+3x)
    pos_map = {}
    for x in range(x_lo, x_hi + 1):
        f1 = (x * x + 17 * x + 9) % P
        f2 = (x * x * x + 3 * x) % P
        pos_map[(f1, f2)] = x
    pts = [(pos_map[(a, b)], y % P) for a, b, y in shares]
    n = len(pts)
    rng = random.Random(7)
    for _ in range(5000):
        idxs = rng.sample(range(n), k)
        V = [[pow(pts[i][0], d, P) for d in range(k)] for i in idxs]
        yb = [pts[i][1] for i in idxs]
        coeffs = sarah_solvers.solve_mod(V, yb, P)
        if coeffs is None:
            continue
        ok = 0
        for xv, yv in pts:
            val = 0
            xp = 1
            for c in coeffs:
                val = (val + c * xp) % P
                xp = (xp * xv) % P
            if val == yv:
                ok += 1
        if ok >= n - 12:
            ans = ",".join(map(str, coeffs))
            if hashlib.sha256(ans.encode()).hexdigest() == ans_sha:
                return ans
    raise RuntimeError("Numbered shares RANSAC failed")

def solve_threefold_budget(ev):
    d = ev["budgets.json"]
    items = sorted(d["items"], key=lambda it: it["id"])
    budgets = d["budgets"]
    n = len(items)
    nb = len(budgets)
    vals = np.array([it["value"] for it in items], dtype=np.float64)
    A = np.zeros((nb, n), dtype=np.float64)
    for k in range(nb):
        for i in range(n):
            A[k, i] = float(items[i]["costs"][k])
    ub = np.array(budgets, dtype=np.float64)
    lb = np.full(nb, -np.inf)

    res0 = milp(
        c=-vals,
        integrality=np.ones(n, dtype=np.int8),
        bounds=Bounds(np.zeros(n), np.ones(n)),
        constraints=LinearConstraint(A, lb, ub),
    )
    assert res0.success
    opt_val = int(round(-res0.fun))

    # Lexicographically smallest sorted ID list achieving opt_val
    A_eq = np.vstack([A, vals[None, :]])
    lb_eq = np.append(lb, float(opt_val) - 0.5)
    ub_eq = np.append(ub, np.inf)
    vlb = np.zeros(n)
    vub = np.ones(n)
    cur_val = 0
    picked = []
    for i in range(n):
        if cur_val == opt_val:
            break
        # Test fixing x[i] = 1
        vlb[i] = 1.0
        res = milp(
            c=np.zeros(n),
            integrality=np.ones(n, dtype=np.int8),
            bounds=Bounds(vlb, vub),
            constraints=LinearConstraint(A_eq, lb_eq, ub_eq),
        )
        if res.success:
            picked.append(items[i]["id"])
            cur_val += items[i]["value"]
        else:
            vlb[i] = 0.0
            vub[i] = 0.0
    assert cur_val == opt_val
    return f"{opt_val}|{','.join(picked)}"

def solve_seating(ev):
    d = ev["seating.json"]
    names = d["names"]
    n = len(names)
    idx = {nm: i for i, nm in enumerate(names)}
    cons = [[] for _ in range(n)]
    deg = [0] * n
    for c in d["constraints"]:
        ia, ib = idx[c["a"]], idx[c["b"]]
        k, v = c["kind"], c["value"]
        cons[ia].append((ib, k, v, False))
        cons[ib].append((ia, k, v, True))
        deg[ia] += 1; deg[ib] += 1
    order = sorted(range(n), key=lambda i: -deg[i])
    pos = [-1] * n
    used = [False] * n
    sols = []

    def ok_pair(pa, pb, k, v):
        if k == "distance": return abs(pa - pb) == v
        if k == "before": return pa < pb
        if k == "after": return pa > pb
        if k == "parity": return (abs(pa - pb) % 2) == v
        if k == "gap": return abs(pa - pb) >= v
        raise ValueError(f"Unknown constraint kind {k}")

    def dfs(depth):
        if depth == n:
            sols.append(list(pos))
            return
        u = order[depth]
        for s in range(n):
            if used[s]: continue
            good = True
            for other, k, v, rev in cons[u]:
                po = pos[other]
                if po == -1: continue
                pa, pb = (po, s) if rev else (s, po)
                if not ok_pair(pa, pb, k, v):
                    good = False
                    break
            if good:
                pos[u] = s
                used[s] = True
                dfs(depth + 1)
                used[s] = False
                pos[u] = -1
    dfs(0)
    assert len(sols) == 1, f"Expected 1 seating solution, got {len(sols)}"
    p = sols[0]
    slots = [None] * n
    for i, s in enumerate(p):
        slots[s] = names[i]
    return ",".join(slots)

def solve_weighted_syntax(ev):
    d = ev["parse.json"]
    syms = d["symbols"]
    terms = d["terminals"]
    leaf = d["leaf_costs"]
    rules = d["rules"]
    root = d["root"]
    n = len(terms)
    by_par = defaultdict(list)
    for p, l, r, c in rules:
        by_par[p].append((l, r, c))
    # dp[(l, r, sym)] = (cost, serialized_str)
    dp = {}
    for i, t in enumerate(terms):
        for s in syms:
            dp[(i, i + 1, s)] = (leaf[s][t], f"{s}({t})")
    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length
            for s in syms:
                best = None
                for l_sym, r_sym, rc in by_par[s]:
                    for m in range(i + 1, j):
                        L = dp.get((i, m, l_sym))
                        if L is None: continue
                        R = dp.get((m, j, r_sym))
                        if R is None: continue
                        nc = rc + L[0] + R[0]
                        if best is not None and nc > best[0]:
                            continue
                        ns = f"{s}({L[1]},{R[1]})"
                        cand = (nc, ns)
                        if best is None or cand < best:
                            best = cand
                if best is not None:
                    dp[(i, j, s)] = best
    cost, tree = dp[(0, n, root)]
    return f"{cost}|{tree}"

def solve_fracture_plane(ev):
    d = ev["polygon.json"]
    n = d["vertices"]
    w = d["diagonal_cost"]
    INF = 10**18
    dp_cost = [[0] * n for _ in range(n)]
    dp_diags = [[() for _ in range(n)] for _ in range(n)]
    for length in range(2, n):
        for i in range(n - length):
            j = i + length
            best_c = INF
            best_d = None
            for k in range(i + 1, j):
                c = dp_cost[i][k] + dp_cost[k][j]
                if k - i >= 2:
                    c += w[i][k]
                if j - k >= 2:
                    c += w[k][j]
                if c > best_c:
                    continue
                left = dp_diags[i][k]
                if k - i >= 2:
                    left = tuple(sorted(left + ((i, k),)))
                right = dp_diags[k][j]
                if j - k >= 2:
                    right = tuple(sorted(right + ((k, j),)))
                cand_d = left + right
                if c < best_c or (c == best_c and cand_d < best_d):
                    best_c = c
                    best_d = cand_d
            dp_cost[i][j] = best_c
            dp_diags[i][j] = best_d
    cost = dp_cost[0][n - 1]
    diags = dp_diags[0][n - 1]
    assert len(diags) == n - 3
    assert list(diags) == sorted(diags)
    return f"{cost}|" + ",".join(f"{a}-{b}" for a, b in diags)

def solve_integer_lifts(ev):
    obs = ev["observations.json"]
    vals = [int(x) for x in obs["terminal"]]
    for i, j, c in reversed(obs["operations"]):
        assert i != j
        vals[i] -= c * vals[j] * vals[j]
    ans = ",".join(str(x) for x in vals)
    assert hashlib.sha256(ans.encode()).hexdigest() == obs["answer_sha256"]
    return ans

def solve_mixed_radix(ev):
    obs = ev["observations.json"]
    bases = obs["bases"]
    k = len(bases)
    def to_digits(x):
        d = []
        for b in bases:
            d.append(x % b)
            x //= b
        assert x == 0
        return d
    probe_digits = [(to_digits(x), vec) for x, vec in obs["probes"]]
    # Find mapping out_pos -> in_pos such that vec[out_pos] == d[in_pos] for all probes
    out_to_in = []
    for o in range(k):
        cands = [i for i in range(k) if all(vec[o] == d[i] for d, vec in probe_digits)]
        assert len(cands) == 1, f"Ambiguous mixed radix pos {o}: {cands}"
        out_to_in.append(cands[0])
    assert len(set(out_to_in)) == k
    tgt_digits = [0] * k
    for o, val in enumerate(obs["target"]):
        tgt_digits[out_to_in[o]] = val
    x = 0
    mult = 1
    for i in range(k):
        assert 0 <= tgt_digits[i] < bases[i]
        x += tgt_digits[i] * mult
        mult *= bases[i]
    ans = str(x)
    assert hashlib.sha256(ans.encode()).hexdigest() == obs["answer_sha256"]
    return ans

def solve_subset_transcript(ev, spec):
    obs = ev["observations.json"]
    weights = obs["weights"]
    target_sum = obs["sum"]
    target_check = obs["check"]
    ans_sha = obs["answer_sha256"]
    n = len(weights)
    m_cnt = re.search(r"exactly\s+(\d+)\s+set\s+bits", spec)
    K = int(m_cnt.group(1))
    mid = n // 2

    left = [(0, 0, 0, 0)]
    for i in range(mid):
        wi = weights[i]
        ci = (i + 1) ** 3
        bit = 1 << i
        left.extend([(m | bit, c + 1, ws + wi, cs + ci) for m, c, ws, cs in left if c < K])
    lmap = defaultdict(list)
    for m, c, ws, cs in left:
        lmap[(c, ws, cs)].append(m)

    right = [(0, 0, 0, 0)]
    for i in range(mid, n):
        wi = weights[i]
        ci = (i + 1) ** 3
        bit = 1 << i
        right.extend([(m | bit, c + 1, ws + wi, cs + ci) for m, c, ws, cs in right if c < K])

    for rm, rc, rws, rcs in right:
        key = (K - rc, target_sum - rws, target_check - rcs)
        if key in lmap:
            for lm in lmap[key]:
                full = lm | rm
                idxs = [i for i in range(n) if (full >> i) & 1]
                ans = ",".join(str(i) for i in idxs)
                if hashlib.sha256(ans.encode()).hexdigest() == ans_sha:
                    return ans
    raise RuntimeError("Subset transcript failed")

def solve_case(case):
    raw_ev = {e["name"]: e for e in case["observations"]}
    ev = {e["name"]: e["json"] for e in case["observations"] if "json" in e}
    names = set(raw_ev.keys())
    if names == {"parallel-corpus.json"}:
        return "sable_grammar", solve_sable_grammar(ev)
    if names == {"alignment.json"}:
        return "seq_alignment", solve_seq_alignment(ev)
    if names == {"experiments.json"}:
        return "postfix", solve_postfix(ev)
    if names == {"sensor.json"}:
        return "black_pendulum", solve_black_pendulum(ev)
    if names == {"schedule.json"}:
        return "shared_rig", solve_shared_rig(ev)
    if names == {"job-shop.json"}:
        return "job_shop", solve_job_shop(ev)
    if names == {"tracks.json"}:
        return "trajectory_forge", solve_trajectory_forge(ev)
    if names == {"automaton.json"}:
        return "latent_channel", solve_latent_channel(ev)
    if names == {"observations.json"} and "probes" in ev["observations.json"] and "target" in ev["observations.json"] and len(ev["observations.json"]["probes"][0]) == 4:
        return "state_bus", solve_state_bus(ev)
    if names == {"observations.json"} and "shares" in ev["observations.json"]:
        return "numbered_shares", solve_numbered_shares(ev, case["specification"])
    if names == {"observations.json"} and "operations" in ev["observations.json"] and "terminal" in ev["observations.json"]:
        return "integer_lifts", solve_integer_lifts(ev)
    if names == {"observations.json"} and "bases" in ev["observations.json"]:
        return "mixed_radix", solve_mixed_radix(ev)
    if names == {"observations.json"} and "weights" in ev["observations.json"] and "check" in ev["observations.json"]:
        return "subset_transcript", solve_subset_transcript(ev, case["specification"])
    if names == {"budgets.json"}:
        return "threefold_budget", solve_threefold_budget(ev)
    if names == {"seating.json"}:
        return "seating", solve_seating(ev)
    if names == {"parse.json"}:
        return "weighted_syntax", solve_weighted_syntax(ev)
    if names == {"polygon.json"}:
        return "fracture_plane", solve_fracture_plane(ev)
    # Delegate to sarah_solvers.dispatch
    page_adapter = {
        "description": case["specification"],
        "evidence": case["observations"],
    }
    return sarah_solvers.dispatch(page_adapter)

def main():
    hdr, recs = load_archive()
    domain = hdr["archive-record"]["domain"]
    count = hdr["archive-record"]["count"]
    disp = solve_dispatch(hdr)
    p1 = os.path.join(RECS_DIR, "rec_01.json")
    if not os.path.exists(p1):
        with open(p1, "w") as f:
            f.write(decrypt_rec(domain, 1, recs[1], disp))

    cur = 1
    while os.path.exists(os.path.join(RECS_DIR, f"rec_{cur+1:02d}.json")):
        cur += 1
    print(f"Starting Stage 2 from record {cur}/{count}...")

    while cur < count:
        rec = json.loads(open(os.path.join(RECS_DIR, f"rec_{cur:02d}.json")).read())
        case_answers = []
        unhandled = False
        for ci, case in enumerate(rec["cases"]):
            kind, ans = solve_case(case)
            if ans is None:
                print(f"\n=== UNHANDLED RECORD {cur:02d} CASE {ci}: {case['record']} ===")
                print("Spec:", case["specification"])
                for o in case["observations"]:
                    print(" Obs:", o["name"], list(o.keys()), (f"b64 len={len(o['base64'])}" if "base64" in o else str(o.get("json"))[:1200]))
                unhandled = True
                break
            if isinstance(ans, list):
                ans = ans[0]
            print(f"Rec {cur:02d} case {ci} [{kind}]: {ans[:80]}{'...' if len(ans)>80 else ''}")
            case_answers.append(ans)
        if unhandled:
            return
        prev_str = "\n".join(case_answers)
        nxt_txt = decrypt_rec(domain, cur + 1, recs[cur + 1], prev_str)
        if cur + 1 == count:
            print(f"\n=== TERMINAL RECORD {count} (FINAL FLAG) ===")
            print(nxt_txt)
            return
        with open(os.path.join(RECS_DIR, f"rec_{cur+1:02d}.json"), "w") as f:
            f.write(nxt_txt)
        cur += 1

if __name__ == "__main__":
    main()
