import json, os, sys, subprocess, tempfile, random, time, base64, hashlib, itertools
from collections import Counter
import numpy as np
from harness import load_vcd_cache, load_state, save_state, decrypt_record, parse_fwr3, get_prev, SCRATCH

# ---- Helper: C++ QAP solver for Coupled Placement ----
QAP_CPP = r'''
#include <bits/stdc++.h>
using namespace std;

int N;
long long P[20][20];
bool allowed[20][20];
long long D[20][20];
long long W[20][20];

long long best_cost = (1LL << 60);
int best_assign[20];
int cur_assign[20];
bool used_site[20];
int order[20];
int inv_order[20];

// Precomputed minimal fixed + interaction bounds
// For fast B&B: order instruments by fewest allowed sites, breaking ties by highest interaction weight.
// At depth d, we have assigned order[0..d-1].
// Compute lower bound:
// current cost + sum over unassigned i of min_{unused s, allowed[i][s]} ( P[i][s] + sum_{assigned j} W[i][j] * D[s][assign[j]] + half_unassigned_lb )
// Even simpler: precompute for each (i, s) a lower bound on its interaction with all OTHER instruments, or compute dynamically.
// Actually for unassigned i and unused s, let c(i,s) = P[i][s] + sum_{assigned j} W[i][j]*D[s][assign[j]].
// Plus for each pair of unassigned (i, k), their interaction W[i][k] * min_dist...
// Let's also compute per-site sorted distances to other unused sites for Gilmore-Lawler bound!

long long min_d_nonzero[20];

// For each unassigned i, sorted weights W[i][k] for unassigned k != i
// For each unused s, sorted distances D[s][t] for unused t != s
// Gilmore-Lawler: dot product of sorted W (desc) and sorted D (asc) gives exact lower bound on sum_{k != i} W[i][k]*D[s][assign[k]]!
// Then sum over unassigned i of min_s (c(i,s) + 0.5 * GL(i,s)) -- or even better, linear assignment or just row min!
// Wait: row min (or Hungarian) on c(i,s) + 0.5 * GL(i,s) is valid lower bound!
// To avoid floating point, store 2*cost or floor(sum/2).

long long w_sorted[20][20];
int w_cnt[20];

void dfs(int depth, long long cur_cost) {
    if (cur_cost >= best_cost) return;
    if (depth == N) {
        best_cost = cur_cost;
        for (int i = 0; i < N; i++) best_assign[i] = cur_assign[i];
        return;
    }

    int rem = N - depth;
    // Collect unused sites
    int us[20], nu = 0;
    for (int s = 0; s < N; s++) if (!used_site[s]) us[nu++] = s;

    // For each unused site, compute sorted distances to other unused sites (for GL bound)
    // Only do full GL if rem >= 3
    long long d_sorted[20][20];
    if (rem >= 3) {
        for (int a = 0; a < nu; a++) {
            int s = us[a];
            int k = 0;
            for (int b = 0; b < nu; b++) if (a != b) d_sorted[a][k++] = D[s][us[b]];
            sort(d_sorted[a], d_sorted[a] + k);
        }
    }

    // Compute lower bound: sum over unassigned i of min over unused s of (2*c_lin(i,s) + GL(i,s)) / 2
    // Wait: sum_{i in U} sum_{j in U, j!=i} W[i][j] D[s_i][s_j] = 2 * sum_{i<j in U} W[i][j] D[s_i][s_j].
    // So 2 * total_rem_cost = sum_{i in U} (2 * c_lin(i, s_i) + sum_{j in U, j!=i} W[i][j] D[s_i][s_j]).
    // And for each (i, s_i), sum_{j in U, j!=i} W[i][j] D[s_i][s_j] >= dot(W_desc(i, U), D_asc(s_i, U)).
    long long lb2 = 2 * cur_cost;
    int best_next_idx = -1;
    int best_feas_cnt = 100;
    long long best_row_gap = -1;

    // Also store candidate sites for depth
    int inst_at[20];
    for (int p = depth; p < N; p++) inst_at[p - depth] = order[p];

    // Precompute candidate costs for each unassigned instrument
    long long cand_c[20][20]; // [p-depth][a] = linear inc cost
    long long cand_lb2[20][20];
    bool cand_ok[20][20];

    for (int p = 0; p < rem; p++) {
        int i = inst_at[p];
        long long ws[20];
        int nw = 0;
        if (rem >= 3) {
            for (int q = 0; q < rem; q++) if (p != q) ws[nw++] = W[i][inst_at[q]];
            sort(ws, ws + nw, greater<long long>());
        } else if (rem == 2) {
            ws[0] = W[i][inst_at[1 - p]];
            nw = 1;
        }
        long long min1 = (1LL << 60), min2 = (1LL << 60);
        int feas = 0;
        for (int a = 0; a < nu; a++) {
            int s = us[a];
            if (!allowed[i][s]) {
                cand_ok[p][a] = false;
                continue;
            }
            long long lin = P[i][s];
            for (int d = 0; d < depth; d++) {
                int j = order[d];
                lin += W[i][j] * D[s][cur_assign[j]];
            }
            long long gl = 0;
            if (rem >= 3) {
                for (int k = 0; k < nw; k++) gl += ws[k] * d_sorted[a][k];
            } else if (rem == 2) {
                int other_s = us[1 - a];
                gl = ws[0] * D[s][other_s];
            }
            long long val2 = 2 * lin + gl;
            cand_ok[p][a] = true;
            cand_c[p][a] = lin;
            cand_lb2[p][a] = val2;
            feas++;
            if (val2 < min1) {
                min2 = min1;
                min1 = val2;
            } else if (val2 < min2) {
                min2 = val2;
            }
        }
        if (feas == 0) return;
        lb2 += min1;
        if (lb2 >= 2 * best_cost) return;
        // Branching heuristic: fewest feasible sites, or largest regret (min2 - min1)
        long long gap = (feas == 1) ? (1LL << 50) : (min2 - min1);
        if (feas < best_feas_cnt || (feas == best_feas_cnt && gap > best_row_gap)) {
            best_feas_cnt = feas;
            best_row_gap = gap;
            best_next_idx = p;
        }
    }

    // Column lower bound check (sites must be covered too!)
    // Actually row bound already checked; let's also check col min if needed:
    long long lb2_col = 2 * cur_cost;
    for (int a = 0; a < nu; a++) {
        long long cmin = (1LL << 60);
        for (int p = 0; p < rem; p++) {
            if (cand_ok[p][a] && cand_lb2[p][a] < cmin) cmin = cand_lb2[p][a];
        }
        if (cmin == (1LL << 60)) return;
        lb2_col += cmin;
        if (lb2_col >= 2 * best_cost) return;
    }

    // Swap chosen instrument into order[depth]
    int chosen_p = best_next_idx;
    swap(order[depth], order[depth + chosen_p]);
    int i = order[depth];

    // Sort candidate sites for i by cand_lb2
    pair<long long, int> cands[20];
    int nc = 0;
    for (int a = 0; a < nu; a++) {
        if (cand_ok[chosen_p][a]) {
            cands[nc++] = {cand_lb2[chosen_p][a], a};
        }
    }
    sort(cands, cands + nc);

    for (int c = 0; c < nc; c++) {
        int a = cands[c].second;
        int s = us[a];
        long long inc = cand_c[chosen_p][a];
        if (cur_cost + inc >= best_cost) continue;
        cur_assign[i] = s;
        used_site[s] = true;
        dfs(depth + 1, cur_cost + inc);
        used_site[s] = false;
    }

    // Restore order
    swap(order[depth], order[depth + chosen_p]);
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cin >> N;
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++)
            cin >> D[i][j];
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) {
            long long v;
            cin >> v;
            if (v < 0) {
                allowed[i][j] = false;
                P[i][j] = 0;
            } else {
                allowed[i][j] = true;
                P[i][j] = v;
            }
        }
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++)
            cin >> W[i][j];
    for (int i = 0; i < N; i++) order[i] = i;
    dfs(0, 0);
    cout << best_cost << "\n";
    for (int i = 0; i < N; i++) {
        if (i) cout << ",";
        cout << best_assign[i];
    }
    cout << "\n";
    return 0;
}
'''

QAP_BIN = os.path.join(SCRATCH, "qap_solver")

def ensure_qap_bin():
    if not os.path.exists(QAP_BIN):
        cpp_path = os.path.join(SCRATCH, "qap_solver.cpp")
        with open(cpp_path, "w") as f:
            f.write(QAP_CPP)
        subprocess.run(["g++", "-O3", "-march=native", cpp_path, "-o", QAP_BIN], check=True)

def solve_coupled_placement(spec, data):
    ensure_qap_bin()
    j = data[0]["json"]
    dist = j["distance"]
    plac = j["placement"]
    inter = j["interaction"]
    n = len(plac)
    # Verify distance matches Manhattan distance of sites if sites present
    if "sites" in j:
        sites = j["sites"]
        for a in range(n):
            for b in range(n):
                assert dist[a][b] == abs(sites[a][0]-sites[b][0]) + abs(sites[a][1]-sites[b][1])
    lines = [str(n)]
    for row in dist:
        lines.append(" ".join(str(x) for x in row))
    for row in plac:
        lines.append(" ".join("-1" if x is None else str(x) for x in row))
    for row in inter:
        lines.append(" ".join(str(x) for x in row))
    inp = "\n".join(lines) + "\n"
    res = subprocess.run([QAP_BIN], input=inp, text=True, capture_output=True, check=True)
    out = res.stdout.strip().splitlines()
    cost = int(out[0])
    assign = [int(x) for x in out[1].split(",")]
    # Double check cost
    chk = sum(plac[i][assign[i]] for i in range(n))
    for i in range(n):
        for k in range(i+1, n):
            chk += inter[i][k] * dist[assign[i]][assign[k]]
    assert chk == cost, f"{chk} != {cost}"
    assert len(set(assign)) == n
    return f"{','.join(map(str, assign))}|{cost}"

# ---- Solver: Frozen Recurrence ----
def gauss_mod(A, b, p):
    # Solve A x = b mod p, A is k x k
    k = len(b)
    M = [row[:] + [b[i] % p] for i, row in enumerate(A)]
    for col in range(k):
        piv = None
        for r in range(col, k):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], p - 2, p)
        row_c = M[col]
        for j in range(col, k + 1):
            row_c[j] = (row_c[j] * inv) % p
        for r in range(k):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                row_r = M[r]
                for j in range(col, k + 1):
                    row_r[j] = (row_r[j] - fac * row_c[j]) % p
    return [M[i][k] for i in range(k)]

def solve_frozen_recurrence(spec, data):
    j = data[0]["json"]
    p = j["modulus"]
    k = j["order"]
    traces = j["traces"]
    term_seed = j["terminal_seed"]
    fc = j["forecast_count"]

    def check_coeffs(c):
        # Verify every trace has exact 1 (or <=1) mismatch in post-seed values
        for tr in traces:
            seq = tr[:k]
            mismatches = 0
            for idx in range(k, len(tr)):
                nxt = 0
                for off in range(k):
                    nxt = (nxt + c[off] * seq[-1 - off]) % p
                if nxt != tr[idx]:
                    mismatches += 1
                    if mismatches > 1:
                        return False
                seq.append(nxt)
            if mismatches != 1:
                return False
        return True

    rng = random.Random(42)
    n_tr = len(traces)
    coeffs = None
    # Each trace gives equation: sum_{off=0..k-1} c[off] * tr[k-1-off] = tr[k] (when tr[k] not corrupted)
    for attempt in range(50000):
        idxs = rng.sample(range(n_tr), k)
        A = [[traces[i][k - 1 - off] % p for off in range(k)] for i in idxs]
        b = [traces[i][k] % p for i in idxs]
        c = gauss_mod(A, b, p)
        if c is not None and check_coeffs(c):
            coeffs = c
            break
    assert coeffs is not None, "Failed to find recurrence!"
    seq = list(term_seed)
    out = []
    for _ in range(fc):
        nxt = 0
        for off in range(k):
            nxt = (nxt + coeffs[off] * seq[-1 - off]) % p
        seq.append(nxt)
        out.append(nxt)
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, out))}"

# ---- Solver: Packed Oracle ----
def solve_packed_oracle(spec, data):
    by_name = {f["name"]: f for f in data}
    fix_obj = by_name["assembler-fixtures.json"]["json"]
    fixtures = fix_obj["fixtures"]
    n_faults = fix_obj["faults"]
    traces_obj = by_name["compound-traces.json"]["json"]
    n_regs = traces_obj["registers"]
    traces = traces_obj["traces"]
    prog_bytes = base64.b64decode(by_name["program.bin"]["base64"])
    term_exported = bytes.fromhex(by_name["terminal.json"]["json"]["exported"])

    # 1. Recover field permutation and XOR masks
    best_pack = None
    for perm in itertools.permutations([0, 1, 2]):
        # For each byte pos j in 0..2, compute majority mask
        masks = []
        for j in range(3):
            cnt = Counter(bytes.fromhex(fx["packed"])[j] ^ fx["logical"][perm[j]] for fx in fixtures)
            masks.append(cnt.most_common(1)[0][0])
        bad = 0
        for fx in fixtures:
            pk = bytes.fromhex(fx["packed"])
            lg = fx["logical"]
            if any((pk[j] ^ masks[j]) != lg[perm[j]] for j in range(3)):
                bad += 1
        if bad == n_faults:
            assert best_pack is None, "Multiple packings match!"
            best_pack = (perm, masks)
    assert best_pack is not None, "No packing found!"
    field_perm, masks = best_pack

    def unpack_stream(raw_bytes):
        assert len(raw_bytes) % 3 == 0
        insns = []
        for i in range(0, len(raw_bytes), 3):
            vals = [0, 0, 0]
            for j in range(3):
                vals[field_perm[j]] = raw_bytes[i + j] ^ masks[j]
            insns.append(tuple(vals))
        return insns

    parsed_traces = []
    opcodes_set = set()
    for tr in traces:
        bef = list(bytes.fromhex(tr["before"]))
        insns = unpack_stream(bytes.fromhex(tr["packed_stream"]))
        aft = list(bytes.fromhex(tr["exported_after"]))
        for op, a, b in insns:
            opcodes_set.add(op)
        parsed_traces.append((bef, insns, aft, sorted(aft)))
    prog_insns = unpack_stream(prog_bytes)
    for op, a, b in prog_insns:
        opcodes_set.add(op)

    opcodes = sorted(opcodes_set)
    assert len(opcodes) == 7, f"Expected 7 opcodes, got {opcodes}"
    OP_NAMES = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]

    def exec_vm(regs, insns, op_to_id):
        r = regs[:]
        for op, a, b in insns:
            oid = op_to_id[op]
            if oid == 0: # XOR
                r[a] ^= b
            elif oid == 1: # ADD
                r[a] = (r[a] + b) & 0xff
            elif oid == 2: # ROL
                s = b & 7
                v = r[a]
                r[a] = ((v << s) | (v >> (8 - s))) & 0xff if s else v
            elif oid == 3: # SWAP
                if a >= n_regs or b >= n_regs: return None
                r[a], r[b] = r[b], r[a]
            elif oid == 4: # MIX
                if a >= n_regs or b >= n_regs: return None
                r[a] = (r[a] + r[b]) & 0xff
            elif oid == 5: # MUL
                r[a] = (r[a] * (b | 1)) & 0xff
            elif oid == 6: # XORMIX
                if a >= n_regs or b >= n_regs: return None
                r[a] ^= r[b]
        return r

    def inv_vm(regs, insns, op_to_id):
        r = regs[:]
        for op, a, b in reversed(insns):
            oid = op_to_id[op]
            if oid == 0: # XOR
                r[a] ^= b
            elif oid == 1: # ADD
                r[a] = (r[a] - b) & 0xff
            elif oid == 2: # ROL
                s = b & 7
                v = r[a]
                r[a] = ((v >> s) | (v << (8 - s))) & 0xff if s else v
            elif oid == 3: # SWAP
                r[a], r[b] = r[b], r[a]
            elif oid == 4: # MIX
                assert a != b
                r[a] = (r[a] - r[b]) & 0xff
            elif oid == 5: # MUL
                inv_m = pow(b | 1, -1, 256)
                r[a] = (r[a] * inv_m) & 0xff
            elif oid == 6: # XORMIX
                assert a != b
                r[a] ^= r[b]
        return r

    # Pre-check which opcodes ever have b >= n_regs (cannot be SWAP, MIX, XORMIX!)
    reg_b_ops = {op for op in opcodes}
    for _, insns, _, _ in parsed_traces:
        for op, a, b in insns:
            if b >= n_regs:
                reg_b_ops.discard(op)
    for op, a, b in prog_insns:
        if b >= n_regs:
            reg_b_ops.discard(op)

    candidates = []
    for p in itertools.permutations(range(7)):
        # p[i] = oid for opcodes[i]
        # Quick filter: SWAP(3), MIX(4), XORMIX(6) must be in reg_b_ops
        ok = True
        for i, oid in enumerate(p):
            if oid in (3, 4, 6) and opcodes[i] not in reg_b_ops:
                ok = False
                break
        if not ok:
            continue
        op_to_id = {opcodes[i]: p[i] for i in range(7)}
        # Check multiset equality on all traces
        outs = []
        for bef, insns, aft, aft_sorted in parsed_traces:
            r = exec_vm(bef, insns, op_to_id)
            if r is None or sorted(r) != aft_sorted:
                ok = False
                break
            outs.append((r, aft))
        if not ok:
            continue
        # Check if a consistent export_perm exists: aft[e] == r[export_perm[e]]
        exp_perm = []
        for e in range(n_regs):
            cands = [c for c in range(n_regs) if all(r[c] == aft[e] for r, aft in outs)]
            if len(cands) != 1:
                ok = False
                break
            exp_perm.append(cands[0])
        if ok and len(set(exp_perm)) == n_regs:
            candidates.append((op_to_id, exp_perm))

    assert len(candidates) == 1, f"Expected 1 candidate, got {len(candidates)}"
    op_to_id, exp_perm = candidates[0]

    # Unpermute terminal exported registers to canonical order
    term_canon = [0] * n_regs
    for e, c in enumerate(exp_perm):
        term_canon[c] = term_exported[e]
    init_canon = inv_vm(term_canon, prog_insns, op_to_id)
    # Forward check
    assert exec_vm(init_canon, prog_insns, op_to_id) == term_canon

    init_hex = bytes(init_canon).hex()
    fp_str = ",".join(map(str, field_perm))
    mask_str = ",".join(map(str, masks))
    exp_str = ",".join(map(str, exp_perm))
    op_str = ",".join(f"{op}:{OP_NAMES[op_to_id[op]]}" for op in opcodes)
    return f"{init_hex}|{fp_str}|{mask_str}|{exp_str}|{op_str}"

# ---- Solver: Halfword Machine ----
def solve_halfword_machine(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    program = j["program"]
    terminal = j["terminal"]
    ans_sha = j.get("answer_sha256")
    n_regs = len(terminal)

    opcodes = sorted({op for _, insns, _ in probes for op, _, _ in insns} | {op for op, _, _ in program})
    assert len(opcodes) == 7, f"Expected 7 opcodes, got {opcodes}"

    reg_b_ops = set(opcodes)
    for _, insns, _ in probes:
        for op, a, b in insns:
            if b >= n_regs:
                reg_b_ops.discard(op)
    for op, a, b in program:
        if b >= n_regs:
            reg_b_ops.discard(op)

    def exec_hw(regs, insns, op_to_id):
        r = regs[:]
        for op, a, b in insns:
            oid = op_to_id[op]
            if oid == 0: # XOR
                r[a] ^= b
            elif oid == 1: # ADD
                r[a] = (r[a] + b) & 0xffff
            elif oid == 2: # ROT left b
                s = b & 15
                v = r[a]
                r[a] = ((v << s) | (v >> (16 - s))) & 0xffff if s else v
            elif oid == 3: # SWAP
                if b >= n_regs: return None
                r[a], r[b] = r[b], r[a]
            elif oid == 4: # MIX
                if b >= n_regs: return None
                r[a] = (r[a] + r[b]) & 0xffff
            elif oid == 5: # MUL a by 2*b+1
                r[a] = (r[a] * ((2 * b + 1) & 0xffff)) & 0xffff
            elif oid == 6: # ANDXOR a with (r[b] & 0xfff0)
                if b >= n_regs: return None
                r[a] ^= (r[b] & 0xfff0)
        return r

    def inv_hw(regs, insns, op_to_id):
        r = regs[:]
        for op, a, b in reversed(insns):
            oid = op_to_id[op]
            if oid == 0:
                r[a] ^= b
            elif oid == 1:
                r[a] = (r[a] - b) & 0xffff
            elif oid == 2:
                s = b & 15
                v = r[a]
                r[a] = ((v >> s) | (v << (16 - s))) & 0xffff if s else v
            elif oid == 3:
                r[a], r[b] = r[b], r[a]
            elif oid == 4:
                assert a != b
                r[a] = (r[a] - r[b]) & 0xffff
            elif oid == 5:
                inv_m = pow((2 * b + 1) & 0xffff, -1, 65536)
                r[a] = (r[a] * inv_m) & 0xffff
            elif oid == 6:
                assert a != b
                r[a] ^= (r[b] & 0xfff0)
        return r

    found = []
    for p in itertools.permutations(range(7)):
        ok = True
        for i, oid in enumerate(p):
            if oid in (3, 4, 6) and opcodes[i] not in reg_b_ops:
                ok = False
                break
        if not ok:
            continue
        op_to_id = {opcodes[i]: p[i] for i in range(7)}
        for bef, insns, aft in probes:
            if exec_hw(bef, insns, op_to_id) != aft:
                ok = False
                break
        if ok:
            found.append(op_to_id)
    assert len(found) == 1, f"Found {len(found)} mappings"
    op_to_id = found[0]
    init = inv_hw(terminal, program, op_to_id)
    assert exec_hw(init, program, op_to_id) == terminal
    ans = ",".join(map(str, init))
    if ans_sha:
        h = hashlib.sha256(ans.encode('utf-8')).hexdigest()
        assert h == ans_sha, f"SHA mismatch: {h} != {ans_sha}"
    return ans

# ---- Solver: Predicate Machine ----
def solve_predicate_machine(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    program = j["program"]
    terminal = j["terminal"]
    ans_sha = j.get("answer_sha256")

    opcodes = sorted({op for _, insns, _ in probes for op, _, _, _ in insns} | {op for op, _, _, _ in program})
    assert len(opcodes) == 4, f"Expected 4 opcodes, got {opcodes}"
    mods = [3, 5, 7, 11]

    def exec_pm(regs, insns, op_to_m):
        r = regs[:]
        for op, a, b, c in insns:
            m = op_to_m[op]
            if (r[b] % m) < (r[c] % m):
                r[a] = (r[a] + r[b]) & 0xff
            else:
                r[a] ^= r[c]
        return r

    def inv_pm(regs, insns, op_to_m):
        r = regs[:]
        for op, a, b, c in reversed(insns):
            m = op_to_m[op]
            if (r[b] % m) < (r[c] % m):
                r[a] = (r[a] - r[b]) & 0xff
            else:
                r[a] ^= r[c]
        return r

    found = []
    for p in itertools.permutations(mods):
        op_to_m = {opcodes[i]: p[i] for i in range(4)}
        if all(exec_pm(bef, insns, op_to_m) == aft for bef, insns, aft in probes):
            found.append(op_to_m)
    assert len(found) == 1, f"Found {len(found)} mappings"
    op_to_m = found[0]
    init = inv_pm(terminal, program, op_to_m)
    assert exec_pm(init, program, op_to_m) == terminal
    ans = bytes(init).hex()
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Quadrature Watermark ----
def solve_quadrature_watermark(spec, data):
    j = data[0]["json"]
    bins = j["bins"]
    bs = j["block_samples"]
    alphabet = j["alphabet"]
    pilot = np.array(j["pilot"], dtype=float)
    target = np.array(j["target"], dtype=float)
    ans_sha = j.get("answer_sha256")

    def block_sig(arr):
        spec_mag = np.abs(np.fft.rfft(arr))
        mags = np.array([spec_mag[b] for b in bins])
        return mags / (np.linalg.norm(mags) + 1e-12)

    n_sym = len(alphabet)
    assert len(pilot) == n_sym * bs
    pilot_vecs = np.array([block_sig(pilot[i*bs:(i+1)*bs]) for i in range(n_sym)])

    # Also verify exact bin-set classification if possible, or use cosine similarity
    n_tgt = len(target) // bs
    assert len(target) == n_tgt * bs
    chars = []
    for i in range(n_tgt):
        v = block_sig(target[i*bs:(i+1)*bs])
        sims = pilot_vecs @ v
        best = int(np.argmax(sims))
        chars.append(alphabet[best])
    ans = "".join(chars)
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha, f"SHA mismatch for {ans}"
    return ans

# ---- Solver: Interference Spectrum ----
def solve_interference_spectrum(spec, data):
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import csc_matrix

    j = data[0]["json"]
    edges = j["edges"]
    costs = j["costs"]
    n = len(costs)
    k = len(costs[0])
    nvars = n * k

    # Constraints:
    # 1) sum_c x[v,c] == 1 for each v
    # 2) x[u,c] + x[v,c] <= 1 for each edge (u,v) and each c
    rows, cols, vals = [], [], []
    lb_list, ub_list = [], []
    r = 0
    for v in range(n):
        for c in range(k):
            rows.append(r); cols.append(v * k + c); vals.append(1.0)
        lb_list.append(1.0); ub_list.append(1.0)
        r += 1
    for u, v in edges:
        for c in range(k):
            rows.append(r); cols.append(u * k + c); vals.append(1.0)
            rows.append(r); cols.append(v * k + c); vals.append(1.0)
            lb_list.append(-np.inf); ub_list.append(1.0)
            r += 1

    A_base = csc_matrix((vals, (rows, cols)), shape=(r, nvars))
    c_obj = np.array([costs[v][c] for v in range(n) for c in range(k)], dtype=float)
    integrality = np.ones(nvars, dtype=int)
    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(0, 1),
               constraints=LinearConstraint(A_base, lb_list, ub_list))
    assert res.success, f"MILP failed: {res.message}"
    opt_cost = int(round(res.fun))
    cur_sol = [int(np.argmax(res.x[v*k:(v+1)*k])) for v in range(n)]

    # Lexicographically smallest optimal solution
    # Add constraint: sum costs * x <= opt_cost
    rows.extend([r] * nvars)
    cols.extend(range(nvars))
    vals.extend(c_obj.tolist())
    lb_list.append(-np.inf)
    ub_list.append(float(opt_cost) + 1e-6)
    r += 1
    A_opt = csc_matrix((vals, (rows, cols)), shape=(r, nvars))
    lc_opt = LinearConstraint(A_opt, lb_list, ub_list)

    lb_var = np.zeros(nvars)
    ub_var = np.ones(nvars)
    ans_vec = []
    for v in range(n):
        if cur_sol[v] == 0:
            best_c = 0
        else:
            # Minimize channel index for vertex v
            lex_obj = np.zeros(nvars)
            for c in range(k):
                lex_obj[v * k + c] = float(c)
            res2 = milp(c=lex_obj, integrality=integrality, bounds=Bounds(lb_var, ub_var),
                        constraints=lc_opt)
            assert res2.success
            cur_sol = [int(np.argmax(res2.x[vv*k:(vv+1)*k])) for vv in range(n)]
            best_c = cur_sol[v]
        ans_vec.append(best_c)
        # Fix vertex v to best_c
        for c in range(k):
            lb_var[v * k + c] = 1.0 if c == best_c else 0.0
            ub_var[v * k + c] = 1.0 if c == best_c else 0.0

    # Verify
    chk_cost = sum(costs[v][ans_vec[v]] for v in range(n))
    assert chk_cost == opt_cost
    for u, v in edges:
        assert ans_vec[u] != ans_vec[v]
    return f"{opt_cost}|{''.join(map(str, ans_vec))}"

# ---- Solver: Factory Interlock ----
def solve_factory_interlock(spec, data):
    j = data[0]["json"]
    n_mach = j["machines"]
    jobs = j["jobs"]
    n_jobs = len(jobs)
    job_lens = [len(jb) for jb in jobs]
    total_ops = sum(job_lens)

    # Precompute remaining job duration suffix sums
    rem_job = []
    for jb in jobs:
        s = [0] * (len(jb) + 1)
        for i in range(len(jb) - 1, -1, -1):
            s[i] = s[i + 1] + jb[i][1]
        rem_job.append(s)

    # Precompute per-machine remaining durations per job suffix
    rem_mach_job = []
    for jb in jobs:
        arr = [[0] * n_mach for _ in range(len(jb) + 1)]
        for i in range(len(jb) - 1, -1, -1):
            arr[i] = arr[i + 1][:]
            arr[i][jb[i][0]] += jb[i][1]
        rem_mach_job.append(arr)

    # Initial lower bound
    lb_j = max(rem_job[i][0] for i in range(n_jobs))
    lb_m = max(sum(rem_mach_job[i][0][m] for i in range(n_jobs)) for m in range(n_mach))
    lb = max(lb_j, lb_m)

    # Compute an upper bound with a quick greedy dispatch
    def greedy_ub():
        prog = [0] * n_jobs
        jr = [0] * n_jobs
        mr = [0] * n_mach
        for _ in range(total_ops):
            best = None
            for ji in range(n_jobs):
                if prog[ji] < job_lens[ji]:
                    m, d = jobs[ji][prog[ji]]
                    st = max(jr[ji], mr[m])
                    key = (st + d, -rem_job[ji][prog[ji]])
                    if best is None or key < best[0]:
                        best = (key, ji, m, st + d)
            _, ji, m, end = best
            prog[ji] += 1
            jr[ji] = end
            mr[m] = end
        return max(mr)

    ub = greedy_ub()

    for M in range(lb, ub + 1):
        failed = set()
        seq = []
        prog = [0] * n_jobs
        jr = [0] * n_jobs
        mr = [0] * n_mach
        mach_rem = [sum(rem_mach_job[i][0][m] for i in range(n_jobs)) for m in range(n_mach)]

        def dfs(step):
            if step == total_ops:
                return True
            # Canonical state key: zero out jr for finished jobs, mr for finished machines
            key = (
                tuple(prog),
                tuple(jr[i] if prog[i] < job_lens[i] else 0 for i in range(n_jobs)),
                tuple(mr[m] if mach_rem[m] > 0 else 0 for m in range(n_mach)),
            )
            if key in failed:
                return False
            for ji in range(n_jobs):
                p = prog[ji]
                if p == job_lens[ji]:
                    continue
                m, d = jobs[ji][p]
                old_jr = jr[ji]
                old_mr = mr[m]
                end = (old_jr if old_jr > old_mr else old_mr) + d
                # Quick LB pruning
                if end + rem_job[ji][p + 1] > M:
                    continue
                if end + (mach_rem[m] - d) > M:
                    continue
                prog[ji] = p + 1
                jr[ji] = end
                mr[m] = end
                mach_rem[m] -= d
                seq.append(ji)
                if dfs(step + 1):
                    return True
                seq.pop()
                mach_rem[m] += d
                mr[m] = old_mr
                jr[ji] = old_jr
                prog[ji] = p
            failed.add(key)
            return False

        if dfs(0):
            # Verify simulation
            v_prog = [0] * n_jobs
            v_jr = [0] * n_jobs
            v_mr = [0] * n_mach
            for ji in seq:
                m, d = jobs[ji][v_prog[ji]]
                end = max(v_jr[ji], v_mr[m]) + d
                v_jr[ji] = end
                v_mr[m] = end
                v_prog[ji] += 1
            assert v_prog == job_lens
            assert max(v_mr) == M
            return f"{M}|{','.join(map(str, seq))}"
    raise RuntimeError("No makespan found!")

# ---- Solver: Fragmented Seating ----
def solve_fragmented_seating(spec, data):
    j = data[0]["json"]
    names = j["names"]
    n = len(names)
    idx_of = {name: i for i, name in enumerate(names)}
    constraints = j["constraints"]

    # Group constraints per pair (u, v)
    adj = [[] for _ in range(n)]
    for c in constraints:
        u = idx_of[c["a"]]
        v = idx_of[c["b"]]
        kind = c["kind"]
        val = c["value"]
        assert kind in ("distance", "before", "parity", "gap"), f"Unknown kind {kind}"
        # Store as check(pos_u, pos_v)
        adj[u].append((v, kind, val, False))
        adj[v].append((u, kind, val, True))

    def ok_pair(pu, pv, kind, val, rev):
        if rev:
            pu, pv = pv, pu
        if kind == "distance":
            return abs(pu - pv) == val
        elif kind == "before":
            return pu < pv
        elif kind == "parity":
            return (abs(pu - pv) & 1) == val
        elif kind == "gap":
            return abs(pu - pv) >= val
        raise ValueError(kind)

    # Order variables by degree descending
    var_order = sorted(range(n), key=lambda u: -len(adj[u]))
    pos = [-1] * n
    used = [False] * n
    sols = []

    def dfs(d):
        if d == n:
            sols.append(pos[:])
            return
        u = var_order[d]
        for s in range(n):
            if used[s]:
                continue
            good = True
            for v, kind, val, rev in adj[u]:
                if pos[v] != -1:
                    if not ok_pair(s, pos[v], kind, val, rev):
                        good = False
                        break
            if not good:
                continue
            pos[u] = s
            used[s] = True
            dfs(d + 1)
            used[s] = False
            pos[u] = -1

    dfs(0)
    assert len(sols) == 1, f"Expected 1 seating, got {len(sols)}"
    p = sols[0]
    by_slot = [None] * n
    for i, s in enumerate(p):
        by_slot[s] = names[i]
    return ",".join(by_slot)

# ---- Solver: Eight-Lane Stegogram ----
def solve_eight_lane_stegogram(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    channel = j["channel"]
    ans_sha = j.get("answer_sha256")

    # Recover bit permutation + XOR mask: phys_bit pb <- log_bit lb ^ pol
    mapping = {}
    for pb in range(8):
        best = None
        for lb in range(8):
            for pol in (0, 1):
                mm = sum(1 for lg, ph in probes if ((ph >> pb) & 1) != (((lg >> lb) & 1) ^ pol))
                if best is None or mm < best[0]:
                    best = (mm, lb, pol)
        mapping[pb] = best
    assert len(set(v[1] for v in mapping.values())) == 8, "Not a bijection!"

    def decode_byte(ph):
        lg = 0
        for pb, (_, lb, pol) in mapping.items():
            bit = ((ph >> pb) & 1) ^ pol
            lg |= (bit << lb)
        return lg

    logical = [decode_byte(b) for b in channel]

    # Decode Hamming(7,4) on low 7 bits (positions 1..7 = bit 0..6), data at 3,5,6,7 (bits 2,4,5,6)
    def decode_hamming(words, odd_parity=False, lsb_first_data=False, lsb_nibble_first=False):
        nibbles = []
        for w in words:
            b = [(w >> i) & 1 for i in range(7)] # b[0]=pos1 .. b[6]=pos7
            s1 = b[0] ^ b[2] ^ b[4] ^ b[6] ^ (1 if odd_parity else 0)
            s2 = b[1] ^ b[2] ^ b[5] ^ b[6] ^ (1 if odd_parity else 0)
            s4 = b[3] ^ b[4] ^ b[5] ^ b[6] ^ (1 if odd_parity else 0)
            syn = s1 | (s2 << 1) | (s4 << 2)
            if syn:
                b[syn - 1] ^= 1
            if not lsb_first_data:
                nib = (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]
            else:
                nib = b[2] | (b[4] << 1) | (b[5] << 2) | (b[6] << 3)
            nibbles.append(nib)
        out = bytearray()
        for i in range(0, len(nibbles), 2):
            if not lsb_nibble_first:
                out.append((nibbles[i] << 4) | nibbles[i + 1])
            else:
                out.append(nibbles[i] | (nibbles[i + 1] << 4))
        return bytes(out)

    # Try standard convention first, fall back to variants checking answer_sha256 / printable ASCII
    for odd in (False, True):
        for lsb_d in (False, True):
            for lsb_n in (False, True):
                raw = decode_hamming(logical, odd, lsb_d, lsb_n)
                try:
                    txt = raw.decode('ascii')
                except UnicodeDecodeError:
                    continue
                if ans_sha:
                    if hashlib.sha256(txt.encode('utf-8')).hexdigest() == ans_sha:
                        return txt
                elif all(32 <= c < 127 for c in raw):
                    return txt
    raise RuntimeError("Failed to decode Eight-Lane Stegogram!")

# ---- Solver: Postfix Scriptorium ----
def solve_postfix_scriptorium(spec, data):
    import zlib
    j = data[0]["json"]
    ops = j["operators"]
    faults = j["faults"]
    calib = j["calibration"]
    prog = j["program"]
    expected_crc = j.get("crc32")

    OP_NAMES = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]
    assert len(ops) == 6

    def eval_expr(expr, op_to_id):
        st = []
        for tok in expr:
            if isinstance(tok, int):
                st.append(tok & 0xff)
            else:
                b = st.pop()
                a = st.pop()
                oid = op_to_id[tok]
                if oid == 0: # ADD
                    r = (a + b) & 0xff
                elif oid == 1: # SUB
                    r = (a - b) & 0xff
                elif oid == 2: # MUL
                    r = (a * b) & 0xff
                elif oid == 3: # XOR
                    r = a ^ b
                elif oid == 4: # ROL
                    s = b & 7
                    r = ((a << s) | (a >> (8 - s))) & 0xff if s else a
                elif oid == 5: # MIX
                    r = (3 * a + 5 * b) & 0xff
                st.append(r)
        assert len(st) == 1
        return st[0]

    found = []
    for p in itertools.permutations(range(6)):
        op_to_id = {ops[i]: p[i] for i in range(6)}
        bad = 0
        for item in calib:
            if eval_expr(item["expression"], op_to_id) != item["result"]:
                bad += 1
                if bad > faults:
                    break
        if bad == faults:
            found.append(op_to_id)
    assert len(found) == 1, f"Expected 1 op map, got {len(found)}"
    op_to_id = found[0]
    msg_bytes = bytes(eval_expr(e, op_to_id) for e in prog)
    if expected_crc is not None:
        assert (zlib.crc32(msg_bytes) & 0xffffffff) == expected_crc, "CRC32 mismatch!"
    msg = msg_bytes.decode('ascii')
    pairs = ",".join(f"{tag}:{OP_NAMES[op_to_id[tag]]}" for tag in sorted(ops))
    return f"{msg}|{pairs}"

# ---- Solver: Rational Refraction ----
def poly_gcd_mod(a, b, p):
    def trim(v):
        while len(v) > 1 and v[-1] % p == 0:
            v.pop()
        return [x % p for x in v]
    a = trim(a[:])
    b = trim(b[:])
    while len(b) > 1 or b[0] != 0:
        # polynomial remainder a % b
        inv_lc = pow(b[-1], p - 2, p)
        while len(a) >= len(b) and (len(a) > 1 or a[0] != 0):
            fac = (a[-1] * inv_lc) % p
            shift = len(a) - len(b)
            for i in range(len(b)):
                a[shift + i] = (a[shift + i] - fac * b[i]) % p
            a = trim(a)
        a, b = b, a
    # normalize monic
    if a[-1] != 0:
        inv_lc = pow(a[-1], p - 2, p)
        a = [(x * inv_lc) % p for x in a]
    return a

def poly_div_mod(a, b, p):
    a = [x % p for x in a]
    while len(a) > 1 and a[-1] == 0: a.pop()
    b = [x % p for x in b]
    while len(b) > 1 and b[-1] == 0: b.pop()
    inv_lc = pow(b[-1], p - 2, p)
    q = [0] * max(1, len(a) - len(b) + 1)
    while len(a) >= len(b) and (len(a) > 1 or a[0] != 0):
        fac = (a[-1] * inv_lc) % p
        shift = len(a) - len(b)
        q[shift] = fac
        for i in range(len(b)):
            a[shift + i] = (a[shift + i] - fac * b[i]) % p
        while len(a) > 1 and a[-1] == 0: a.pop()
    assert len(a) == 1 and a[0] == 0, f"Nonzero remainder {a}"
    while len(q) > 1 and q[-1] == 0: q.pop()
    return q

def solve_rational_refraction(spec, data):
    j = data[0]["json"]
    p = j["prime"]
    dp = j["numerator_degree"]
    dq = j["denominator_degree"]
    faults = j["faults"]
    rows = j["rows"]

    def eval_poly(coeffs, x):
        val = 0
        for c in reversed(coeffs):
            val = (val * x + c) % p
        return val

    def check_pq(P, Q):
        if len(P) != dp + 1 or P[-1] == 0:
            return None
        if len(Q) != dq + 1 or Q[-1] != 1:
            return None
        bad_x = []
        for x, y in rows:
            qv = eval_poly(Q, x)
            if qv == 0:
                return None
            pv = eval_poly(P, x)
            if (pv * pow(qv, p - 2, p)) % p != y:
                bad_x.append(x)
                if len(bad_x) > faults:
                    return None
        if len(bad_x) == faults:
            return sorted(bad_x)
        return None

    # Method 1: Berlekamp-Welch linear system if len(rows) >= dp + dq + 2*faults + 1
    deg_A = dp + faults
    deg_B = dq + faults
    n_unk = (deg_A + 1) + deg_B # B is monic of degree deg_B
    res = None
    if len(rows) >= n_unk:
        # Build n_unk x n_unk system from first n_unk rows (or find full rank subset)
        # Actually use all rows via Gaussian elimination to get unique solution
        # Wait: A(x) - y * B_low(x) = y * x^{deg_B}
        # Let's run Gauss elimination on all rows!
        M = []
        for x, y in rows:
            row = []
            xp = 1
            for k in range(deg_A + 1):
                row.append(xp)
                xp = (xp * x) % p
            xp = 1
            for k in range(deg_B):
                row.append((-y * xp) % p)
                xp = (xp * x) % p
            rhs = (y * xp) % p
            row.append(rhs)
            M.append(row)
        # RREF
        nrows = len(M)
        piv_row = 0
        piv_cols = []
        for col in range(n_unk):
            found_r = None
            for r in range(piv_row, nrows):
                if M[r][col] != 0:
                    found_r = r
                    break
            if found_r is None:
                continue
            M[piv_row], M[found_r] = M[found_r], M[piv_row]
            inv = pow(M[piv_row][col], p - 2, p)
            rp = M[piv_row]
            for c in range(col, n_unk + 1):
                rp[c] = (rp[c] * inv) % p
            for r in range(nrows):
                if r != piv_row and M[r][col] != 0:
                    fac = M[r][col]
                    rr = M[r]
                    for c in range(col, n_unk + 1):
                        rr[c] = (rr[c] - fac * rp[c]) % p
            piv_cols.append(col)
            piv_row += 1
        if len(piv_cols) == n_unk:
            sol = [M[i][n_unk] for i in range(n_unk)]
            A = sol[:deg_A + 1]
            B = sol[deg_A + 1:] + [1]
            g = poly_gcd_mod(A, B, p)
            P = poly_div_mod(A, g, p)
            Q = poly_div_mod(B, g, p)
            # Pad or check monic
            if Q[-1] != 1:
                inv_q = pow(Q[-1], p - 2, p)
                P = [(c * inv_q) % p for c in P]
                Q = [(c * inv_q) % p for c in Q]
            bad_x = check_pq(P, Q)
            if bad_x is not None:
                res = (P, Q, bad_x)

    # Method 2: RANSAC fallback
    if res is None:
        rng = random.Random(123)
        k_unk = (dp + 1) + dq
        for _ in range(50000):
            sample = rng.sample(rows, k_unk)
            A_mat = []
            b_vec = []
            for x, y in sample:
                r = []
                xp = 1
                for _k in range(dp + 1):
                    r.append(xp)
                    xp = (xp * x) % p
                xp = 1
                for _k in range(dq):
                    r.append((-y * xp) % p)
                    xp = (xp * x) % p
                A_mat.append(r)
                b_vec.append((y * xp) % p)
            sol = gauss_mod(A_mat, b_vec, p)
            if sol is not None:
                P = sol[:dp + 1]
                Q = sol[dp + 1:] + [1]
                bad_x = check_pq(P, Q)
                if bad_x is not None:
                    res = (P, Q, bad_x)
                    break

    assert res is not None, "Failed to solve Rational Refraction!"
    P, Q, bad_x = res
    return f"{','.join(map(str, P))}|{','.join(map(str, Q))}|{','.join(map(str, bad_x))}"

# ---- Solver: Split Codeword ----
def solve_split_codeword(spec, data):
    j = data[0]["json"]
    p = j["p"]
    obs = j["observations"]
    ans_sha = j.get("answer_sha256")

    # Parse degree if stated in spec, default 9
    deg = 9
    words_num = {"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12}
    for w, n in words_num.items():
        if f"degree-{w}" in spec.lower() or f"degree {w}" in spec.lower():
            deg = n
            break

    def eval_monic(coeffs, x):
        # coeffs = [c0, c1, ..., c_{deg-1}], plus x^deg
        v = 1
        for c in reversed(coeffs):
            v = (v * x + c) % p
        return v

    # RANSAC: sample deg points, solve for monic polynomial, find roots, check sha256 or min mismatches
    rng = random.Random(77)
    best = None # (mismatches, roots)
    for attempt in range(50000):
        samp = rng.sample(obs, deg)
        A = []
        b = []
        for x, y in samp:
            row = []
            xp = 1
            for _ in range(deg):
                row.append(xp)
                xp = (xp * x) % p
            A.append(row)
            b.append((y - xp) % p)
        sol = gauss_mod(A, b, p)
        if sol is None:
            continue
        mm = 0
        for x, y in obs:
            if eval_monic(sol, x) != y:
                mm += 1
                if best is not None and mm >= best[0]:
                    break
        if mm <= 10:
            roots = [x for x in range(p) if eval_monic(sol, x) == 0]
            if len(roots) == deg:
                ans = ",".join(map(str, roots))
                if ans_sha:
                    if hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha:
                        return ans
                else:
                    if best is None or mm < best[0]:
                        best = (mm, ans)
                        if mm <= 5:
                            return ans
    if best is not None:
        return best[1]
    raise RuntimeError("Failed to solve Split Codeword!")

# ---- Solver: Projective Alphabet ----
def solve_projective_alphabet(spec, data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")

    def eval_mobius(a, b, c, d, x):
        if x == p:
            if c % p == 0:
                return p
            return (a * pow(c, p - 2, p)) % p
        num = (a * x + b) % p
        den = (c * x + d) % p
        if den == 0:
            return p
        return (num * pow(den, p - 2, p)) % p

    def inv_mobius(a, b, c, d, y):
        # y = (ax+b)/(cx+d) => x = (dy - b)/(-cy + a)
        return eval_mobius(d, (-b) % p, (-c) % p, a, y)

    finite_probes = [(x, y) for x, y in probes if x != p and y != p]
    rng = random.Random(99)
    best = None # (mm, (a,b,c,d))
    for _ in range(20000):
        samp = rng.sample(finite_probes, 3)
        # Solve 3x4 homogeneous: a*x + b - c*x*y - d*y = 0
        # First try c = 1: a*x + b - d*y = x*y
        A = [[x, 1, (-y) % p] for x, y in samp]
        rhs = [(x * y) % p for x, y in samp]
        sol = gauss_mod(A, rhs, p)
        cands = []
        if sol is not None:
            a, b, d = sol
            c = 1
            if (a * d - b * c) % p != 0:
                cands.append((a, b, c, d))
        # Also try c = 0, d = 1: a*x + b = y (just first 2 points)
        if (samp[0][0] - samp[1][0]) % p != 0:
            a = ((samp[0][1] - samp[1][1]) * pow((samp[0][0] - samp[1][0]) % p, p - 2, p)) % p
            b = (samp[0][1] - a * samp[0][0]) % p
            if a != 0:
                cands.append((a, b, 0, 1))
        for a, b, c, d in cands:
            mm = sum(1 for x, y in probes if eval_mobius(a, b, c, d, x) != y)
            if best is None or mm < best[0]:
                best = (mm, (a, b, c, d))
            if mm <= 12:
                # Test both forward and inverse on target
                for fn in (inv_mobius, eval_mobius):
                    vals = [fn(a, b, c, d, t) for t in target]
                    if all(0 <= v < 128 for v in vals):
                        txt = bytes(vals).decode('ascii')
                        if ans_sha:
                            if hashlib.sha256(txt.encode('utf-8')).hexdigest() == ans_sha:
                                return txt
                        elif all(32 <= v < 127 for v in vals):
                            return txt
    raise RuntimeError(f"Failed Projective Alphabet! best={best}")

# ---- Solver: Fractional Press ----
def solve_fractional_press(spec, data):
    import math, zlib
    j = data[0]["json"]
    alphabet = j["alphabet"]
    weights = j["weights"]
    length = j["length"]
    tag_hex = j["tag_hex"]
    den_pow = j["denominator_power"]
    expected_crc = j.get("crc32")

    W = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)

    num = int(tag_hex, 16)
    den = 1 << den_pow
    out = []
    for _ in range(length):
        # Find i with cum[i]*den <= num*W < cum[i+1]*den
        val = num * W
        # binary search
        lo, hi = 0, len(weights) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if cum[mid] * den <= val:
                lo = mid
            else:
                hi = mid - 1
        idx = lo
        assert cum[idx] * den <= val < cum[idx + 1] * den
        out.append(alphabet[idx])
        num = val - cum[idx] * den
        den = den * weights[idx]
        g = math.gcd(num, den)
        if g > 1:
            num //= g
            den //= g
    msg = "".join(out)
    if expected_crc is not None:
        assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == expected_crc, "CRC32 mismatch!"
    return msg

# ---- Solver: Threefold Budget ----
def solve_threefold_budget(spec, data):
    from scipy.optimize import milp, LinearConstraint, Bounds
    j = data[0]["json"]
    items = sorted(j["items"], key=lambda it: it["id"])
    budgets = j["budgets"]
    n = len(items)
    d = len(budgets)

    # All benefits must be positive for prefix-free property
    assert all(it["value"] > 0 for it in items)

    A = np.array([[it["costs"][dim] for it in items] for dim in range(d)], dtype=float)
    c_obj = np.array([-it["value"] for it in items], dtype=float)
    integrality = np.ones(n, dtype=int)
    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(0, 1),
               constraints=LinearConstraint(A, -np.inf, np.array(budgets, dtype=float)))
    assert res.success, f"MILP failed: {res.message}"
    opt_val = int(round(-res.fun))
    cur_x = [int(round(v)) for v in res.x]

    # Lexicographically smallest sorted selected-ID list:
    # Since values > 0, no optimal set is a proper prefix of another,
    # so lexicographically smallest ID list <=> lexicographically largest binary vector x[0..n-1].
    A2 = np.vstack([A, np.array([[it["value"] for it in items]], dtype=float)])
    lb_c = np.array([-np.inf] * d + [float(opt_val) - 1e-6])
    ub_c = np.array([float(b) for b in budgets] + [np.inf])
    lc2 = LinearConstraint(A2, lb_c, ub_c)

    lb_v = np.zeros(n)
    ub_v = np.ones(n)
    zeros_obj = np.zeros(n)
    chosen = []
    for i in range(n):
        if cur_x[i] == 1:
            lb_v[i] = 1.0
            chosen.append(items[i]["id"])
        else:
            # Test if x[i] == 1 is feasible
            lb_v[i] = 1.0
            res_test = milp(c=zeros_obj, integrality=integrality, bounds=Bounds(lb_v, ub_v),
                            constraints=lc2)
            if res_test.success:
                cur_x = [int(round(v)) for v in res_test.x]
                chosen.append(items[i]["id"])
            else:
                lb_v[i] = 0.0
                ub_v[i] = 0.0

    # Verify
    sel = [it for it in items if it["id"] in set(chosen)]
    assert sum(it["value"] for it in sel) == opt_val
    for dim in range(d):
        assert sum(it["costs"][dim] for it in sel) <= budgets[dim]
    return f"{opt_val}|{','.join(chosen)}"

# ---- Solver: Mosaic of Salt: Damaged Tesserae ----
def parse_ppm_p6(raw):
    # Parse P6 binary PPM
    idx = 0
    tokens = []
    n = len(raw)
    while len(tokens) < 4:
        while idx < n and raw[idx] in b' \t\r\n':
            idx += 1
        if raw[idx:idx+1] == b'#':
            while idx < n and raw[idx] != 10:
                idx += 1
            continue
        start = idx
        while idx < n and raw[idx] not in b' \t\r\n#':
            idx += 1
        tokens.append(raw[start:idx].decode('ascii'))
    assert tokens[0] == 'P6', f"Unsupported PPM: {tokens[0]}"
    w, h, maxv = int(tokens[1]), int(tokens[2]), int(tokens[3])
    assert maxv == 255
    # Skip single whitespace byte after maxval
    idx += 1
    pix = np.frombuffer(raw[idx:idx + w * h * 3], dtype=np.uint8).reshape((h, w, 3))
    return pix

def solve_mosaic_of_salt(spec, data):
    by_name = {f["name"]: f for f in data}
    card = by_name["mural-card.json"]["json"]
    S = card["size"]
    anchor = card["anchor"]
    thresh = card["threshold"]

    tile_ids = []
    tile_edges = [] # [t][dir] -> shape (22, 3) int32, dir 0=T,1=R,2=B,3=L clockwise
    tile_dark = []  # [t][dir] -> bool

    for f in data:
        name = f["name"]
        if name.endswith(".ppm"):
            tid = os.path.splitext(os.path.basename(name))[0]
            raw = base64.b64decode(f["base64"])
            img = parse_ppm_p6(raw).astype(np.int32)
            H, W, _ = img.shape
            assert H == W
            e_top = img[0, 1:W-1, :]          # L->R
            e_right = img[1:H-1, W-1, :]      # T->B
            e_bot = img[H-1, W-2:0:-1, :]     # R->L
            e_left = img[H-2:0:-1, 0, :]      # B->T
            edges = [e_top, e_right, e_bot, e_left]
            dark = [bool(np.all(e <= 6)) for e in edges]
            tile_ids.append(tid)
            tile_edges.append(edges)
            tile_dark.append(dark)

    N = len(tile_ids)
    assert N == S * S
    anchor_idx = tile_ids.index(anchor)

    # Precompute oriented edge lookup:
    # For tile t rotated clockwise k times (0..3), edge in direction d is tile_edges[t][(d - k) % 4]
    # Precompute pairwise compatibility between raw edges (t1, d1) and (t2, d2):
    # compatible iff neither is dark AND sum(|e1 - e2[::-1]|) <= thresh
    # Vectorized over all 4*N non-dark edges!
    all_e = np.array([tile_edges[t][d] for t in range(N) for d in range(4)], dtype=np.int32) # (4N, 22, 3)
    all_e_rev = all_e[:, ::-1, :]
    all_dark = np.array([tile_dark[t][d] for t in range(N) for d in range(4)], dtype=bool)
    # Compute distance matrix (4N, 4N)
    # Chunked to save RAM
    M = 4 * N
    compat = np.zeros((M, M), dtype=bool)
    for i in range(M):
        if all_dark[i]:
            continue
        diffs = np.abs(all_e_rev - all_e[i]).sum(axis=(1, 2))
        compat[i] = (diffs <= thresh) & (~all_dark)

    # For each cell (r, c), determine required dark mask: (top_dark, right_dark, bot_dark, left_dark)
    # Build candidate oriented placements (t, k) for each cell type (9 types, or per cell)
    # oriented state id = t * 4 + k
    def orient_dark(t, k, d):
        return tile_dark[t][(d - k) % 4]

    # Map each cell (r, c) to list of valid (t, k) matching its boundary dark signature
    cell_cands = [[[] for _ in range(S)] for _ in range(S)]
    for r in range(S):
        for c in range(S):
            req = (r == 0, c == S - 1, r == S - 1, c == 0)
            for t in range(N):
                if r == 0 and c == 0 and t != anchor_idx:
                    continue
                if (r != 0 or c != 0) and t == anchor_idx:
                    continue
                for k in range(4):
                    sig = tuple(orient_dark(t, k, d) for d in range(4))
                    if sig == req:
                        cell_cands[r][c].append((t, k))

    # Precompute oriented adjacency:
    # right_ok[(t1, k1)] = set of (t2, k2) that can sit to the RIGHT of (t1, k1)
    # i.e. edge (t1, (1 - k1)%4) compat with edge (t2, (3 - k2)%4)
    # down_ok[(t1, k1)] = set of (t2, k2) that can sit BELOW (t1, k1)
    # i.e. edge (t1, (2 - k1)%4) compat with edge (t2, (0 - k2)%4)
    right_compat = {}
    down_compat = {}
    for t1 in range(N):
        for k1 in range(4):
            e_r = t1 * 4 + ((1 - k1) % 4)
            e_b = t1 * 4 + ((2 - k1) % 4)
            rc = set()
            dc = set()
            if not all_dark[e_r]:
                for t2 in range(N):
                    if t2 == t1: continue
                    for k2 in range(4):
                        e_l = t2 * 4 + ((3 - k2) % 4)
                        if compat[e_r, e_l]:
                            rc.add((t2, k2))
            if not all_dark[e_b]:
                for t2 in range(N):
                    if t2 == t1: continue
                    for k2 in range(4):
                        e_t = t2 * 4 + ((0 - k2) % 4)
                        if compat[e_b, e_t]:
                            dc.add((t2, k2))
            right_compat[(t1, k1)] = rc
            down_compat[(t1, k1)] = dc

    # Filter cell_cands using arc consistency? Or just backtrack in row-major order!
    # Row-major order checks left and top neighbors immediately!
    # Let's pre-intersect per cell type with right_compat / down_compat for speed.
    grid = [[None] * S for _ in range(S)]
    used = [False] * N
    sols = []

    # Diagonal order or row-major order; let's check row-major first (at every interior cell both top and left are known!)
    # Even better: pre-filter cell_cands[r][c] as sets
    cell_sets = [[set(cell_cands[r][c]) for c in range(S)] for r in range(S)]

    # Quick iterative arc-consistency pruning (AC-3) on the grid!
    changed = True
    while changed:
        changed = False
        for r in range(S):
            for c in range(S):
                keep = set()
                for st in cell_sets[r][c]:
                    ok = True
                    if c + 1 < S:
                        if not (right_compat[st] & cell_sets[r][c + 1]):
                            ok = False
                    if ok and r + 1 < S:
                        if not (down_compat[st] & cell_sets[r + 1][c]):
                            ok = False
                    if ok and c > 0:
                        if not any(st in right_compat[p] for p in cell_sets[r][c - 1]):
                            ok = False
                    if ok and r > 0:
                        if not any(st in down_compat[p] for p in cell_sets[r - 1][c]):
                            ok = False
                    if ok:
                        keep.add(st)
                if len(keep) < len(cell_sets[r][c]):
                    cell_sets[r][c] = keep
                    changed = True

    def dfs(pos):
        if pos == N:
            sols.append([row[:] for row in grid])
            return
        r, c = divmod(pos, S)
        cands = cell_sets[r][c]
        if c > 0:
            cands = cands & right_compat[grid[r][c - 1]]
        if r > 0:
            cands = cands & down_compat[grid[r - 1][c]]
        for t, k in cands:
            if used[t]:
                continue
            used[t] = True
            grid[r][c] = (t, k)
            dfs(pos + 1)
            used[t] = False
            if len(sols) > 1:
                return

    dfs(0)
    assert len(sols) == 1, f"Expected 1 mosaic solution, got {len(sols)}"
    sol = sols[0]
    entries = []
    for r in range(S):
        for c in range(S):
            t, k = sol[r][c]
            entries.append(f"{tile_ids[t]}:{k}")
    return ",".join(entries)

# ---- Solver: Last Logbook: Anonymous Media ----
def solve_last_logbook(spec, data):
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    amber_frags = by_name["amber.json"]["json"]["fragments"]
    obsidian_frags = by_name["obsidian.json"]["json"]["fragments"]
    hdr_obj = by_name["headers.json"]["json"]
    headers = hdr_obj["headers"]
    terminal = hdr_obj["terminal"]
    genesis = hdr_obj["genesis"]
    cal = hdr_obj["clock_calibration"]
    n_records = hdr_obj["records"]

    # Determine clock offset per medium: corrected = raw + offset == trusted
    offsets = {}
    for med in ("amber", "obsidian"):
        diffs = Counter(c["trusted"] - c["raw"] for c in cal if c["medium"] == med)
        best_diff, cnt = diffs.most_common(1)[0]
        assert cnt >= 10, f"Ambiguous clock offset for {med}: {diffs}"
        offsets[med] = best_diff

    # Index fragments by corrected time
    amber_by_t = defaultdict(list)
    for fr in amber_frags:
        amber_by_t[fr["raw_time"] + offsets["amber"]].append(fr["fragment"])
    obs_by_t = defaultdict(list)
    for fr in obsidian_frags:
        obs_by_t[fr["raw_time"] + offsets["obsidian"]].append(fr["fragment"])

    def find_payload(h):
        t0 = h["time"]
        a_list = []
        o_list = []
        for dt in range(-2, 3):
            a_list.extend(amber_by_t.get(t0 + dt, ()))
            o_list.extend(obs_by_t.get(t0 + dt, ()))
        prefix = f"{h['id']}|{h['sequence']}|{h['time']}|"
        suffix = f"|{h['parent']}"
        target_d = h["digest"]
        matches = []
        for af in a_list:
            for of in o_list:
                pl = af + of
                if hashlib.sha256((prefix + pl + suffix).encode('utf-8')).hexdigest() == target_d:
                    matches.append(pl)
        return matches

    seen_hdr = set()
    by_digest = defaultdict(list)
    for h in headers:
        hk = (h["id"], h["sequence"], h["time"], h["parent"], h["digest"])
        if hk not in seen_hdr:
            seen_hdr.add(hk)
            by_digest[h["digest"]].append(h)

    # Trace backwards from terminal to genesis with consecutive sequences n_records-1 down to 0
    chains = []
    def trace(cur_digest, exp_seq, acc):
        for h in by_digest.get(cur_digest, ()):
            if h["sequence"] != exp_seq:
                continue
            pls = find_payload(h)
            if not pls:
                continue
            for pl in pls:
                if exp_seq == 0:
                    if h["parent"] == genesis:
                        chains.append(list(reversed(acc + [(h, pl)])))
                else:
                    trace(h["parent"], exp_seq - 1, acc + [(h, pl)])

    trace(terminal, n_records - 1, [])
    assert len(chains) == 1, f"Expected 1 logbook chain, got {len(chains)}"
    chain = chains[0]
    ids = [h["id"] for h, _ in chain]
    full_payload = "".join(pl for _, pl in chain)
    pl_sha = hashlib.sha256(full_payload.encode('utf-8')).hexdigest()
    return f"{','.join(ids)}|{pl_sha}"

# ---- Solver: Textile Codec ----
def bwt_inverse_all_candidates(L_bytes, expected_crc):
    import zlib
    N = len(L_bytes)
    if N == 0:
        return []
    # Build LF mapping
    counts = [0] * 256
    for b in L_bytes:
        counts[b] += 1
    starts = [0] * 256
    acc = 0
    for c in range(256):
        starts[c] = acc
        acc += counts[c]
    occ = [0] * 256
    LF = [0] * N
    for i, b in enumerate(L_bytes):
        LF[i] = starts[b] + occ[b]
        occ[b] += 1

    # Walk LF for each candidate primary row
    hits = set()
    for row in range(N):
        out = bytearray(N)
        p = row
        for idx in range(N - 1, -1, -1):
            out[idx] = L_bytes[p]
            p = LF[p]
        if p != row:
            continue
        pt = bytes(out)
        if (zlib.crc32(pt) & 0xffffffff) == expected_crc:
            hits.add(pt)
    return list(hits)

def solve_textile_codec(spec, data):
    import struct
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    card = by_name["archive-card.json"]["json"]
    n_parts = card["parts"]
    term_crc = card["terminal_crc32"]
    arch_sha = card["archive_sha256"]

    cal = by_name["codec-calibration.json"]["json"]
    poss = cal["possible_characters"]
    mtf_init = [None] * len(poss)
    for w in cal["witnesses"]:
        idx = w["index"]
        val, cnt = Counter(w["observations"]).most_common(1)[0]
        assert cnt >= 3
        mtf_init[idx] = val
    assert all(v is not None for v in mtf_init) and sorted(mtf_init) == sorted(poss)

    # Decode all weave files
    chunks_by_idx = defaultdict(list) # idx -> list of (crc, prev_low, msg_str)
    seen_chunks = set()
    for f in data:
        if not f["name"].endswith(".dat"):
            continue
        raw = base64.b64decode(f["base64"])
        if len(raw) < 7:
            continue
        crc, usize, prev_low = struct.unpack(">IHB", raw[:7])
        stream = raw[7:]
        if len(stream) % 2 != 0:
            continue
        # Decode runs
        mtf_stream = []
        valid = True
        for i in range(0, len(stream), 2):
            cnt, idx = stream[i], stream[i + 1]
            if cnt == 0 or idx >= len(mtf_init):
                valid = False
                break
            mtf_stream.extend([idx] * cnt)
            if len(mtf_stream) > usize:
                valid = False
                break
        if not valid or len(mtf_stream) != usize:
            continue
        # Inverse MTF
        table = mtf_init[:]
        L_bytes = bytearray()
        for idx in mtf_stream:
            sym = table.pop(idx)
            L_bytes.append(sym)
            table.insert(0, sym)
        # Inverse cyclic BWT
        for pt in bwt_inverse_all_candidates(bytes(L_bytes), crc):
            try:
                s = pt.decode('ascii')
            except UnicodeDecodeError:
                continue
            if len(s) >= 3 and s[2] == '|' and s[:2].isdigit():
                cidx = int(s[:2])
                msg_part = s[3:]
                key = (cidx, crc, prev_low, msg_part)
                if key not in seen_chunks:
                    seen_chunks.add(key)
                    chunks_by_idx[cidx].append((crc, prev_low, msg_part))

    # Determine 0-based or 1-based chunk indexing
    min_idx = min(chunks_by_idx.keys())
    idx_range = list(range(min_idx, min_idx + n_parts))

    # Chain chunks matching prev_low and terminal_crc32 and archive_sha256
    solutions = []
    def dfs(pos, prev_crc_low, acc_msgs):
        if pos == n_parts:
            full = "".join(acc_msgs)
            if hashlib.sha256(full.encode('utf-8')).hexdigest() == arch_sha:
                solutions.append(full)
            return
        cidx = idx_range[pos]
        for crc, prev_low, msg_part in chunks_by_idx[cidx]:
            if pos > 0 and prev_low != prev_crc_low:
                continue
            if pos == n_parts - 1 and crc != term_crc:
                continue
            dfs(pos + 1, crc & 0xff, acc_msgs + [msg_part])

    dfs(0, None, [])
    assert len(solutions) == 1, f"Expected 1 textile solution, got {len(solutions)} (keys={sorted(chunks_by_idx.keys())})"
    return solutions[0]

# ---- Solver: Physical Instruction Bus ----
def solve_physical_instruction_bus(spec, data):
    j = data[0]["json"]
    assembly = j["assembly"]
    traces = j["traces"]
    program = j["program"]
    terminal = j["terminal"]
    ans_sha = j.get("answer_sha256")
    n_regs = len(terminal)

    # 1. Recover 4-byte field permutation and XOR mask
    best_pack = None
    best_bad = 10**9
    for perm in itertools.permutations([0, 1, 2, 3]):
        masks = []
        for s in range(4):
            cnt = Counter(ph[s] ^ lg[perm[s]] for lg, ph in assembly)
            masks.append(cnt.most_common(1)[0][0])
        bad_rows = sum(1 for lg, ph in assembly if any((ph[s] ^ masks[s]) != lg[perm[s]] for s in range(4)))
        if bad_rows < best_bad:
            best_bad = bad_rows
            best_pack = (perm, masks)
    field_perm, masks = best_pack

    def unpack(insn):
        out = [0, 0, 0, 0]
        for s in range(4):
            out[field_perm[s]] = insn[s] ^ masks[s]
        return tuple(out)

    u_traces = [(bef, [unpack(ins) for ins in insns], aft) for bef, insns, aft in traces]
    u_prog = [unpack(ins) for ins in program]
    opcodes = sorted({op for _, insns, _ in u_traces for op, _, _, _ in insns} | {op for op, _, _, _ in u_prog})
    assert len(opcodes) == 4, f"Expected 4 opcodes, got {opcodes}"

    # Try both register-operand and immediate-operand interpretations for XOR and ADD/SUB
    # Wait: let's test both reg-mode (r[b]^r[c], r[b]-r[c]) and imm-mode (b^c, b-c) against traces!
    def exec_bus(regs, insns, op_to_id, reg_mode):
        r = regs[:]
        for op, a, b, c in insns:
            if a >= n_regs or b >= n_regs: return None
            oid = op_to_id[op]
            if oid == 0: # a XOR= b XOR c
                if reg_mode:
                    if c >= n_regs: return None
                    r[a] ^= (r[b] ^ r[c])
                else:
                    r[a] ^= (b ^ c)
            elif oid == 1: # a += b - c mod 256
                if reg_mode:
                    if c >= n_regs: return None
                    r[a] = (r[a] + r[b] - r[c]) & 0xff
                else:
                    r[a] = (r[a] + b - c) & 0xff
            elif oid == 2: # rotate a left by cell[b]&7
                s = r[b] & 7
                v = r[a]
                r[a] = ((v << s) | (v >> (8 - s))) & 0xff if s else v
            elif oid == 3: # swap a, b
                r[a], r[b] = r[b], r[a]
        return r

    def inv_bus(regs, insns, op_to_id, reg_mode):
        r = regs[:]
        for op, a, b, c in reversed(insns):
            oid = op_to_id[op]
            if oid == 0:
                if reg_mode:
                    assert a != b and a != c
                    r[a] ^= (r[b] ^ r[c])
                else:
                    r[a] ^= (b ^ c)
            elif oid == 1:
                if reg_mode:
                    assert a != b and a != c
                    r[a] = (r[a] - r[b] + r[c]) & 0xff
                else:
                    r[a] = (r[a] - b + c) & 0xff
            elif oid == 2:
                assert a != b
                s = r[b] & 7
                v = r[a]
                r[a] = ((v >> s) | (v << (8 - s))) & 0xff if s else v
            elif oid == 3:
                r[a], r[b] = r[b], r[a]
        return r

    found = []
    for reg_mode in (True, False):
        for p in itertools.permutations(range(4)):
            op_to_id = {opcodes[i]: p[i] for i in range(4)}
            if all(exec_bus(bef, insns, op_to_id, reg_mode) == aft for bef, insns, aft in u_traces):
                found.append((op_to_id, reg_mode))
    assert len(found) == 1, f"Found {len(found)} bus mappings"
    op_to_id, reg_mode = found[0]
    init = inv_bus(terminal, u_prog, op_to_id, reg_mode)
    assert exec_bus(init, u_prog, op_to_id, reg_mode) == terminal
    ans = bytes(init).hex()
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: State Echo ----
def solve_state_echo(spec, data):
    import zlib
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    ct = by_name["compound-traces.json"]["json"]
    rec = by_name["recording.json"]["json"]

    states = sorted(ct["states"])
    syms = list(ct["input_symbols"])
    traces = ct["traces"]

    # Step 1: exact outputs from first emissions
    out_map = {} # (s, a) -> byte
    for tr in traces:
        key = (tr["start"], tr["inputs"][0])
        val = tr["outputs"][0]
        if key in out_map:
            assert out_map[key] == val
        else:
            out_map[key] = val
    assert len(out_map) == len(states) * len(syms)

    # Output signature per state
    sig_to_state = {}
    for s in states:
        sig = tuple(out_map[(s, a)] for a in syms)
        assert len(set(sig)) == len(syms)
        assert sig not in sig_to_state
        sig_to_state[sig] = s

    # Step 2: majority vote on second emissions for each (s, a, b)
    sec_cnt = defaultdict(Counter)
    for tr in traces:
        if len(tr["inputs"]) >= 2:
            sec_cnt[(tr["start"], tr["inputs"][0], tr["inputs"][1])][tr["outputs"][1]] += 1

    nxt_map = {}
    for s in states:
        for a in syms:
            sig = tuple(sec_cnt[(s, a, b)].most_common(1)[0][0] for b in syms)
            assert sig in sig_to_state, f"Signature {sig} not found for {(s, a)}"
            nxt_map[(s, a)] = sig_to_state[sig]

    # Verify all traces end at expected end state
    for tr in traces:
        cur = tr["start"]
        for i, ch in enumerate(tr["inputs"]):
            if i != 1:
                assert out_map[(cur, ch)] == tr["outputs"][i]
            cur = nxt_map[(cur, ch)]
        assert cur == tr["end"]

    # Step 3: decode recording
    rev_out = {(s, out_map[(s, a)]): (a, nxt_map[(s, a)]) for s in states for a in syms}
    cur = rec["initial"]
    decoded = []
    for b in rec["encoded"]:
        a, cur = rev_out[(cur, b)]
        decoded.append(a)
    assert cur == rec["terminal"]
    inp_str = "".join(decoded)
    if "crc32" in rec:
        assert (zlib.crc32(inp_str.encode('ascii')) & 0xffffffff) == rec["crc32"]

    # Serialize transition table
    lines = []
    for s in states:
        for a in syms:
            lines.append(f"{s},{a},{out_map[(s, a)]},{nxt_map[(s, a)]}")
    tbl_sha = hashlib.sha256("\n".join(lines).encode('utf-8')).hexdigest()
    return f"{inp_str}|{tbl_sha}"

# ---- Solver: Masked Parity Volume ----
def solve_masked_parity_volume(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    W = len(probes[0][0]) # 7

    # Recover export bus: exported[e] = original[perm[e]] ^ mask[e]
    perm = []
    masks = []
    for e in range(W):
        best = None # (matches, src_idx, mask)
        for src in range(W):
            cnt = Counter(exp[e] ^ orig[src] for orig, exp in probes)
            m, c = cnt.most_common(1)[0]
            if best is None or c > best[0]:
                best = (c, src, m)
        perm.append(best[1])
        masks.append(best[2])
    assert len(set(perm)) == W, f"Not a bijection: {perm}"

    out_bytes = bytearray()
    for row in target:
        logical = [None] * W
        for e in range(W):
            if row[e] is not None:
                logical[perm[e]] = row[e] ^ masks[e]
        missing = [i for i in range(W) if logical[i] is None]
        assert len(missing) == 1
        mi = missing[0]
        xor_all = 0
        for i in range(W):
            if i != mi:
                xor_all ^= logical[i]
        logical[mi] = xor_all
        # Verify full parity
        chk = 0
        for v in logical:
            chk ^= v
        assert chk == 0
        out_bytes.extend(logical[:W - 1])

    ans = out_bytes.decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Sheared Codebook ----
def hamming74_encode(nib):
    d3 = (nib >> 3) & 1
    d5 = (nib >> 2) & 1
    d6 = (nib >> 1) & 1
    d7 = nib & 1
    p1 = d3 ^ d5 ^ d7
    p2 = d3 ^ d6 ^ d7
    p4 = d5 ^ d6 ^ d7
    return [p1, p2, d3, p4, d5, d6, d7]

def hamming74_decode(bits):
    b = bits[:]
    s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
    s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
    s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
    syn = s1 | (s2 << 1) | (s4 << 2)
    if syn:
        b[syn - 1] ^= 1
    return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

def solve_sheared_codebook(spec, data):
    import struct, zlib
    by_name = {f["name"]: f for f in data}
    cap = by_name["capture.json"]["json"]
    cal = by_name["codebook-calibration.json"]["json"]

    training = [(hamming74_encode(nib), obs) for nib, obs in cal["training"]]
    # Recover perm and polarity: obs[j] = canon[perm[j]] ^ pol[j]
    perm = []
    pol = []
    for j in range(7):
        best = None
        for src in range(7):
            for pbit in (0, 1):
                mm = sum(1 for can, obs in training if obs[j] != (can[src] ^ pbit))
                if best is None or mm < best[0]:
                    best = (mm, src, pbit)
        perm.append(best[1])
        pol.append(best[2])
    assert len(set(perm)) == 7, f"Not a bijection: {perm}"
    # Verify every training row has <= 1 error
    for can, obs in training:
        errs = sum(1 for j in range(7) if obs[j] != (can[perm[j]] ^ pol[j]))
        assert errs <= 1, f"Training error count {errs}"

    tag_to_plane = {item["tag"]: item["actual_plane"] for item in cal["plane_tags"]}
    wc = cap["word_count"]
    bits = cap["bits"]
    assert len(bits) == 7 * wc
    plane_bits = [None] * 7
    for idx, tag in enumerate(cap["planes"]):
        ap = tag_to_plane[tag]
        plane_bits[ap] = [int(ch) for ch in bits[idx * wc : (idx + 1) * wc]]
    assert all(pb is not None for pb in plane_bits)

    nibbles = []
    for w_i in range(wc):
        obs = [plane_bits[j][w_i] for j in range(7)]
        can = [0] * 7
        for j in range(7):
            can[perm[j]] = obs[j] ^ pol[j]
        nibbles.append(hamming74_decode(can))

    raw = bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, len(nibbles), 2))
    msg_bytes = raw[:-4]
    exp_crc = struct.unpack(">I", raw[-4:])[0]
    assert (zlib.crc32(msg_bytes) & 0xffffffff) == exp_crc, "Sheared Codebook CRC mismatch!"
    msg = msg_bytes.decode('ascii')
    return f"{msg}|{','.join(map(str, perm))}|{''.join(map(str, pol))}"

# ---- Solver: Serial Operators ----
def solve_serial_operators(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    program = j["program"]
    terminal = j["terminal"]
    ans_sha = j.get("answer_sha256")

    by_ch = defaultdict(list)
    for ch, x, y in probes:
        by_ch[ch].append((x, y))

    # Recover (a, b) for each letter via majority over pairs (handles noisy probes too!)
    aff = {}
    for ch, pts in by_ch.items():
        cnt = Counter()
        for i in range(len(pts)):
            for k in range(i + 1, len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[k]
                if (x1 - x2) % p == 0:
                    continue
                a = ((y1 - y2) * pow((x1 - x2) % p, p - 2, p)) % p
                b = (y1 - a * x1) % p
                cnt[(a, b)] += 1
        (a, b), _ = cnt.most_common(1)[0]
        assert a != 0
        aff[ch] = (a, b)

    val = terminal
    for ch in reversed(program):
        a, b = aff[ch]
        val = ((val - b) * pow(a, p - 2, p)) % p

    # Forward check
    chk = val
    for ch in program:
        a, b = aff[ch]
        chk = (a * chk + b) % p
    assert chk == terminal
    ans = str(val)
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: State Bus ----
def solve_state_bus(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")

    trans = defaultdict(Counter)
    for st, inp, out, nxt in probes:
        trans[(st, out)][(inp, nxt)] += 1

    rev = {k: v.most_common(1)[0][0] for k, v in trans.items()}
    cur = 0
    inps = []
    for out in target:
        inp, cur = rev[(cur, out)]
        inps.append(str(inp))
    ans = "".join(inps)
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Reversible Loom ----
def solve_reversible_loom(spec, data):
    j = data[0]["json"]
    W = j["width"]
    cal = j["calibration"]
    main_steps = j["main_steps"]
    exp_term = j["exported_terminal"]
    mask = (1 << W) - 1

    # Bit indices increase left-to-right (bit 0 first):
    # left of bit i is bit (i - 1) % W -> stored at bit i in ((x << 1) | (x >> (W - 1))) & mask
    # right of bit i is bit (i + 1) % W -> stored at bit i in ((x >> 1) | ((x & 1) << (W - 1))) & mask
    def apply_F(x, rule):
        L = ((x << 1) | (x >> (W - 1))) & mask
        C = x
        R = ((x >> 1) | ((x & 1) << (W - 1))) & mask
        nL = mask ^ L
        nC = mask ^ C
        nR = mask ^ R
        out = 0
        if rule & 1:   out |= (nL & nC & nR)
        if rule & 2:   out |= (nL & nC & R)
        if rule & 4:   out |= (nL & C  & nR)
        if rule & 8:   out |= (nL & C  & R)
        if rule & 16:  out |= (L  & nC & nR)
        if rule & 32:  out |= (L  & nC & R)
        if rule & 64:  out |= (L  & C  & nR)
        if rule & 128: out |= (L  & C  & R)
        return out

    def step_fwd(a, b, steps, rule):
        for _ in range(steps):
            a, b = b, a ^ apply_F(b, rule)
        return a, b

    def step_rev(a, b, steps, rule):
        for _ in range(steps):
            a, b = b ^ apply_F(a, rule), a
        return a, b

    # Export rotation: "Exported rows are cyclically rotated left by an unknown common number of bits."
    # If bits are listed left-to-right [b0, b1, ..., b_{W-1}], rotating left by r puts b_r at bit 0:
    # rot_idx_left(x, r) = ((x >> r) | (x << (W - r))) & mask
    # Whereas integer bit-rotation left is ((x << r) | (x >> (W - r))) & mask.
    # Let's check which one matches — note both match with r vs (W - r) % W!
    # Wait: let's check using bit-array left rotation first (since spec explicitly defined bit 0 as leftmost: "bit indices increasing left-to-right (bit zero first)").
    def rot_idx_left(x, r):
        r %= W
        if r == 0: return x
        return ((x >> r) | (x << (W - r))) & mask

    def rot_idx_right(x, r):
        return rot_idx_left(x, (W - r) % W)

    found = []
    for rule in range(256):
        a0, b0 = cal[0]["initial"]
        ea0, eb0 = cal[0]["exported"]
        fa, fb = step_fwd(a0, b0, cal[0]["steps"], rule)
        # Find candidate rot
        for r in range(W):
            if rot_idx_left(fa, r) == ea0 and rot_idx_left(fb, r) == eb0:
                # Check all calibrations
                ok = True
                for c in cal[1:]:
                    ca, cb = step_fwd(c["initial"][0], c["initial"][1], c["steps"], rule)
                    if rot_idx_left(ca, r) != c["exported"][0] or rot_idx_left(cb, r) != c["exported"][1]:
                        ok = False
                        break
                if ok:
                    found.append((rule, r))
    assert len(found) == 1, f"Expected 1 (rule, rot), got {found}"
    rule, rot = found[0]

    # Undo export rotation on terminal, then rewind main_steps
    ta = rot_idx_right(exp_term[0], rot)
    tb = rot_idx_right(exp_term[1], rot)
    ia, ib = step_rev(ta, tb, main_steps, rule)
    # Forward check
    ca, cb = step_fwd(ia, ib, main_steps, rule)
    assert rot_idx_left(ca, rot) == exp_term[0] and rot_idx_left(cb, rot) == exp_term[1]
    return f"{rule},{rot},{ia},{ib}"

# ---- Solver: Noncommuting Operations ----
def solve_noncommuting_operations(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    program = j["program"]
    terminal = j["terminal"]
    ans_sha = j.get("answer_sha256")
    n_cells = len(terminal)

    by_ch = defaultdict(list)
    for ch, bef, aft in probes:
        by_ch[ch].append((bef, aft))

    ops = {} # ch -> (i, j, a, b)
    for ch, plist in by_ch.items():
        # Find majority changed cell index i
        changed_cnt = Counter()
        for bef, aft in plist:
            diffs = [idx for idx in range(n_cells) if bef[idx] != aft[idx]]
            if len(diffs) == 1:
                changed_cnt[diffs[0]] += 1
        i_cell = changed_cnt.most_common(1)[0][0]
        # Keep probes where only i_cell changed (or none changed)
        clean = [(bef, aft) for bef, aft in plist if all(bef[k] == aft[k] for k in range(n_cells) if k != i_cell)]
        best = None # (votes, j_cell, a, b)
        for j_cell in range(n_cells):
            if j_cell == i_cell:
                continue
            pts = [(bef[j_cell], (aft[i_cell] - bef[i_cell]) % p) for bef, aft in clean]
            cnt = Counter()
            for u in range(len(pts)):
                x1, y1 = pts[u]
                for v in range(u + 1, len(pts)):
                    x2, y2 = pts[v]
                    if (x1 - x2) % p == 0:
                        continue
                    a = ((y1 - y2) * pow((x1 - x2) % p, p - 2, p)) % p
                    if a == 0:
                        continue
                    b = (y1 - a * x1) % p
                    cnt[(a, b)] += 1
            if cnt:
                (a, b), _ = cnt.most_common(1)[0]
                matches = sum(1 for x, y in pts if (a * x + b) % p == y)
                if best is None or matches > best[0]:
                    best = (matches, j_cell, a, b)
        assert best is not None
        _, j_cell, a, b = best
        ops[ch] = (i_cell, j_cell, a, b)

    # Rewind program from terminal
    cells = terminal[:]
    for ch in reversed(program):
        i_c, j_c, a, b = ops[ch]
        cells[i_c] = (cells[i_c] - a * cells[j_c] - b) % p

    # Forward verify
    chk = cells[:]
    for ch in program:
        i_c, j_c, a, b = ops[ch]
        chk[i_c] = (chk[i_c] + a * chk[j_c] + b) % p
    assert chk == terminal

    ans = ",".join(map(str, cells))
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Spectrum Card ----
def read_wav_mono(raw_bytes):
    import io, wave
    with wave.open(io.BytesIO(raw_bytes), 'rb') as w:
        sr = w.getframerate()
        nch = w.getnchannels()
        sw = w.getsampwidth()
        nf = w.getnframes()
        frames = w.readframes(nf)
    assert nch == 1 and sw == 2
    return sr, np.frombuffer(frames, dtype=np.int16).astype(np.float64)

def solve_spectrum_card(spec, data):
    import zlib
    by_name = {f["name"]: f for f in data}
    card = by_name["terminal-card.json"]["json"]
    sr_tr, tr = read_wav_mono(base64.b64decode(by_name["training.wav"]["base64"]))
    sr_rec, rec = read_wav_mono(base64.b64decode(by_name["recording.wav"]["base64"]))
    assert sr_tr == sr_rec
    sr = sr_tr

    tr_syms = card["training_symbols"]
    nom_dur = card["nominal_training_samples"]
    cand_freqs = card["nominal_frequency_candidates"]
    alphabet = card["alphabet"]
    sync_str = card["sync"]
    delta_cands = card["actual_duration_delta_candidates"]
    start_lo, start_hi = card["start_interval"]
    n_payload = card["payload_symbols"]

    T_cal = len(tr) / len(tr_syms)
    alpha = T_cal / nom_dur
    actual_freqs = np.array([f / alpha for f in cand_freqs], dtype=np.float64)

    def detect_pair(seg):
        # Compute exact DFT magnitude at each candidate actual frequency with Hann window
        L = len(seg)
        t = np.arange(L, dtype=np.float64) / sr
        w = np.hanning(L)
        sw = seg * w
        # Matrix: (len(cand_freqs), L)
        angles = -2.0 * np.pi * actual_freqs[:, None] * t[None, :]
        re = np.cos(angles) @ sw
        im = np.sin(angles) @ sw
        mags = np.hypot(re, im)
        top2 = np.argsort(mags)[-2:]
        i1, i2 = sorted(int(x) for x in top2)
        return (cand_freqs[i1], cand_freqs[i2])

    # Build codebook from training.wav
    sym_to_pair = {}
    pair_to_sym = {}
    T_int = int(round(T_cal))
    for i, ch in enumerate(tr_syms):
        s0 = int(round(i * T_cal))
        s1 = int(round((i + 1) * T_cal))
        pair = detect_pair(tr[s0:s1])
        assert pair not in pair_to_sym, f"Duplicate tone pair {pair}!"
        sym_to_pair[ch] = pair
        pair_to_sym[pair] = ch
    assert len(sym_to_pair) == len(alphabet)

    # Locate start of recording (first nonzero sample in [start_lo, start_hi], also try nearby)
    total_syms = len(sync_str) + n_payload + 7
    nz = np.where(np.abs(rec) > 10)[0]
    first_nz = int(nz[0]) if len(nz) else start_lo
    last_nz = int(nz[-1]) if len(nz) else len(rec) - 1
    active_len = last_nz - first_nz + 1

    # Try all combinations of (delta, short_first_mode, start_offset)
    # Alternating durations: either (T_cal, T_cal + delta), (T_cal + delta, T_cal), (T_cal - delta, T_cal), (T_cal, T_cal - delta)
    # Try exact active_len matches first!
    configs = []
    for delta in delta_cands:
        for d0, d1 in [(T_int, T_int + delta), (T_int + delta, T_int),
                       (T_int - delta, T_int), (T_int, T_int - delta),
                       (T_int - delta // 2, T_int + delta - delta // 2),
                       (T_int + delta - delta // 2, T_int - delta // 2)]:
            n_even = (total_syms + 1) // 2
            n_odd = total_syms // 2
            exp_len = n_even * d0 + n_odd * d1
            configs.append((abs(exp_len - active_len), d0, d1))
    configs.sort()

    def decode_base32_crc(crc_str):
        val = 0
        for ch in crc_str:
            val = val * len(alphabet) + alphabet.index(ch)
        return val

    found_msg = None
    for _, d0, d1 in configs:
        # Candidate start positions: first_nz, plus small offsets around first_nz, plus start_lo..start_hi step
        cand_starts = [first_nz] + [first_nz + off for off in (-2, -1, 1, 2, -4, 4, -8, 8) if start_lo <= first_nz + off <= start_hi]
        for st_pos in cand_starts:
            # First check sync symbols quickly
            pos = st_pos
            ok = True
            for i, exp_ch in enumerate(sync_str):
                dur = d0 if (i % 2 == 0) else d1
                if pos + dur > len(rec):
                    ok = False; break
                # Trim small margins (10%) to avoid edge transients
                m = max(1, dur // 10)
                pair = detect_pair(rec[pos + m : pos + dur - m])
                if pair_to_sym.get(pair) != exp_ch:
                    ok = False; break
                pos += dur
            if not ok:
                continue
            # Decode remaining symbols
            syms = []
            for i in range(len(sync_str), total_syms):
                dur = d0 if (i % 2 == 0) else d1
                if pos + dur > len(rec):
                    ok = False; break
                m = max(1, dur // 10)
                pair = detect_pair(rec[pos + m : pos + dur - m])
                if pair not in pair_to_sym:
                    ok = False; break
                syms.append(pair_to_sym[pair])
                pos += dur
            if not ok:
                continue
            payload = "".join(syms[:n_payload])
            crc_str = "".join(syms[n_payload:])
            crc_val = decode_base32_crc(crc_str)
            if (zlib.crc32(payload.encode('ascii')) & 0xffffffff) == crc_val:
                found_msg = payload
                break
        if found_msg is not None:
            break

    assert found_msg is not None, "Failed to decode Spectrum Card!"
    pairs_str = ",".join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in alphabet)
    return f"{found_msg}|{pairs_str}"

# ---- Solver: Column Cipher ----
def solve_column_cipher(spec, data):
    j = data[0]["json"]
    alphabet = j["alphabet"]
    probes = j["probes"]
    target = j["target"]
    length = j["length"]
    ans_sha = j.get("answer_sha256")

    # Determine block size (7 in spec)
    B = 7
    # Extract all (plain_blk, cipher_blk) pairs
    blocks = []
    for pt, ct in probes:
        assert len(pt) == len(ct) and len(pt) % B == 0
        for i in range(0, len(pt), B):
            blocks.append((pt[i:i+B], ct[i:i+B]))

    # For each output position o in 0..B-1 and input position i in 0..B-1,
    # check if blocks define a consistent bijection from plain[i] -> cipher[o]
    pair_map = {}
    for o in range(B):
        for i in range(B):
            f = {}
            inv = {}
            ok = True
            for pb, cb in blocks:
                a, b = pb[i], cb[o]
                if a in f and f[a] != b:
                    ok = False; break
                if b in inv and inv[b] != a:
                    ok = False; break
                f[a] = b
                inv[b] = a
            if ok:
                pair_map[(o, i)] = f

    # Find permutation perm[o] = i such that all pair_map[(o, perm[o])] agree on a single bijection S
    found = []
    for perm in itertools.permutations(range(B)):
        if not all((o, perm[o]) in pair_map for o in range(B)):
            continue
        S = {}
        invS = {}
        ok = True
        for o in range(B):
            for a, b in pair_map[(o, perm[o])].items():
                if a in S and S[a] != b:
                    ok = False; break
                if b in invS and invS[b] != a:
                    ok = False; break
                S[a] = b
                invS[b] = a
            if not ok:
                break
        if ok:
            found.append((perm, S, invS))
    assert len(found) == 1, f"Expected 1 Column Cipher key, got {len(found)}"
    perm, S, invS = found[0]
    # If 1 character missing from S, deduce by bijection on alphabet
    if len(S) == len(alphabet) - 1:
        miss_in = [c for c in alphabet if c not in S][0]
        miss_out = [c for c in alphabet if c not in invS][0]
        S[miss_in] = miss_out
        invS[miss_out] = miss_in

    # Decrypt target
    assert len(target) % B == 0
    out_chars = []
    for k in range(0, len(target), B):
        blk = target[k:k+B]
        pt_blk = [None] * B
        for o in range(B):
            pt_blk[perm[o]] = invS[blk[o]]
        out_chars.extend(pt_blk)
    ans = "".join(out_chars)[:length]
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Balanced Severance ----
def solve_balanced_severance(spec, data):
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import csc_matrix
    j = data[0]["json"]
    n = j["vertices"]
    left_size = j["left_size"]
    edges = j["edges"]
    quotas = j["quotas"]
    m = len(edges)

    # Variables: x[0..n-1] binary (1 = left, 0 = right), y[0..m-1] binary/cont (cut indicator)
    nvars = n + m
    rows, cols, vals = [], [], []
    lb_c, ub_c = [], []
    r = 0

    # sum x == left_size
    for v in range(n):
        rows.append(r); cols.append(v); vals.append(1.0)
    lb_c.append(float(left_size)); ub_c.append(float(left_size))
    r += 1

    # Quota constraints
    for q in quotas:
        for v in q["vertices"]:
            rows.append(r); cols.append(v); vals.append(1.0)
        lb_c.append(float(q["left_count"])); ub_c.append(float(q["left_count"]))
        r += 1

    # Edge cut constraints: y_e == |x_u - x_v|
    # y_e - x_u + x_v >= 0; y_e + x_u - x_v >= 0; y_e - x_u - x_v <= 0; y_e + x_u + x_v <= 2
    for ei, (u, v, w) in enumerate(edges):
        yi = n + ei
        # y - x_u + x_v >= 0
        rows.extend([r, r, r]); cols.extend([yi, u, v]); vals.extend([1.0, -1.0, 1.0])
        lb_c.append(0.0); ub_c.append(np.inf); r += 1
        # y + x_u - x_v >= 0
        rows.extend([r, r, r]); cols.extend([yi, u, v]); vals.extend([1.0, 1.0, -1.0])
        lb_c.append(0.0); ub_c.append(np.inf); r += 1
        # y - x_u - x_v <= 0
        rows.extend([r, r, r]); cols.extend([yi, u, v]); vals.extend([1.0, -1.0, -1.0])
        lb_c.append(-np.inf); ub_c.append(0.0); r += 1
        # y + x_u + x_v <= 2
        rows.extend([r, r, r]); cols.extend([yi, u, v]); vals.extend([1.0, 1.0, 1.0])
        lb_c.append(-np.inf); ub_c.append(2.0); r += 1

    A = csc_matrix((vals, (rows, cols)), shape=(r, nvars))
    c_obj = np.zeros(nvars)
    for ei, (u, v, w) in enumerate(edges):
        c_obj[n + ei] = float(w)

    integrality = np.zeros(nvars, dtype=int)
    integrality[:n] = 1 # x binary forces y integral!
    lb_v = np.zeros(nvars)
    ub_v = np.ones(nvars)
    # Vertex 0 is on the left
    lb_v[0] = 1.0

    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(lb_v, ub_v),
               constraints=LinearConstraint(A, lb_c, ub_c))
    assert res.success, f"MILP failed: {res.message}"
    opt_cut = int(round(res.fun))
    cur_x = [int(round(res.x[v])) for v in range(n)]

    # Lexicographically smallest ascending left vertex vector:
    # Since |L| is fixed, prefer x[v] = 1 in order v = 0..n-1
    rows.extend([r] * m)
    cols.extend(range(n, n + m))
    vals.extend([float(w) for _, _, w in edges])
    lb_c.append(-np.inf)
    ub_c.append(float(opt_cut) + 1e-6)
    r += 1
    A2 = csc_matrix((vals, (rows, cols)), shape=(r, nvars))
    lc2 = LinearConstraint(A2, lb_c, ub_c)
    zeros_obj = np.zeros(nvars)

    left_verts = [0]
    for v in range(1, n):
        if len(left_verts) == left_size:
            lb_v[v] = 0.0; ub_v[v] = 0.0
            continue
        if cur_x[v] == 1:
            lb_v[v] = 1.0
            left_verts.append(v)
        else:
            lb_v[v] = 1.0
            res_t = milp(c=zeros_obj, integrality=integrality, bounds=Bounds(lb_v, ub_v), constraints=lc2)
            if res_t.success:
                cur_x = [int(round(res_t.x[k])) for k in range(n)]
                left_verts.append(v)
            else:
                lb_v[v] = 0.0; ub_v[v] = 0.0

    # Verify
    Lset = set(left_verts)
    assert len(Lset) == left_size and 0 in Lset
    for q in quotas:
        assert sum(1 for v in q["vertices"] if v in Lset) == q["left_count"]
    chk_cut = sum(w for u, v, w in edges if (u in Lset) != (v in Lset))
    assert chk_cut == opt_cut
    return f"{opt_cut}|{','.join(map(str, left_verts))}"

# ---- Solver: Interaction Ghost ----
def solve_interaction_ghost(spec, data):
    j = data[0]["json"]
    F = j["features"]
    bound = j["bound"]
    corrupt = j["corrupt_rows"]
    rows = j["rows"]
    N = len(rows)
    ids = [r["id"] for r in rows]
    X_lin = np.array([[1] + r["features"] for r in rows], dtype=np.int64)
    Y = np.array([r["output"] for r in rows], dtype=np.int64)
    k_unk = F + 2

    pairs = [(a, b) for a in range(F) for b in range(a + 1, F)]
    mats = []
    for a, b in pairs:
        inter_col = (X_lin[:, 1 + a] * X_lin[:, 1 + b])[:, None]
        M = np.hstack([X_lin, inter_col])
        mats.append((a, b, M, M.astype(np.float64)))

    rng = random.Random(314)
    Y_f = Y.astype(np.float64)
    for round_idx in range(2000):
        idxs = rng.sample(range(N), k_unk)
        for a, b, M_int, M_f in mats:
            sub = M_f[idxs]
            if abs(np.linalg.det(sub)) < 1e-6:
                continue
            sol_f = np.linalg.solve(sub, Y_f[idxs])
            sol = np.rint(sol_f).astype(np.int64)
            if sol[-1] == 0:
                continue
            if np.any(np.abs(sol) > bound):
                continue
            preds = M_int @ sol
            bad_mask = (preds != Y)
            if int(bad_mask.sum()) == corrupt:
                bad_ids = sorted(ids[i] for i in range(N) if bad_mask[i])
                return f"{a},{b}|{','.join(map(str, sol.tolist()))}|{','.join(bad_ids)}"
    raise RuntimeError("Failed to solve Interaction Ghost!")

# ---- Solver: Unwritten Parities ----
def solve_unwritten_parities(spec, data):
    import zlib
    j = data[0]["json"]
    W = j["width"]
    N = W * W
    known = {int(k): int(v) for k, v in j["known"].items()}
    parities = j["parities"]
    checksum = j.get("checksum")

    unknowns = [i for i in range(N) if i not in known]
    unk_idx = {cell: idx for idx, cell in enumerate(unknowns)}
    U = len(unknowns)

    # Build GF(2) rows as bitmasks (bit U is RHS)
    eqs = []
    for obs in parities:
        mask = 0
        rhs = int(obs["parity"])
        for c in obs["cells"]:
            if c in known:
                rhs ^= known[c]
            else:
                mask |= (1 << unk_idx[c])
        eqs.append(mask | (rhs << U))

    # Gauss-Jordan over GF(2)
    piv_row = 0
    piv_col_of_row = []
    for col in range(U):
        bit = 1 << col
        found = None
        for r in range(piv_row, len(eqs)):
            if eqs[r] & bit:
                found = r
                break
        if found is None:
            continue
        eqs[piv_row], eqs[found] = eqs[found], eqs[piv_row]
        prow = eqs[piv_row]
        for r in range(len(eqs)):
            if r != piv_row and (eqs[r] & bit):
                eqs[r] ^= prow
        piv_col_of_row.append(col)
        piv_row += 1

    assert len(piv_col_of_row) == U, f"Underdetermined GF(2): rank {len(piv_col_of_row)}/{U}"
    # Verify consistency of zero rows
    for r in range(piv_row, len(eqs)):
        assert eqs[r] == 0, "Inconsistent GF(2) system!"

    vals = dict(known)
    for r, col in enumerate(piv_col_of_row):
        vals[unknowns[col]] = (eqs[r] >> U) & 1

    ans = "".join(str(vals[i]) for i in range(N))
    if checksum is not None:
        assert (zlib.crc32(ans.encode('ascii')) & 0xffffffff) == checksum, "CRC32 mismatch!"
    return ans

# ---- Solver: Network Projection ----
def solve_network_projection(spec, data):
    from scipy.optimize import linprog, milp, LinearConstraint, Bounds
    from scipy.sparse import csc_matrix
    j = data[0]["json"]
    nodes = j["nodes"]
    N = len(nodes)
    lcal = j["label_calibration"]
    tests = j["probe_tests"]
    max_corr = j["max_corrupt_per_channel"]

    # 1. Recover export permutation: exported[e] = canonical[perm[e]]
    perm = []
    for e in range(N):
        best = None
        for c in range(N):
            matches = sum(1 for can, exp in lcal if exp[e] == can[c])
            if best is None or matches > best[0]:
                best = (matches, c)
        perm.append(best[1])
    assert len(set(perm)) == N, f"Bad perm: {perm}"

    # Unpermute measurements
    T = len(tests)
    X = np.array([t["probe"] for t in tests], dtype=np.int64) # (T, N)
    Y = np.zeros((T, N), dtype=np.int64)
    for ti, t in enumerate(tests):
        meas = t["measured"]
        for e in range(N):
            Y[ti, perm[e]] = meas[e]

    # Recover adjacency row for each vertex v via L1 LP (fallback to MILP)
    A_adj = np.zeros((N, N), dtype=int)
    X_f = X.astype(np.float64)

    for v in range(N):
        yv = Y[:, v]
        # L1 LP: vars = [a_0..a_{N-1}, r_0..r_{T-1}]
        # minimize sum r_t s.t. X a - r <= y, -X a - r <= -y, 0 <= a <= 1, a_v = 0, r >= 0
        c_lp = np.concatenate([np.zeros(N), np.ones(T)])
        A_ub = np.vstack([
            np.hstack([X_f, -np.eye(T)]),
            np.hstack([-X_f, -np.eye(T)]),
        ])
        b_ub = np.concatenate([yv.astype(np.float64), -yv.astype(np.float64)])
        bounds = [(0, 0) if u == v else (0, 1) for u in range(N)] + [(0, None)] * T
        res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
        row = np.rint(res.x[:N]).astype(int) if res.success else None
        if row is not None:
            row[v] = 0
            mm = int(np.sum((X @ row) != yv))
            if mm <= max_corr:
                A_adj[v] = row
                continue
        # Fallback: exact MILP minimizing number of mismatches z_t
        M_big = float(np.sum(np.abs(X), axis=1).max() + np.abs(yv).max() + 10)
        nvars = N + T
        # X a - M z <= y; -X a - M z <= -y
        A_m = np.vstack([
            np.hstack([X_f, -M_big * np.eye(T)]),
            np.hstack([-X_f, -M_big * np.eye(T)]),
        ])
        b_m = np.concatenate([yv.astype(np.float64), -yv.astype(np.float64)])
        lb_v = np.zeros(nvars)
        ub_v = np.ones(nvars)
        ub_v[v] = 0.0
        res_m = milp(c=np.concatenate([np.zeros(N), np.ones(T)]),
                     integrality=np.ones(nvars, dtype=int),
                     bounds=Bounds(lb_v, ub_v),
                     constraints=LinearConstraint(A_m, -np.inf, b_m))
        assert res_m.success
        row = np.rint(res_m.x[:N]).astype(int)
        row[v] = 0
        assert int(np.sum((X @ row) != yv)) <= max_corr
        A_adj[v] = row

    assert np.array_equal(A_adj, A_adj.T), "Adjacency not symmetric!"
    assert np.all(np.diag(A_adj) == 0)

    edges = []
    for u in range(N):
        for v in range(u + 1, N):
            if A_adj[u, v]:
                a, b = sorted([nodes[u], nodes[v]])
                edges.append(f"{a}>{b}")
    edges.sort()
    return f"{','.join(edges)}|{','.join(map(str, perm))}"

# ---- Solver: Matching Vault ----
def solve_matching_vault(spec, data):
    by_name = {f["name"]: f for f in data}
    left_recs = by_name["left-register.json"]["json"]["records"]
    r_obj = by_name["right-register.json"]["json"]
    right_recs = r_obj["records"]
    cal = r_obj["calibration"]
    cal_faults = r_obj["calibration_faults"]
    rec_faults = r_obj["record_faults_per_signature"]
    D = len(left_recs[0]["signature"])

    # Recover axis transform: R[j] = sign[j] * L[perm[j]] + offset[j]
    # For each right axis j, find (left_axis, sign, offset) maximizing exact matches across cal
    perm = []
    signs = []
    offsets = []
    for j in range(D):
        best = None
        for i in range(D):
            for s in (-1, 1):
                cnt = Counter(rv[j] - s * lv[i] for lv, rv in cal)
                off, c = cnt.most_common(1)[0]
                if best is None or c > best[0]:
                    best = (c, i, s, off)
        perm.append(best[1])
        signs.append(best[2])
        offsets.append(best[3])
    assert len(set(perm)) == D, f"Bad axis perm: {perm}"
    bad_cal = sum(1 for lv, rv in cal if any(rv[j] != signs[j] * lv[perm[j]] + offsets[j] for j in range(D)))
    assert bad_cal == cal_faults, f"Expected {cal_faults} bad cal, got {bad_cal}"

    def transform(lv):
        return [signs[j] * lv[perm[j]] + offsets[j] for j in range(D)]

    # Match left to right: exactly rec_faults channels differ
    pairs = []
    used_right = set()
    for lr in sorted(left_recs, key=lambda r: r["id"]):
        tv = transform(lr["signature"])
        cands = []
        for rr in right_recs:
            diffs = sum(1 for j in range(D) if tv[j] != rr["signature"][j])
            if diffs == rec_faults:
                cands.append(rr["id"])
        assert len(cands) == 1, f"Left {lr['id']} matched {cands}"
        rid = cands[0]
        assert rid not in used_right
        used_right.add(rid)
        pairs.append(f"{lr['id']}:{rid}")
    return ",".join(pairs)

# ---- Solver: Unglossed Register ----
def solve_unglossed_register(spec, data):
    import zlib
    by_name = {f["name"]: f for f in data}
    lex_obj = by_name["compound-lexicon.json"]["json"]
    long_obj = by_name["long-inscription.json"]["json"]
    examples = lex_obj["examples"]
    min_l = lex_obj["minimum_lexeme_length"]
    max_l = lex_obj["maximum_lexeme_length"]
    symbols = list(lex_obj["symbols"])

    # Initialize candidate sets per symbol from all examples
    cands = {s: None for s in symbols}
    for ex in examples:
        g = ex["gloss"]
        enc = ex["encoded"]
        L = len(enc)
        # g[0] is prefix of length min_l..max_l
        p0 = {enc[:k] for k in range(min_l, min(max_l, L) + 1)}
        cands[g[0]] = p0 if cands[g[0]] is None else (cands[g[0]] & p0)
        # g[-1] is suffix of length min_l..max_l
        p2 = {enc[L-k:] for k in range(min_l, min(max_l, L) + 1)}
        cands[g[-1]] = p2 if cands[g[-1]] is None else (cands[g[-1]] & p2)
        # g[1] (assuming 3-char gloss, generalize for len(g) == 3)
        if len(g) == 3:
            p1 = set()
            for l0 in range(min_l, max_l + 1):
                for l1 in range(min_l, max_l + 1):
                    l2 = L - l0 - l1
                    if min_l <= l2 <= max_l:
                        p1.add(enc[l0:l0+l1])
            cands[g[1]] = p1 if cands[g[1]] is None else (cands[g[1]] & p1)

    def propagate(dom):
        dom = {k: set(v) for k, v in dom.items()}
        changed = True
        while changed:
            changed = False
            # Prefix-free pruning for singleton domains
            fixed = {k: next(iter(v)) for k, v in dom.items() if len(v) == 1}
            for k, w in fixed.items():
                for o, vs in dom.items():
                    if o == k: continue
                    rem = {x for x in vs if x.startswith(w) or w.startswith(x)}
                    if rem:
                        vs -= rem
                        if not vs: return None
                        changed = True
            # Example arc consistency
            for ex in examples:
                g0, g1, g2 = ex["gloss"]
                enc = ex["encoded"]
                ok0, ok1, ok2 = set(), set(), set()
                for w0 in dom[g0]:
                    if not enc.startswith(w0): continue
                    rem1 = enc[len(w0):]
                    for w1 in dom[g1]:
                        if not rem1.startswith(w1): continue
                        w2 = rem1[len(w1):]
                        if w2 in dom[g2]:
                            ok0.add(w0); ok1.add(w1); ok2.add(w2)
                if not ok0 or not ok1 or not ok2:
                    return None
                if len(ok0) < len(dom[g0]): dom[g0] = ok0; changed = True
                if len(ok1) < len(dom[g1]): dom[g1] = ok1; changed = True
                if len(ok2) < len(dom[g2]): dom[g2] = ok2; changed = True
        return dom

    sols = []
    def backtrack(dom):
        dom = propagate(dom)
        if dom is None:
            return
        unfixed = [s for s in symbols if len(dom[s]) > 1]
        if not unfixed:
            sols.append({s: next(iter(dom[s])) for s in symbols})
            return
        # Pick smallest domain
        var = min(unfixed, key=lambda s: len(dom[s]))
        for val in sorted(dom[var]):
            nd = {k: set(v) for k, v in dom.items()}
            nd[var] = {val}
            backtrack(nd)
            if len(sols) > 1:
                return

    backtrack(cands)
    assert len(sols) == 1, f"Expected 1 lexicon, got {len(sols)}"
    lex = sols[0]
    rev_lex = {w: s for s, w in lex.items()}

    # Decode long inscription
    enc = long_obj["encoded"]
    pos = 0
    out = []
    while pos < len(enc):
        matched = None
        for l in range(min_l, max_l + 1):
            sub = enc[pos:pos+l]
            if sub in rev_lex:
                matched = (rev_lex[sub], l)
                break
        assert matched is not None, f"Decode failed at pos {pos}: {enc[pos:pos+10]}"
        out.append(matched[0])
        pos += matched[1]
    msg = "".join(out)
    assert len(msg) == long_obj["symbol_count"]
    assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == long_obj["crc32"]
    return f"{msg}|{','.join(lex[s] for s in symbols)}"

# ---- Solver: Prism Matrix ----
def mat_inv_mod(M, p):
    n = len(M)
    A = [row[:] + [1 if i == j else 0 for j in range(n)] for i, row in enumerate(M)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if A[r][col] % p != 0:
                piv = r; break
        if piv is None:
            return None
        A[col], A[piv] = A[piv], A[col]
        inv = pow(A[col][col], p - 2, p)
        for j in range(2 * n):
            A[col][j] = (A[col][j] * inv) % p
        for r in range(n):
            if r != col and A[r][col] != 0:
                fac = A[r][col]
                for j in range(2 * n):
                    A[r][j] = (A[r][j] - fac * A[col][j]) % p
    return [row[n:] for row in A]

def solve_prism_matrix(spec, data):
    import zlib
    by_name = {f["name"]: f for f in data}
    cal = by_name["calibration.json"]["json"]
    cap = by_name["capture.json"]["json"]
    p = cal["modulus"]
    clabels = cal["channel_labels"]
    label_faults = cal["label_faults"]
    samples = cal["samples"]
    sample_faults = cal["sample_faults"]
    D = len(clabels[0]["canonical"])

    # 1. Recover export perm: exported[e] = canonical[perm[e]]
    perm = []
    for e in range(D):
        best = None
        for c in range(D):
            m = sum(1 for item in clabels if item["exported"][e] == item["canonical"][c])
            if best is None or m > best[0]:
                best = (m, c)
        perm.append(best[1])
    assert len(set(perm)) == D
    bad_lbl = sum(1 for item in clabels if any(item["exported"][e] != item["canonical"][perm[e]] for e in range(D)))
    assert bad_lbl == label_faults

    # Unpermute sample outputs
    unp_samples = []
    for s in samples:
        y = [0] * D
        for e in range(D):
            y[perm[e]] = s["exported"][e]
        unp_samples.append((s["id"], s["stimulus"], y))

    # 2. RANSAC for affine map y = M x + b (mod p)
    rng = random.Random(555)
    found = None
    for _ in range(50000):
        samp = rng.sample(unp_samples, D + 1)
        A_sys = [x + [1] for _, x, _ in samp]
        # Solve for all D output channels at once by inverting A_sys
        A_inv = mat_inv_mod(A_sys, p)
        if A_inv is None:
            continue
        M_mat = [[0] * D for _ in range(D)]
        b_vec = [0] * D
        for ch in range(D):
            ys = [y[ch] for _, _, y in samp]
            sol = [sum(A_inv[r][c] * ys[c] for c in range(D + 1)) % p for r in range(D + 1)]
            M_mat[ch] = sol[:D]
            b_vec[ch] = sol[D]
        M_inv = mat_inv_mod(M_mat, p)
        if M_inv is None:
            continue
        bad_ids = []
        for sid, x, y in unp_samples:
            pred = [(sum(M_mat[r][c] * x[c] for c in range(D)) + b_vec[r]) % p for r in range(D)]
            if pred != y:
                bad_ids.append(sid)
                if len(bad_ids) > sample_faults:
                    break
        if len(bad_ids) == sample_faults:
            found = (M_mat, M_inv, b_vec, sorted(bad_ids))
            break
    assert found is not None, "Failed to recover Prism Matrix!"
    M_mat, M_inv, b_vec, bad_ids = found

    # 3. Decrypt capture blocks
    alphabet = cap["alphabet"]
    fb = cap["initial_feedback"][:]
    out_chars = []
    for blk_exp in cap["blocks"]:
        y = [0] * D
        for e in range(D):
            y[perm[e]] = blk_exp[e]
        yb = [(y[r] - b_vec[r]) % p for r in range(D)]
        u = [sum(M_inv[r][c] * yb[c] for c in range(D)) % p for r in range(D)]
        pt = [(u[r] - fb[r]) % p for r in range(D)]
        for v in pt:
            out_chars.append(alphabet[v])
        fb = y

    msg = "".join(out_chars)
    assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == cap["crc32"], "Prism Matrix CRC mismatch!"
    return f"{msg}|{','.join(bad_ids)}"

# ---- Solver: Feedback Alphabet ----
def solve_feedback_alphabet(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    p = 251

    # c[i] = (m[i] + k[i % period] + a * c[i-1]) mod p, c[-1] = IV
    best = None # (mismatches, period, a, k, a_iv)
    for period in range(5, 11):
        # Estimate a by comparing pairs (i1, i2) >= 1 with same i % period
        a_votes = Counter()
        by_rem = [[] for _ in range(period)]
        for ms, cs in probes:
            for i in range(1, len(ms)):
                by_rem[i % period].append((cs[i - 1], (cs[i] - ms[i]) % p))
        for r in range(period):
            pts = by_rem[r]
            for u in range(min(len(pts), 40)):
                x1, y1 = pts[u]
                for v in range(u + 1, min(len(pts), 40)):
                    x2, y2 = pts[v]
                    dx = (x1 - x2) % p
                    if dx != 0:
                        a = ((y1 - y2) * pow(dx, p - 2, p)) % p
                        a_votes[a] += 1
        if not a_votes:
            continue
        a, _ = a_votes.most_common(1)[0]
        # Estimate k[r] for r in 0..period-1 from i >= 1
        k = []
        for r in range(period):
            kv = Counter((y - a * x) % p for x, y in by_rem[r])
            k.append(kv.most_common(1)[0][0])
        # Estimate a*IV from i == 0
        iv_votes = Counter((cs[0] - ms[0] - k[0]) % p for ms, cs in probes)
        a_iv = iv_votes.most_common(1)[0][0]
        # Count total cell mismatches across probes (assuming true evolution or log check)
        mm = 0
        for ms, cs in probes:
            prev_c = None
            for i in range(len(ms)):
                pred = (ms[i] + k[i % period] + (a_iv if i == 0 else a * cs[i - 1])) % p
                if pred != cs[i]:
                    mm += 1
        if best is None or mm < best[0]:
            best = (mm, period, a, k, a_iv)
        if mm <= 2:
            # Decrypt target and check answer_sha256
            out = []
            for i in range(len(target)):
                m_val = (target[i] - k[i % period] - (a_iv if i == 0 else a * target[i - 1])) % p
                out.append(m_val)
            if all(0 <= b < 128 for b in out):
                txt = bytes(out).decode('ascii')
                if ans_sha:
                    if hashlib.sha256(txt.encode('utf-8')).hexdigest() == ans_sha:
                        return txt
                elif all(32 <= b < 127 for b in out):
                    return txt
    raise RuntimeError(f"Failed Feedback Alphabet! best={best}")

# ---- Solver: Sable Grammar: Fractured Dialects ----
def lcp_list(words):
    if not words: return ""
    pref = words[0]
    for w in words[1:]:
        i = 0
        lim = min(len(pref), len(w))
        while i < lim and pref[i] == w[i]:
            i += 1
        pref = pref[:i]
        if not pref: break
    return pref

def lcs_list(words):
    return lcp_list([w[::-1] for w in words])[::-1]

def solve_sable_grammar(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    examples = j["examples"]
    queries = j["queries"]

    by_tense = defaultdict(list)
    for ex in examples:
        ws = ex["utterance"].split()
        assert len(ws) == 3
        by_tense[ex["gloss"][5]].append((ws, ex["gloss"]))

    tenses = sorted(by_tense.keys())

    # 1. Infer word order (pos_S, pos_V, pos_O) for each tense
    # Role gloss indices: S=0, V=2, O=3
    tense_order = {}
    for t in tenses:
        rows = by_tense[t]
        role_to_pos = {}
        for role_name, g_idx in [("S", 0), ("V", 2), ("O", 3)]:
            cands = []
            for pos in range(3):
                mp = {}
                ok = True
                for ws, gl in rows:
                    if gl[g_idx] == "?":
                        continue
                    w = ws[pos]
                    if w in mp and mp[w] != gl[g_idx]:
                        ok = False; break
                    mp[w] = gl[g_idx]
                if ok and len(mp) > 0:
                    cands.append(pos)
            assert len(cands) == 1, f"Ambiguous pos for tense {t} role {role_name}: {cands}"
            role_to_pos[role_name] = cands[0]
        assert set(role_to_pos.values()) == {0, 1, 2}
        tense_order[t] = role_to_pos

    # 2. Infer verb tense affixes and verb stems
    verb_affix = {} # tense -> (pre, suf)
    verb_stem_to_gloss = {}
    for t in tenses:
        pos_v = tense_order[t]["V"]
        v_words = [ws[pos_v] for ws, _ in by_tense[t]]
        pre = lcp_list(v_words)
        suf = lcs_list([w[len(pre):] for w in v_words])
        verb_affix[t] = (pre, suf)
        for ws, gl in by_tense[t]:
            if gl[2] == "?": continue
            w = ws[pos_v]
            stem = w[len(pre) : len(w) - len(suf) if suf else len(w)]
            if stem in verb_stem_to_gloss:
                assert verb_stem_to_gloss[stem] == gl[2]
            else:
                verb_stem_to_gloss[stem] = gl[2]

    # 3. Infer Subject and Object case affixes
    s_words = [ws[tense_order[gl[5]]["S"]] for ex in examples for ws, gl in [(ex["utterance"].split(), ex["gloss"])]]
    o_words = [ws[tense_order[gl[5]]["O"]] for ex in examples for ws, gl in [(ex["utterance"].split(), ex["gloss"])]]
    s_pre = lcp_list(s_words)
    s_suf = lcs_list([w[len(s_pre):] for w in s_words])
    o_pre = lcp_list(o_words)
    o_suf = lcs_list([w[len(o_pre):] for w in o_words])

    def strip_affix(w, pre, suf):
        if not w.startswith(pre) or not w.endswith(suf):
            return None
        if len(w) < len(pre) + len(suf):
            return None
        return w[len(pre) : len(w) - len(suf) if suf else len(w)]

    # Collect all (inner_noun_word, noun_gloss, number)
    inner_to_pair = {} # inner_word -> (noun, number)
    one_inners = []
    many_inners = []
    noun_one_inners = {} # noun -> inner
    noun_many_inners = {} # noun -> inner

    for ex in examples:
        ws = ex["utterance"].split()
        gl = ex["gloss"]
        t = gl[5]
        s_in = strip_affix(ws[tense_order[t]["S"]], s_pre, s_suf)
        o_in = strip_affix(ws[tense_order[t]["O"]], o_pre, o_suf)
        assert s_in is not None and o_in is not None
        for inn, ng, num in [(s_in, gl[0], gl[1]), (o_in, gl[3], gl[4])]:
            if num == "one":
                one_inners.append(inn)
            else:
                many_inners.append(inn)
            if ng != "?":
                if inn in inner_to_pair:
                    assert inner_to_pair[inn] == (ng, num)
                else:
                    inner_to_pair[inn] = (ng, num)
                if num == "one":
                    noun_one_inners[ng] = inn
                else:
                    noun_many_inners[ng] = inn

    # Singular affix from one_inners
    one_pre = lcp_list(one_inners)
    one_suf = lcs_list([w[len(one_pre):] for w in one_inners])
    stem_to_noun = {}
    for ng, inn in noun_one_inners.items():
        st = strip_affix(inn, one_pre, one_suf)
        assert st is not None
        stem_to_noun[st] = ng

    # Regular plural affix: find mode of (pre, suf) such that noun_many_inners[ng] == pre + stem + suf
    pl_affix_cnt = Counter()
    for ng, one_inn in noun_one_inners.items():
        if ng not in noun_many_inners:
            continue
        st = strip_affix(one_inn, one_pre, one_suf)
        many_inn = noun_many_inners[ng]
        pos = many_inn.find(st)
        if pos != -1:
            pl_affix_cnt[(many_inn[:pos], many_inn[pos + len(st):])] += 1
    reg_pl_pre, reg_pl_suf = pl_affix_cnt.most_common(1)[0][0]

    # Also register any noun only seen in regular plural into stem_to_noun
    for ng, many_inn in noun_many_inners.items():
        st = strip_affix(many_inn, reg_pl_pre, reg_pl_suf)
        if st is not None and ng not in noun_one_inners:
            stem_to_noun[st] = ng

    def decode_noun_inner(inn):
        if inn in inner_to_pair:
            return inner_to_pair[inn]
        # Try singular
        st1 = strip_affix(inn, one_pre, one_suf)
        if st1 is not None and st1 in stem_to_noun:
            return (stem_to_noun[st1], "one")
        # Try regular plural
        st2 = strip_affix(inn, reg_pl_pre, reg_pl_suf)
        if st2 is not None and st2 in stem_to_noun:
            return (stem_to_noun[st2], "many")
        return None

    # Parse all queries
    answers = []
    for q in queries:
        ws = q.split()
        assert len(ws) == 3
        parses = []
        for t in tenses:
            ord_t = tense_order[t]
            v_pre, v_suf = verb_affix[t]
            v_stem = strip_affix(ws[ord_t["V"]], v_pre, v_suf)
            if v_stem is None or v_stem not in verb_stem_to_gloss:
                continue
            s_in = strip_affix(ws[ord_t["S"]], s_pre, s_suf)
            o_in = strip_affix(ws[ord_t["O"]], o_pre, o_suf)
            if s_in is None or o_in is None:
                continue
            s_dec = decode_noun_inner(s_in)
            o_dec = decode_noun_inner(o_in)
            if s_dec is None or o_dec is None:
                continue
            parses.append((s_dec[0], s_dec[1], verb_stem_to_gloss[v_stem], o_dec[0], o_dec[1], t))
        assert len(parses) == 1, f"Query {q!r} got {len(parses)} parses: {parses}"
        answers.append("-".join(parses[0]).lower())
    return "|".join(answers)

# ---- Solver: Causal Order ----
def solve_causal_order(spec, data):
    import zlib, z3
    j = data[0]["json"]
    events = j["events"]
    N = len(events)
    idx_of = {e: i for i, e in enumerate(events)}
    prec = j["precedence"]
    groups = j["groups"]
    exp_crc = j["order_crc32"]

    s = z3.Solver()
    pos = [z3.Int(f"p_{i}") for i in range(N)]
    for i in range(N):
        s.add(pos[i] >= 0, pos[i] < N)
    s.add(z3.Distinct(pos))

    for a, b in prec:
        s.add(pos[idx_of[a]] < pos[idx_of[b]])

    for g in groups:
        mems = sorted(g["members"])
        s.add(z3.Sum([pos[idx_of[m]] for m in mems]) == g["slot_sum"])
        s.add(z3.Sum([(rank + 1) * pos[idx_of[m]] for rank, m in enumerate(mems)]) == g["weighted"])

    # Enumerate satisfying models until CRC32 matches
    while s.check() == z3.sat:
        m = s.model()
        vals = [m[pos[i]].as_long() for i in range(N)]
        order = [None] * N
        for i, v in enumerate(vals):
            order[v] = events[i]
        ans = ",".join(order)
        if (zlib.crc32(ans.encode('ascii')) & 0xffffffff) == exp_crc:
            return ans
        # Block this assignment
        s.add(z3.Or([pos[i] != vals[i] for i in range(N)]))
    raise RuntimeError("No Causal Order solution matching CRC32!")

# ---- Solver: Phase Mesh ----
def solve_phase_mesh(spec, data):
    j = data[0]["json"]
    p = j["modulus"]
    anchor_node, anchor_val = j["anchor"]
    nodes = j["nodes"]
    readings = j["readings"]
    faults = j["faults"]
    N = len(nodes)
    idx_of = {nd: i for i, nd in enumerate(nodes)}
    a_idx = idx_of[anchor_node]

    # Store directed delta[u][v] = phase[v] - phase[u] mod p
    adj = [{} for _ in range(N)]
    for r in readings:
        u = idx_of[r["a"]]
        v = idx_of[r["b"]]
        d = r["delta"] % p
        adj[u][v] = d
        adj[v][u] = (-d) % p

    # Step 1: initial estimate via 2-step paths from anchor (plus direct edge)
    phase = [0] * N
    phase[a_idx] = anchor_val % p
    for v in range(N):
        if v == a_idx:
            continue
        votes = Counter()
        if v in adj[a_idx]:
            votes[(anchor_val + adj[a_idx][v]) % p] += 1
        for w, d_aw in adj[a_idx].items():
            if v in adj[w]:
                votes[(anchor_val + d_aw + adj[w][v]) % p] += 1
        phase[v] = votes.most_common(1)[0][0]

    # Step 2: iterative consensus refinement
    for _ in range(5):
        changed = False
        new_phase = phase[:]
        for v in range(N):
            if v == a_idx:
                continue
            votes = Counter((phase[w] + d_wv) % p for w, d_wv in adj[v].items()) # note adj[v][w] = phase[w]-phase[v]
            # Careful! adj[v][w] = phase[w] - phase[v] => phase[v] = phase[w] - adj[v][w]!
            votes = Counter((phase[w] - d_vw) % p for w, d_vw in adj[v].items())
            best_val = votes.most_common(1)[0][0]
            if best_val != phase[v]:
                new_phase[v] = best_val
                changed = True
        phase = new_phase
        if not changed:
            break

    # Verify exact fault count
    bad_ids = []
    for r in readings:
        u = idx_of[r["a"]]
        v = idx_of[r["b"]]
        if (phase[v] - phase[u]) % p != r["delta"] % p:
            bad_ids.append(r["id"])
    assert len(bad_ids) == faults, f"Expected {faults} faults, got {len(bad_ids)}"
    bad_ids.sort()
    return f"{','.join(map(str, phase))}|{','.join(bad_ids)}"

# ---- Solver: Red Dispatch: Shared Rig ----
def solve_red_dispatch(spec, data):
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import csc_matrix
    j = data[0]["json"]
    jobs = j["jobs"]
    crews = j["crews"]
    fees = j["fees"]
    init_tr = j["initial_travel"]
    tr_time = j["transfer_time"]
    tr_fee = j["transfer_fee"]
    tr_chg = j["travel_charge"]

    n_crews = len(crews)
    n_jobs = len(jobs)
    # Sort crew order by crew ID for canonical lex tie-break
    crew_order = sorted(range(n_crews), key=lambda c: crews[c]["id"])

    # Enumerate all feasible crew-pairs (c, j1, j2)
    options = [] # list of dicts: {c, j1, j2, cost, rig_times, lex_key}
    opts_by_crew = [[] for _ in range(n_crews)]
    max_t = 0
    for c in range(n_crews):
        ready = crews[c]["ready"]
        for j1 in range(n_jobs):
            f_c1 = fees[c][j1]
            if f_c1 is None:
                continue
            s1 = max(jobs[j1]["earliest"], ready + init_tr[c][j1])
            f1 = s1 + jobs[j1]["duration"]
            if f1 > jobs[j1]["latest_finish"]:
                continue
            for j2 in range(n_jobs):
                if j2 == j1:
                    continue
                f_c2 = fees[c][j2]
                if f_c2 is None:
                    continue
                s2 = max(jobs[j2]["earliest"], f1 + tr_time[j1][j2])
                f2 = s2 + jobs[j2]["duration"]
                if f2 > jobs[j2]["latest_finish"]:
                    continue
                rig_t = []
                if jobs[j1]["equipment"]:
                    rig_t.extend(range(s1, f1))
                if jobs[j2]["equipment"]:
                    rig_t.extend(range(s2, f2))
                if rig_t:
                    max_t = max(max_t, max(rig_t) + 1)
                cost = f_c1 + f_c2 + tr_fee[j1][j2] + init_tr[c][j1] * tr_chg
                idx = len(options)
                opt = {
                    "idx": idx, "c": c, "j1": j1, "j2": j2,
                    "cost": cost, "rig_t": rig_t,
                    "lex_key": (jobs[j1]["id"], jobs[j2]["id"]),
                }
                options.append(opt)
                opts_by_crew[c].append(opt)

    # Sort each crew's options by lex_key and assign rank
    for c in range(n_crews):
        opts_by_crew[c].sort(key=lambda o: o["lex_key"])
        for rank, o in enumerate(opts_by_crew[c]):
            o["rank"] = rank

    nvars = len(options)
    rows, cols, vals = [], [], []
    lb_c, ub_c = [], []
    r = 0

    # 1. Each crew picks exactly 1 option
    for c in range(n_crews):
        for o in opts_by_crew[c]:
            rows.append(r); cols.append(o["idx"]); vals.append(1.0)
        lb_c.append(1.0); ub_c.append(1.0); r += 1

    # 2. Each job covered exactly once
    for jb in range(n_jobs):
        for o in options:
            if o["j1"] == jb or o["j2"] == jb:
                rows.append(r); cols.append(o["idx"]); vals.append(1.0)
        lb_c.append(1.0); ub_c.append(1.0); r += 1

    # 3. Shared rig: at most 1 crew per integer time t
    by_t = [[] for _ in range(max_t)]
    for o in options:
        for t in o["rig_t"]:
            by_t[t].append(o["idx"])
    for t in range(max_t):
        if len(by_t[t]) > 1:
            for oi in by_t[t]:
                rows.append(r); cols.append(oi); vals.append(1.0)
            lb_c.append(-np.inf); ub_c.append(1.0); r += 1

    A = csc_matrix((vals, (rows, cols)), shape=(r, nvars))
    c_obj = np.array([float(o["cost"]) for o in options])
    integrality = np.ones(nvars, dtype=int)
    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(0, 1),
               constraints=LinearConstraint(A, lb_c, ub_c))
    assert res.success, f"Red Dispatch MILP failed: {res.message}"
    opt_cost = int(round(res.fun))
    cur_sol = [int(round(v)) for v in res.x]

    # Lexicographical tie-break in crew ID order
    rows.extend([r] * nvars)
    cols.extend(range(nvars))
    vals.extend(c_obj.tolist())
    lb_c.append(-np.inf); ub_c.append(float(opt_cost) + 1e-6); r += 1
    A2 = csc_matrix((vals, (rows, cols)), shape=(r, nvars))
    lc2 = LinearConstraint(A2, lb_c, ub_c)

    lb_v = np.zeros(nvars)
    ub_v = np.ones(nvars)
    chosen = {}
    for c in crew_order:
        # Find currently chosen option for crew c
        cur_o = [o for o in opts_by_crew[c] if cur_sol[o["idx"]] == 1][0]
        if cur_o["rank"] == 0:
            best_o = cur_o
        else:
            lex_obj = np.zeros(nvars)
            for o in opts_by_crew[c]:
                lex_obj[o["idx"]] = float(o["rank"])
            res2 = milp(c=lex_obj, integrality=integrality, bounds=Bounds(lb_v, ub_v), constraints=lc2)
            assert res2.success
            cur_sol = [int(round(v)) for v in res2.x]
            best_o = [o for o in opts_by_crew[c] if cur_sol[o["idx"]] == 1][0]
        chosen[c] = best_o
        for o in opts_by_crew[c]:
            if o["idx"] == best_o["idx"]:
                lb_v[o["idx"]] = 1.0; ub_v[o["idx"]] = 1.0
            else:
                lb_v[o["idx"]] = 0.0; ub_v[o["idx"]] = 0.0

    # Verify cost, coverage, and rig disjointness
    tot_cost = sum(chosen[c]["cost"] for c in crew_order)
    assert tot_cost == opt_cost
    cov = set()
    rig_used = set()
    parts = []
    for c in crew_order:
        o = chosen[c]
        cov.add(o["j1"]); cov.add(o["j2"])
        for t in o["rig_t"]:
            assert t not in rig_used
            rig_used.add(t)
        parts.append(f"{crews[c]['id']}:{jobs[o['j1']]['id']}>{jobs[o['j2']]['id']}")
    assert len(cov) == n_jobs
    parts.append(str(tot_cost))
    return "|".join(parts)

# ---- Solver: Parity-Coupled Permutation ----
def gf2_solve(rows_bits, rhs_bits, n_vars):
    # rows_bits: list of ints (n_vars bits), rhs_bits: list of 0/1
    # returns unique solution int (n_vars bits) or None
    M = [(rows_bits[i] | (rhs_bits[i] << n_vars)) for i in range(len(rows_bits))]
    piv_row = 0
    for col in range(n_vars):
        bit = 1 << col
        found = None
        for r in range(piv_row, len(M)):
            if M[r] & bit:
                found = r; break
        if found is None:
            return None
        M[piv_row], M[found] = M[found], M[piv_row]
        pr = M[piv_row]
        for r in range(len(M)):
            if r != piv_row and (M[r] & bit):
                M[r] ^= pr
        piv_row += 1
    sol = 0
    for col in range(n_vars):
        if (M[col] >> n_vars) & 1:
            sol |= (1 << col)
    return sol

def solve_parity_coupled_permutation(spec, data):
    import struct
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    N_p = len(probes)

    # For each output bit b in 0..31, y_b = <r_b, x> ^ c_b
    # Recover (r_b, c_b) via RANSAC over 33-bit affine GF(2) system!
    xs = [x | (1 << 32) for x, _ in probes] # bit 32 = constant 1 for bias c_b
    rng = random.Random(2026)
    rows_r = []
    bias_c = 0
    for b in range(32):
        yb = [(y >> b) & 1 for _, y in probes]
        best = None # (mismatches, r_mask, c_bit)
        for _ in range(200):
            idxs = rng.sample(range(N_p), 33)
            sol = gf2_solve([xs[i] for i in idxs], [yb[i] for i in idxs], 33)
            if sol is None:
                continue
            r_mask = sol & ((1 << 32) - 1)
            c_bit = (sol >> 32) & 1
            mm = sum(1 for i in range(N_p) if (((probes[i][0] & r_mask).bit_count() & 1) ^ c_bit) != yb[i])
            if best is None or mm < best[0]:
                best = (mm, r_mask, c_bit)
            if mm <= 3:
                break
        assert best is not None and best[0] <= 17, f"Failed bit {b}: {best}"
        rows_r.append(best[1])
        bias_c |= (best[2] << b)

    # Verify total probes with >= 1 bad bit is 17 (or small)
    # Solve R x = (y ^ bias_c) over GF(2) for each target word y
    # Check rank of R; if rank == 32 invert, if rank == 31 find kernel vector k_vec and pick ASCII solution
    M = [rows_r[i] | (1 << (32 + i)) for i in range(32)]
    piv_row = 0
    piv_cols = []
    for col in range(32):
        bit = 1 << col
        found = None
        for r in range(piv_row, 32):
            if M[r] & bit:
                found = r; break
        if found is None:
            continue
        M[piv_row], M[found] = M[found], M[piv_row]
        pr = M[piv_row]
        for r in range(32):
            if r != piv_row and (M[r] & bit):
                M[r] ^= pr
        piv_cols.append(col)
        piv_row += 1

    rank = len(piv_cols)
    assert rank in (31, 32), f"Unexpected rank {rank}"

    if rank == 32:
        inv_rows = [M[i] >> 32 for i in range(32)]
        out = bytearray()
        for y in target:
            yc = y ^ bias_c
            x = 0
            for i in range(32):
                if (inv_rows[i] & yc).bit_count() & 1:
                    x |= (1 << i)
            out.extend(struct.pack("<I", x))
        ans = out.decode('ascii')
    else:
        # Rank 31: find kernel vector and particular solution
        free_col = [c for c in range(32) if c not in piv_cols][0]
        kern = 1 << free_col
        for r, pc in enumerate(piv_cols):
            if (M[r] >> free_col) & 1:
                kern |= (1 << pc)
        out = bytearray()
        for y in target:
            yc = y ^ bias_c
            # Check consistency of row 31
            assert ((M[31] >> 32) & yc).bit_count() & 1 == 0
            x0 = 0
            for r, pc in enumerate(piv_cols):
                if ((M[r] >> 32) & yc).bit_count() & 1:
                    x0 |= (1 << pc)
            cands = [struct.pack("<I", x0), struct.pack("<I", x0 ^ kern)]
            good = [bs for bs in cands if all(32 <= b < 127 for b in bs)]
            assert len(good) == 1
            out.extend(good[0])
        ans = out.decode('ascii')

    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Clockwork Oracle: Scrambled Register Bus ----
def solve_clockwork_oracle(spec, data):
    by_name = {f["name"]: f for f in data}
    cal = by_name["calibration.json"]["json"]
    prog = by_name["program.json"]["json"]
    n_regs = cal["registers"]
    traces = cal["compound_traces"]
    prog_insns = prog["instructions"]
    term_exported = list(bytes.fromhex(prog["exported_terminal"]))

    parsed_traces = []
    opcodes_set = set()
    for tr in traces:
        bef = list(bytes.fromhex(tr["before"]))
        insns = [tuple(x) for x in tr["instructions"]]
        aft = list(bytes.fromhex(tr["exported_after"]))
        for op, a, b in insns:
            opcodes_set.add(op)
        parsed_traces.append((bef, insns, aft, sorted(aft)))
    prog_insns = [tuple(x) for x in prog_insns]
    for op, a, b in prog_insns:
        opcodes_set.add(op)

    opcodes = sorted(opcodes_set)
    assert len(opcodes) == 7
    OP_NAMES = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]

    reg_b_ops = set(opcodes)
    for _, insns, _, _ in parsed_traces:
        for op, a, b in insns:
            if b >= n_regs or a == b:
                reg_b_ops.discard(op)
    for op, a, b in prog_insns:
        if b >= n_regs or a == b:
            reg_b_ops.discard(op)

    def exec_vm(regs, insns, op_to_id):
        r = regs[:]
        for op, a, b in insns:
            oid = op_to_id[op]
            if oid == 0: r[a] ^= b
            elif oid == 1: r[a] = (r[a] + b) & 0xff
            elif oid == 2:
                s = b & 7; v = r[a]
                r[a] = ((v << s) | (v >> (8 - s))) & 0xff if s else v
            elif oid == 3:
                if b >= n_regs: return None
                r[a], r[b] = r[b], r[a]
            elif oid == 4:
                if b >= n_regs: return None
                r[a] = (r[a] + r[b]) & 0xff
            elif oid == 5: r[a] = (r[a] * (b | 1)) & 0xff
            elif oid == 6:
                if b >= n_regs: return None
                r[a] ^= r[b]
        return r

    def inv_vm(regs, insns, op_to_id):
        r = regs[:]
        for op, a, b in reversed(insns):
            oid = op_to_id[op]
            if oid == 0: r[a] ^= b
            elif oid == 1: r[a] = (r[a] - b) & 0xff
            elif oid == 2:
                s = b & 7; v = r[a]
                r[a] = ((v >> s) | (v << (8 - s))) & 0xff if s else v
            elif oid == 3: r[a], r[b] = r[b], r[a]
            elif oid == 4: r[a] = (r[a] - r[b]) & 0xff
            elif oid == 5: r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xff
            elif oid == 6: r[a] ^= r[b]
        return r

    cands = []
    for p in itertools.permutations(range(7)):
        ok = True
        for i, oid in enumerate(p):
            if oid in (3, 4, 6) and opcodes[i] not in reg_b_ops:
                ok = False; break
        if not ok:
            continue
        op_to_id = {opcodes[i]: p[i] for i in range(7)}
        outs = []
        for bef, insns, aft, aft_sorted in parsed_traces:
            r = exec_vm(bef, insns, op_to_id)
            if r is None or sorted(r) != aft_sorted:
                ok = False; break
            outs.append((r, aft))
        if not ok:
            continue
        exp_perm = []
        for e in range(n_regs):
            cs = [c for c in range(n_regs) if all(r[c] == aft[e] for r, aft in outs)]
            if len(cs) != 1:
                ok = False; break
            exp_perm.append(cs[0])
        if ok and len(set(exp_perm)) == n_regs:
            cands.append((op_to_id, exp_perm))

    assert len(cands) == 1, f"Expected 1 Clockwork Oracle candidate, got {len(cands)}"
    op_to_id, exp_perm = cands[0]
    term_canon = [0] * n_regs
    for e, c in enumerate(exp_perm):
        term_canon[c] = term_exported[e]
    init_canon = inv_vm(term_canon, prog_insns, op_to_id)
    assert exec_vm(init_canon, prog_insns, op_to_id) == term_canon

    init_hex = bytes(init_canon).hex()
    exp_str = ",".join(map(str, exp_perm))
    op_str = ",".join(f"{op}:{OP_NAMES[op_to_id[op]]}" for op in opcodes)
    return f"{init_hex}|{exp_str}|{op_str}"

# ---- Solver: Field of Mirrors ----
def solve_field_of_mirrors(spec, data):
    import sympy
    by_name = {f["name"]: f for f in data}
    bench = by_name["bench.json"]["json"]
    mir = by_name["mirrors.json"]["json"]

    # 1. Find prime in prime_interval
    lo, hi = bench["prime_interval"]
    rtests = bench["register_tests"]
    rfaults = bench["register_faults"]
    primes_ok = []
    for cand_p in sympy.primerange(lo, hi + 1):
        bad = 0
        for a, b, c, res in rtests:
            if (a * b + c) % cand_p != res:
                bad += 1
                if bad > rfaults:
                    break
        if bad == rfaults:
            primes_ok.append(cand_p)
    assert len(primes_ok) == 1, f"Expected 1 prime, got {primes_ok}"
    p = primes_ok[0]

    # 2. Recover affine tag relabeling: tag = (gain * x + bias) mod p
    tcal = bench["tag_calibration"]
    tfaults = bench["tag_faults"]
    cnt = Counter()
    for i in range(len(tcal)):
        x1, t1 = tcal[i]
        for k in range(i + 1, len(tcal)):
            x2, t2 = tcal[k]
            dx = (x1 - x2) % p
            if dx != 0:
                g = ((t1 - t2) * pow(dx, p - 2, p)) % p
                if g != 0:
                    b = (t1 - g * x1) % p
                    cnt[(g, b)] += 1
    (gain, bias), _ = cnt.most_common(1)[0]
    bad_t = sum(1 for x, t in tcal if (gain * x + bias) % p != t)
    assert bad_t == tfaults, f"Tag faults {bad_t} != {tfaults}"
    inv_gain = pow(gain, p - 2, p)

    # 3. Unmap mirror rows to actual x
    deg = mir["degree"]
    corr_pairs = mir["corrupted_pairs"]
    pts = [] # (x, u, v, s=(u+v)%p, m=(u*v)%p)
    for row in mir["rows"]:
        x = ((row["tag"] - bias) * inv_gain) % p
        u, v = row["pair"]
        pts.append((x, u % p, v % p, (u + v) % p, (u * v) % p))

    def eval_poly(coeffs, x):
        val = 0
        for c in reversed(coeffs):
            val = (val * x + c) % p
        return val

    # Recover S(x) = P(x) + Q(x) (degree <= deg) via RANSAC
    rng = random.Random(888)
    S_poly = None
    clean_pts = None
    bad_xs = None
    for _ in range(50000):
        samp = rng.sample(pts, deg + 1)
        A = []
        b_v = []
        for x, _, _, s, _ in samp:
            row = []
            xp = 1
            for _k in range(deg + 1):
                row.append(xp)
                xp = (xp * x) % p
            A.append(row)
            b_v.append(s)
        sol = gauss_mod(A, b_v, p)
        if sol is None:
            continue
        cl = []
        bd = []
        for pt in pts:
            if eval_poly(sol, pt[0]) == pt[3]:
                cl.append(pt)
            else:
                bd.append(pt)
        if len(bd) == corr_pairs:
            S_poly = sol
            clean_pts = cl
            bad_xs = sorted(pt[0] for pt in bd)
            break
    assert S_poly is not None, "Failed to recover S(x)!"

    # Interpolate M(x) = P(x) * Q(x) (degree 2*deg) from first 2*deg + 1 clean points
    assert len(clean_pts) >= 2 * deg + 1
    A_m = []
    b_m = []
    for x, _, _, _, m in clean_pts[:2 * deg + 1]:
        row = []
        xp = 1
        for _k in range(2 * deg + 1):
            row.append(xp)
            xp = (xp * x) % p
        A_m.append(row)
        b_m.append(m)
    M_poly = gauss_mod(A_m, b_m, p)
    assert M_poly is not None
    # Verify all clean points match M(x) and all bad points disagree on M(x)
    for pt in clean_pts:
        assert eval_poly(M_poly, pt[0]) == pt[4]
    for pt in pts:
        if pt[0] in set(bad_xs):
            assert eval_poly(M_poly, pt[0]) != pt[4]

    # Compute D(x) = S(x)^2 - 4*M(x) mod p (degree 2*deg)
    D = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for k in range(deg + 1):
            D[i + k] = (D[i + k] + S_poly[i] * S_poly[k]) % p
    for i in range(2 * deg + 1):
        D[i] = (D[i] - 4 * M_poly[i]) % p
    assert D[2 * deg] != 0, "Leading coeff of P-Q is zero!"

    # Polynomial square root R(x) of D(x) mod p
    r_lead = sympy.sqrt_mod(D[2 * deg], p)
    assert r_lead is not None
    R = [0] * (deg + 1)
    R[deg] = r_lead
    inv2r = pow((2 * r_lead) % p, p - 2, p)
    for k in range(deg - 1, -1, -1):
        # Coeff of x^{deg + k} in R^2 is 2*R[deg]*R[k] + sum_{j=k+1}^{deg-1} R[j]*R[deg+k-j]
        acc = 0
        for j in range(k + 1, deg):
            acc = (acc + R[j] * R[deg + k - j]) % p
        R[k] = ((D[deg + k] - acc) * inv2r) % p

    # Verify R^2 == D
    R2 = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for k in range(deg + 1):
            R2[i + k] = (R2[i + k] + R[i] * R[k]) % p
    assert R2 == D, "Polynomial sqrt failed!"

    inv2 = pow(2, p - 2, p)
    P_poly = [((S_poly[i] + R[i]) * inv2) % p for i in range(deg + 1)]
    Q_poly = [((S_poly[i] - R[i]) * inv2) % p for i in range(deg + 1)]

    # Verify clean points
    for x, u, v, _, _ in clean_pts:
        ep = eval_poly(P_poly, x)
        eq = eval_poly(Q_poly, x)
        assert sorted([ep, eq]) == sorted([u, v])

    v1, v2 = (P_poly, Q_poly) if P_poly < Q_poly else (Q_poly, P_poly)
    return f"{p},{gain},{bias}|{','.join(map(str, v1))}|{','.join(map(str, v2))}|{','.join(map(str, bad_xs))}"

# ---- Solver: Sequence Alignment ----
def solve_sequence_alignment(spec, data):
    j = data[0]["json"]
    s1 = j["first"]
    s2 = j["second"]
    sub = j["substitution"]
    dele = j["deletion"]
    ins = j["insertion"]
    n, m = len(s1), len(s2)

    # Backward DP: dp[i][j] = min cost to align s1[i:] with s2[j:]
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        dp[i][m] = dp[i + 1][m] + dele[s1[i]]
    for k in range(m - 1, -1, -1):
        dp[n][k] = dp[n][k + 1] + ins[s2[k]]
    for i in range(n - 1, -1, -1):
        a = s1[i]
        da = dele[a]
        sub_a = sub[a]
        dp_i = dp[i]
        dp_ip1 = dp[i + 1]
        for k in range(m - 1, -1, -1):
            b = s2[k]
            v1 = da + dp_ip1[k]
            v2 = ins[b] + dp_i[k + 1]
            v3 = sub_a[b] + dp_ip1[k + 1]
            best = v1 if v1 < v2 else v2
            if v3 < best:
                best = v3
            dp_i[k] = best

    # Forward lexicographical reconstruction: 'D' < 'I' < 'M'
    ops = []
    i = k = 0
    while i < n or k < m:
        cur = dp[i][k]
        if i < n and dele[s1[i]] + dp[i + 1][k] == cur:
            ops.append("D")
            i += 1
        elif k < m and ins[s2[k]] + dp[i][k + 1] == cur:
            ops.append("I")
            k += 1
        else:
            assert i < n and k < m and sub[s1[i]][s2[k]] + dp[i + 1][k + 1] == cur
            ops.append("M")
            i += 1
            k += 1

    # Verify cost
    cost = 0
    ii = kk = 0
    for op in ops:
        if op == "D": cost += dele[s1[ii]]; ii += 1
        elif op == "I": cost += ins[s2[kk]]; kk += 1
        else: cost += sub[s1[ii]][s2[kk]]; ii += 1; kk += 1
    assert ii == n and kk == m and cost == dp[0][0]
    return f"{dp[0][0]}|{''.join(ops)}"

# ---- Solver: Quiet Carrier: Overlapping Frames ----
def solve_quiet_carrier(spec, data):
    import struct, zlib
    by_name = {f["name"]: f for f in data}
    rec = by_name["receiver.json"]["json"]
    pilot = np.frombuffer(base64.b64decode(by_name["pilot.i16"]["base64"]), dtype='<i2')
    cap = np.frombuffer(base64.b64decode(by_name["capture.i16"]["base64"]), dtype='<i2').astype(np.float64)

    # 1. Infer base and extra_period from pilot run lengths
    runs = []
    cur_s = 1 if pilot[0] >= 0 else -1
    cnt = 0
    for v in pilot:
        s = 1 if v >= 0 else -1
        if s == cur_s:
            cnt += 1
        else:
            runs.append(cnt)
            cur_s = s
            cnt = 1
    runs.append(cnt)
    base = min(runs)
    extra_1based = [i + 1 for i, r in enumerate(runs) if r == base + 1]
    assert extra_1based, "No extra period found in pilot!"
    extra_p = extra_1based[0]
    assert base in rec["base_candidates"] and extra_p in rec["extra_period_candidates"]
    assert all(x % extra_p == 0 for x in extra_1based)

    sync_str = rec["sync"]
    sync_bits = [int(c) for c in sync_str]
    sync_bip = np.array([1.0 if b == 1 else -1.0 for b in sync_bits])
    n_sync = len(sync_bits)
    payload_bytes = rec["payload_bytes"]
    n_words = payload_bytes * 2 # nibbles -> Hamming(7,4) codewords
    n_payload_bits = n_words * 7
    total_bits = n_sync + n_payload_bits
    chip_cands = np.array(rec["chip_candidates"], dtype=np.float64) # (K, C)
    K, C = chip_cands.shape
    total_chips = total_bits * C

    # Precompute sample offsets for all chips in a frame using cumulative sum
    chip_lens = np.full(total_chips, base, dtype=np.int64)
    chip_lens[extra_p - 1 :: extra_p] = base + 1
    chip_starts = np.zeros(total_chips + 1, dtype=np.int64)
    np.cumsum(chip_lens, out=chip_starts[1:])
    frame_len = int(chip_starts[-1])

    # Precompute prefix sum of capture for O(1) chip sums!
    csum = np.zeros(len(cap) + 1, dtype=np.float64)
    np.cumsum(cap, out=csum[1:])

    # Search start in start_interval and code in chip_cands using sync correlation
    s_lo, s_hi = rec["start_interval"]
    sync_chips = n_sync * C
    sync_st = chip_starts[:sync_chips]
    sync_en = chip_starts[1 : sync_chips + 1]

    # Collect top (score, start, code_idx, polarity)
    hits = []
    for st in range(s_lo, min(s_hi + 1, len(cap) - frame_len + 1)):
        # Sum samples per chip for sync
        cvals = (csum[st + sync_en] - csum[st + sync_st]).reshape((n_sync, C))
        # Dot with all K codes -> (K, n_sync)
        dots = chip_cands @ cvals.T # (K, n_sync)
        # Check correlation with sync_bip
        corrs = dots @ sync_bip # (K,)
        for ki in range(K):
            val = corrs[ki]
            hits.append((abs(val), st, ki, 1 if val >= 0 else -1))

    hits.sort(reverse=True)

    # Try top candidates (both overlapping frames should be right at the top!)
    for _, st, ki, pol in hits[:40]:
        code = chip_cands[ki]
        # Despread full frame
        all_cvals = (csum[st + chip_starts[1:]] - csum[st + chip_starts[:-1]]).reshape((total_bits, C))
        bit_soft = (all_cvals @ code) * pol
        bits = (bit_soft > 0).astype(int)
        # Check sync match
        if not np.array_equal(bits[:n_sync], sync_bits):
            continue
        pbits = bits[n_sync:]
        # Deinterleave column-major: pbits shaped (7, n_words) -> transpose to (n_words, 7)
        words = pbits.reshape((7, n_words)).T
        nibbles = [hamming74_decode(w.tolist()) for w in words]
        raw = bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, n_words, 2))
        msg_bytes = raw[:-4]
        exp_crc = struct.unpack(">I", raw[-4:])[0]
        if (zlib.crc32(msg_bytes) & 0xffffffff) == exp_crc:
            try:
                return msg_bytes.decode('ascii')
            except UnicodeDecodeError:
                pass
    raise RuntimeError("Failed to decode Quiet Carrier!")

# ---- Solver: Mixed Radix ----
def solve_mixed_radix(spec, data):
    j = data[0]["json"]
    bases = j["bases"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    D = len(bases)

    def to_mixed(n):
        ds = []
        for b in bases:
            ds.append(n % b)
            n //= b
        return ds

    def from_mixed(ds):
        val = 0
        mult = 1
        for d, b in zip(ds, bases):
            val += d * mult
            mult *= b
        return val

    can_probes = [(to_mixed(n), exp) for n, exp in probes]
    # Recover perm: exp[e] == can[perm[e]]
    perm = []
    for e in range(D):
        cands = [c for c in range(D) if all(exp[e] == can[c] for can, exp in can_probes)]
        assert len(cands) == 1, f"Ambiguous mixed radix slot {e}: {cands}"
        perm.append(cands[0])
    assert len(set(perm)) == D

    can_t = [0] * D
    for e in range(D):
        can_t[perm[e]] = target[e]
    ans = str(from_mixed(can_t))
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Feedback Cell ----
def solve_feedback_cell(spec, data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    inputs = j["inputs"]
    terminal = j["terminal"]
    ans_sha = j.get("answer_sha256")

    # S_next = a * S + b * inp (mod p)
    votes = Counter()
    for i in range(len(probes)):
        s1, u1, y1 = probes[i]
        for k in range(i + 1, len(probes)):
            s2, u2, y2 = probes[k]
            det = (s1 * u2 - s2 * u1) % p
            if det == 0:
                continue
            inv_d = pow(det, p - 2, p)
            a = ((y1 * u2 - y2 * u1) * inv_d) % p
            b = ((s1 * y2 - s2 * y1) * inv_d) % p
            votes[(a, b)] += 1
    (a, b), _ = votes.most_common(1)[0]
    assert a != 0
    inv_a = pow(a, p - 2, p)

    s = terminal
    for u in reversed(inputs):
        s = ((s - b * u) * inv_a) % p

    # Forward verify
    chk = s
    for u in inputs:
        chk = (a * chk + b * u) % p
    assert chk == terminal

    ans = str(s)
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Composite Register ----
def solve_composite_register(spec, data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    D = len(probes[0][0])

    rng = random.Random(257)
    M_mat = [[0] * D for _ in range(D)]
    b_vec = [0] * D
    for ch in range(D):
        best = None
        for _ in range(500):
            samp = rng.sample(probes, D + 1)
            A = [x + [1] for x, _ in samp]
            rhs = [y[ch] for _, y in samp]
            sol = gauss_mod(A, rhs, p)
            if sol is None:
                continue
            mm = sum(1 for x, y in probes if (sum(sol[k] * x[k] for k in range(D)) + sol[D]) % p != y[ch])
            if best is None or mm < best[0]:
                best = (mm, sol)
            if mm <= 1:
                break
        assert best is not None and best[0] <= 5
        M_mat[ch] = best[1][:D]
        b_vec[ch] = best[1][D]

    M_inv = mat_inv_mod(M_mat, p)
    assert M_inv is not None
    vals = []
    for y in target:
        yb = [(y[r] - b_vec[r]) % p for r in range(D)]
        x = [sum(M_inv[r][c] * yb[c] for c in range(D)) % p for r in range(D)]
        vals.extend(x)
    while vals and vals[-1] == 0:
        vals.pop()
    ans = bytes(vals).decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Congruence Matrix ----
def solve_congruence_matrix(spec, data):
    from sympy.ntheory.modular import crt
    j = data[0]["json"]
    tables = j["tables"]
    ans_sha = j.get("answer_sha256")
    K = len(tables[0]["rows"][0]) - 1

    moduli = []
    residues_per_var = [[] for _ in range(K)]
    rng = random.Random(1009)
    for tbl in tables:
        p = tbl["p"]
        rows = tbl["rows"]
        found = None
        for _ in range(5000):
            samp = rng.sample(rows, K)
            A = [r[:K] for r in samp]
            rhs = [r[K] for r in samp]
            sol = gauss_mod(A, rhs, p)
            if sol is None:
                continue
            bad = sum(1 for r in rows if sum(r[i] * sol[i] for i in range(K)) % p != r[K] % p)
            if bad == 3:
                found = sol
                break
        assert found is not None, f"Failed Congruence Matrix for p={p}"
        moduli.append(p)
        for i in range(K):
            residues_per_var[i].append(found[i])

    out = []
    for i in range(K):
        val, mod = crt(moduli, residues_per_var[i])
        out.append(int(val))
    ans = ",".join(map(str, out))
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Drift Register ----
def solve_drift_register(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    cal = j["calibration"]
    events = j["events"]
    gains = j["gain_options"]
    b_lo, b_hi = j["bias_bounds"]
    p_lo, p_hi = j["step_period_bounds"]
    bad_per = j["bad_per_device"]

    by_dev = defaultdict(list)
    for row in cal:
        by_dev[row["device"]].append((row["reference"], row["raw"]))

    devs = sorted(by_dev.keys())
    params = {}
    for dev in devs:
        rows = by_dev[dev]
        found = []
        for g in gains:
            for per in range(p_lo, p_hi + 1):
                cnt = Counter(raw - g * t - (t // per) for t, raw in rows)
                bias, votes = cnt.most_common(1)[0]
                if b_lo <= bias <= b_hi and (len(rows) - votes) == bad_per:
                    found.append((g, bias, per))
        assert len(found) == 1, f"Device {dev} params: {found}"
        params[dev] = found[0]

    # Recover exact integer time t for each event via binary search
    def fwd(t, g, bias, per):
        return g * t + bias + (t // per)

    ev_times = []
    for ev in events:
        g, bias, per = params[ev["device"]]
        raw = ev["raw"]
        # Rough estimate: raw ~ t * (g + 1/per) + bias
        est = int((raw - bias) / (g + 1.0 / per))
        lo, hi = est - 100, est + 100
        while fwd(lo, g, bias, per) > raw:
            lo -= 1000
        while fwd(hi, g, bias, per) < raw:
            hi += 1000
        while lo <= hi:
            mid = (lo + hi) // 2
            val = fwd(mid, g, bias, per)
            if val == raw:
                t_rec = mid
                break
            elif val < raw:
                lo = mid + 1
            else:
                hi = mid - 1
        else:
            raise RuntimeError(f"Could not invert event {ev}")
        ev_times.append((t_rec, ev["id"]))

    ev_times.sort()
    # Check distinct times
    assert len(set(t for t, _ in ev_times)) == len(ev_times)
    ev_str = ",".join(eid for _, eid in ev_times)
    cal_str = ";".join(f"{dev}:{params[dev][0]},{params[dev][1]},{params[dev][2]}" for dev in devs)
    return f"{ev_str}|{cal_str}"

# ---- Solver: Weighted Syntax ----
def solve_weighted_syntax(spec, data):
    j = data[0]["json"]
    syms = j["symbols"]
    terms = j["terminals"]
    leaf_costs = j["leaf_costs"]
    rules = j["rules"]
    root = j["root"]
    N = len(terms)

    # dp[i][length][sym] = (min_cost, best_str)
    INF = 10**18
    dp = [[{s: (INF, "") for s in syms} for _ in range(N + 1)] for _ in range(N)]

    for i in range(N):
        t = terms[i]
        for s in syms:
            dp[i][1][s] = (leaf_costs[s][t], f"{s}({t})")

    for length in range(2, N + 1):
        for i in range(N - length + 1):
            cell = dp[i][length]
            for split in range(1, length):
                left_d = dp[i][split]
                right_d = dp[i + split][length - split]
                for parent, ls, rs, rc in rules:
                    lc, lstr = left_d[ls]
                    if lc >= INF:
                        continue
                    r_cost, rstr = right_d[rs]
                    if r_cost >= INF:
                        continue
                    tot = rc + lc + r_cost
                    cur_c, cur_s = cell[parent]
                    if tot < cur_c:
                        cell[parent] = (tot, f"{parent}({lstr},{rstr})")
                    elif tot == cur_c:
                        cand_s = f"{parent}({lstr},{rstr})"
                        if cand_s < cur_s:
                            cell[parent] = (tot, cand_s)

    opt_cost, opt_tree = dp[0][N][root]
    assert opt_cost < INF
    return f"{opt_cost}|{opt_tree}"

# ---- Solver: Carry Cipher ----
def solve_carry_cipher(spec, data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")

    # y[0] = a*x[0] + (b + S0) mod p
    votes_ac0 = Counter()
    for i in range(len(probes)):
        x1, y1 = probes[i][0][0], probes[i][1][0]
        for k in range(i + 1, len(probes)):
            x2, y2 = probes[k][0][0], probes[k][1][0]
            dx = (x1 - x2) % p
            if dx != 0:
                a = ((y1 - y2) * pow(dx, p - 2, p)) % p
                if a != 0:
                    c0 = (y1 - a * x1) % p
                    votes_ac0[(a, c0)] += 1
    (a, c0), _ = votes_ac0.most_common(1)[0]

    # y[1] = a*x[1] + 5*x[0] + y[0] + (b + 3*S0) mod p
    votes_c1 = Counter()
    for xs, ys in probes:
        c1 = (ys[1] - a * xs[1] - 5 * xs[0] - ys[0]) % p
        votes_c1[c1] += 1
    c1, _ = votes_c1.most_common(1)[0]

    S0 = ((c1 - c0) * pow(2, p - 2, p)) % p
    b = (c0 - S0) % p

    # Verify probes
    for xs, ys in probes:
        S = S0
        for x, y in zip(xs, ys):
            assert (a * x + b + S) % p == y
            S = (3 * S + 5 * x + y) % p

    # Decrypt target
    inv_a = pow(a, p - 2, p)
    S = S0
    out = []
    for y in target:
        x = ((y - b - S) * inv_a) % p
        out.append(x)
        S = (3 * S + 5 * x + y) % p

    ans = bytes(out).decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Phantom Choir: Detuned Pilot ----
def read_wav_stereo_diff(raw_bytes):
    import io, wave
    with wave.open(io.BytesIO(raw_bytes), 'rb') as w:
        sr = w.getframerate()
        nch = w.getnchannels()
        sw = w.getsampwidth()
        nf = w.getnframes()
        frames = w.readframes(nf)
    assert nch == 2 and sw == 2
    arr = np.frombuffer(frames, dtype='<i2').reshape((-1, 2)).astype(np.float64)
    return sr, arr[:, 0] - arr[:, 1]

def solve_phantom_choir(spec, data):
    import zlib
    by_name = {f["name"]: f for f in data}
    card = by_name["receiver-card.json"]["json"]
    sr_p, p_diff = read_wav_stereo_diff(base64.b64decode(by_name["pilot.wav"]["base64"]))
    sr_r, r_diff = read_wav_stereo_diff(base64.b64decode(by_name["receiver.wav"]["base64"]))
    assert sr_p == sr_r
    sr = sr_p

    # Extract two bursts from pilot differential signal
    nz_p = np.where(np.abs(p_diff) > 10)[0]
    breaks = np.where(np.diff(nz_p) > 10)[0]
    starts = np.concatenate([[nz_p[0]], nz_p[breaks + 1]])
    ends = np.concatenate([nz_p[breaks], [nz_p[-1]]])
    d_list = [int(e - s + 1) for s, e in zip(starts, ends)]
    assert len(d_list) == 2, f"Expected 2 pilot bursts, got {d_list}"
    nom_d = card["nominal_pilot_samples"]
    alpha = d_list[0] / nom_d[0]
    assert abs(d_list[1] / nom_d[1] - alpha) < 1e-6

    alphabet = card["alphabet"]
    low_f = np.array([f / alpha for f in card["low_nominal_hz"]], dtype=np.float64)
    high_f = np.array([f / alpha for f in card["high_nominal_hz"]], dtype=np.float64)
    sync_str = card["sync"]
    n_payload = card["payload_symbols"]
    total_syms = len(sync_str) + n_payload + 7
    s_lo, s_hi = card["start_interval"]

    def detect_sym(seg):
        L = len(seg)
        t = np.arange(L, dtype=np.float64) / sr
        sw = seg * np.hanning(L)
        ang_l = -2.0 * np.pi * low_f[:, None] * t[None, :]
        ml = np.hypot(np.cos(ang_l) @ sw, np.sin(ang_l) @ sw)
        row = int(np.argmax(ml))
        ang_h = -2.0 * np.pi * high_f[:, None] * t[None, :]
        mh = np.hypot(np.cos(ang_h) @ sw, np.sin(ang_h) @ sw)
        col = int(np.argmax(mh))
        return alphabet[row * len(high_f) + col]

    nz_r = np.where(np.abs(r_diff) > 10)[0]
    first_nz = int(nz_r[0])
    last_nz = int(nz_r[-1])
    active_len = last_nz - first_nz + 1

    configs = []
    for d0, d1 in [(d_list[0], d_list[1]), (d_list[1], d_list[0])]:
        exp_len = ((total_syms + 1) // 2) * d0 + (total_syms // 2) * d1
        configs.append((abs(exp_len - active_len), d0, d1))
    configs.sort()

    for _, d0, d1 in configs:
        cand_starts = [first_nz] + [first_nz + off for off in (-2, -1, 1, 2, -4, 4) if s_lo <= first_nz + off <= s_hi]
        for st_pos in cand_starts:
            pos = st_pos
            ok = True
            for i, exp_ch in enumerate(sync_str):
                dur = d0 if (i % 2 == 0) else d1
                if pos + dur > len(r_diff):
                    ok = False; break
                m = max(1, dur // 10)
                if detect_sym(r_diff[pos + m : pos + dur - m]) != exp_ch:
                    ok = False; break
                pos += dur
            if not ok:
                continue
            syms = []
            for i in range(len(sync_str), total_syms):
                dur = d0 if (i % 2 == 0) else d1
                if pos + dur > len(r_diff):
                    ok = False; break
                m = max(1, dur // 10)
                syms.append(detect_sym(r_diff[pos + m : pos + dur - m]))
                pos += dur
            if not ok:
                continue
            payload = "".join(syms[:n_payload])
            crc_str = "".join(syms[n_payload:])
            crc_val = 0
            for ch in crc_str:
                crc_val = crc_val * len(alphabet) + alphabet.index(ch)
            if (zlib.crc32(payload.encode('ascii')) & 0xffffffff) == crc_val:
                return payload
    raise RuntimeError("Failed to decode Phantom Choir!")

# ---- GF(2^8) helper (mod 0x11b) ----
def gf256_mul(a, b):
    res = 0
    while b:
        if b & 1:
            res ^= a
        a <<= 1
        if a & 0x100:
            a ^= 0x11b
        b >>= 1
    return res

GF256_INV = [0] * 256
for _x in range(1, 256):
    # x^254 = x^{-1} in GF(2^8)
    _r, _b, _e = 1, _x, 254
    while _e:
        if _e & 1: _r = gf256_mul(_r, _b)
        _b = gf256_mul(_b, _b)
        _e >>= 1
    GF256_INV[_x] = _r

def gauss_gf256(A, b):
    k = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(k):
        piv = None
        for r in range(col, k):
            if M[r][col] != 0:
                piv = r; break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = GF256_INV[M[col][col]]
        rc = M[col]
        for j in range(col, k + 1):
            rc[j] = gf256_mul(rc[j], inv)
        for r in range(k):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                rr = M[r]
                for j in range(col, k + 1):
                    rr[j] ^= gf256_mul(fac, rc[j])
    return [M[i][k] for i in range(k)]

def mat_inv_gf256(M_in):
    n = len(M_in)
    A = [row[:] + [1 if i == j else 0 for j in range(n)] for i, row in enumerate(M_in)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if A[r][col] != 0:
                piv = r; break
        if piv is None:
            return None
        A[col], A[piv] = A[piv], A[col]
        inv = GF256_INV[A[col][col]]
        for j in range(2 * n):
            A[col][j] = gf256_mul(A[col][j], inv)
        for r in range(n):
            if r != col and A[r][col] != 0:
                fac = A[r][col]
                for j in range(2 * n):
                    A[r][j] ^= gf256_mul(fac, A[col][j])
    return [row[n:] for row in A]

# ---- Solver: Extension Field Bus ----
def solve_extension_field_bus(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    D = len(probes[0][0])

    rng = random.Random(256)
    M_mat = [[0] * D for _ in range(D)]
    b_vec = [0] * D
    for ch in range(D):
        best = None
        for _ in range(1000):
            samp = rng.sample(probes, D + 1)
            A = [x + [1] for x, _ in samp]
            rhs = [y[ch] for _, y in samp]
            sol = gauss_gf256(A, rhs)
            if sol is None:
                continue
            mm = 0
            for x, y in probes:
                val = sol[D]
                for k in range(D):
                    val ^= gf256_mul(sol[k], x[k])
                if val != y[ch]:
                    mm += 1
            if best is None or mm < best[0]:
                best = (mm, sol)
            if mm <= 2:
                break
        assert best is not None and best[0] <= 11
        M_mat[ch] = best[1][:D]
        b_vec[ch] = best[1][D]

    M_inv = mat_inv_gf256(M_mat)
    assert M_inv is not None
    vals = []
    for y in target:
        yb = [y[r] ^ b_vec[r] for r in range(D)]
        for r in range(D):
            v = 0
            for c in range(D):
                v ^= gf256_mul(M_inv[r][c], yb[c])
            vals.append(v)
    while vals and vals[-1] == 0:
        vals.pop()
    ans = bytes(vals).decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Numbered Shares ----
def solve_numbered_shares(spec, data):
    j = data[0]["json"]
    p = j["p"]
    shares = j["shares"]
    ans_sha = j.get("answer_sha256")

    pos_map = {((x * x + 17 * x + 9) % p, (x * x * x + 3 * x) % p): x for x in range(1, 101)}
    pts = []
    for f1, f2, y in shares:
        x = pos_map[(f1 % p, f2 % p)]
        pts.append((x, y % p))

    deg = 11
    def eval_p(coeffs, x):
        v = 0
        for c in reversed(coeffs):
            v = (v * x + c) % p
        return v

    rng = random.Random(1111)
    for _ in range(50000):
        samp = rng.sample(pts, deg + 1)
        A = []
        rhs = []
        for x, y in samp:
            row = []
            xp = 1
            for _k in range(deg + 1):
                row.append(xp)
                xp = (xp * x) % p
            A.append(row)
            rhs.append(y)
        sol = gauss_mod(A, rhs, p)
        if sol is None:
            continue
        bad = sum(1 for x, y in pts if eval_p(sol, x) != y)
        if bad == 9:
            ans = ",".join(map(str, sol))
            if ans_sha:
                if hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha:
                    return ans
            else:
                return ans
    raise RuntimeError("Failed to solve Numbered Shares!")

# ---- Solver: Overlapping Export ----
def solve_overlapping_export(spec, data):
    import re
    j = data[0]["json"]
    records = j["records"]
    indices = j["indices"]
    ans_sha = j.get("answer_sha256")
    m = re.search(r'(\d+)-cell source', spec)
    N = int(m.group(1)) if m else 101

    # Try both cyclic-left-rotation conventions (unrot[(i+rot)%L] = frag[i] vs unrot[(i-rot)%L] = frag[i])
    for sign in (1, -1):
        src = [None] * N
        ok = True
        for start, rot, frag in records:
            L = len(frag)
            for idx, val in enumerate(frag):
                orig_off = (idx + sign * rot) % L
                gpos = (start + orig_off) % N
                if src[gpos] is not None and src[gpos] != val:
                    ok = False; break
                src[gpos] = val
            if not ok:
                break
        if ok and all(src[i] is not None for i in indices):
            ans = ",".join(str(src[i]) for i in indices)
            if ans_sha:
                if hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha:
                    return ans
            else:
                return ans
    raise RuntimeError("Failed to solve Overlapping Export!")

# ---- Helper: C++ solver for Locked Circuit: Clockwork Labyrinth ----
LAB_CPP = r'''
#include <bits/stdc++.h>
#include <cassert>
using namespace std;

int H, W, TL;
string grid[64];

// State packing:
// cell: r*W + c (0 .. H*W-1)
// kd: 0..26 (base 3 for each of a/A, b/B, c/C: 0=none, 1=has key, 2=door opened)
// sw: 0..15 (4 switch bits: bit0='1', bit1='2', bit2='3', bit3='4')
// mod5: 0..4
// total states = H*W * 27 * 16 * 5

inline int enc(int r, int c, int kd, int sw, int m5) {
    return ((((r * W + c) * 27 + kd) * 16 + sw) * 5 + m5);
}

const int DR[5] = {1, 0, 0, -1, 0};
const int DC[5] = {0, -1, 1, 0, 0};
const char MV[5] = {'D', 'L', 'R', 'U', 'W'};
const int POW3[3] = {1, 3, 9};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cin >> H >> W >> TL;
    int sr = -1, sc = -1, xr = -1, xc = -1;
    for (int r = 0; r < H; r++) {
        cin >> grid[r];
        for (int c = 0; c < W; c++) {
            if (grid[r][c] == 'S') { sr = r; sc = c; }
            if (grid[r][c] == 'X') { xr = r; xc = c; }
        }
    }

    int NST = H * W * 27 * 16 * 5;
    const int INF = 1e9;
    vector<int> dist(NST, INF);
    vector<vector<int>> buckets(TL + 1);

    int start_st = enc(sr, sc, 0, 0, 0);
    dist[start_st] = 0;
    buckets[0].push_back(start_st);

    // Precompute transition helper
    auto step_move = [&](int st, int t, int mv, int &nst, int &nt) -> bool {
        int tmp = st;
        int m5 = tmp % 5; tmp /= 5;
        int sw = tmp % 16; tmp /= 16;
        int kd = tmp % 27; tmp /= 27;
        int c = tmp % W;
        int r = tmp / W;

        if (mv == 4) { // Wait W
            nt = t + 1;
            if (nt > TL) return false;
            nst = enc(r, c, kd, sw, nt % 5);
            return true;
        }
        int nr = r + DR[mv];
        int nc = c + DC[mv];
        if (nr < 0 || nr >= H || nc < 0 || nc >= W) return false;
        char ch = grid[nr][nc];
        if (ch == '#') return false;
        int cost = (ch == '~') ? 3 : 1;
        nt = t + cost;
        if (nt > TL) return false;

        int nkd = kd;
        int nsw = sw;
        if (ch == '!') {
            if (sw != 15) return false;
        } else if (ch == '%') {
            if ((sw & 5) != 5) return false;
        } else if (ch == '?') {
            int nm5 = nt % 5;
            if (nm5 != 0 && nm5 != 1) return false;
        } else if (ch >= 'a' && ch <= 'c') {
            int k = ch - 'a';
            int st_k = (kd / POW3[k]) % 3;
            if (st_k == 0) nkd += POW3[k]; // 0 -> 1
        } else if (ch >= 'A' && ch <= 'C') {
            int k = ch - 'A';
            int st_k = (kd / POW3[k]) % 3;
            if (st_k == 0) return false;
            if (st_k == 1) nkd += POW3[k]; // 1 -> 2
        } else if (ch >= '1' && ch <= '4') {
            int b = ch - '1';
            nsw ^= (1 << b);
        } else if (ch == 'X') {
            if (kd != 26 || sw != 15) return false;
        }
        nst = enc(nr, nc, nkd, nsw, nt % 5);
        return true;
    };

    int best_t = INF;
    for (int t = 0; t <= TL; t++) {
        if (t > best_t) break;
        for (int idx = 0; idx < (int)buckets[t].size(); idx++) {
            int u = buckets[t][idx];
            if (dist[u] != t) continue;
            // Check goal
            int tmp = u / 5;
            int sw = tmp % 16; tmp /= 16;
            int kd = tmp % 27; tmp /= 27;
            int c = tmp % W;
            int r = tmp / W;
            if (r == xr && c == xc && kd == 26 && sw == 15) {
                best_t = t;
                continue;
            }
            for (int mv = 0; mv < 5; mv++) {
                int v, nt;
                if (step_move(u, t, mv, v, nt)) {
                    if (nt < dist[v]) {
                        dist[v] = nt;
                        buckets[nt].push_back(v);
                    }
                }
            }
        }
    }

    if (best_t == INF) {
        cout << "NO_SOLUTION\n";
        return 0;
    }

    // Backward reachability on shortest-path DAG
    vector<uint8_t> can_reach(NST, 0);
    int goal_st = enc(xr, xc, 26, 15, best_t % 5);
    can_reach[goal_st] = 1;

    // Group states with dist <= best_t by dist
    vector<vector<int>> by_d(best_t + 1);
    for (int st = 0; st < NST; st++) {
        if (dist[st] <= best_t) by_d[dist[st]].push_back(st);
    }
    for (int t = best_t - 1; t >= 0; t--) {
        for (int u : by_d[t]) {
            for (int mv = 0; mv < 5; mv++) {
                int v, nt;
                if (step_move(u, t, mv, v, nt)) {
                    if (nt == dist[v] && can_reach[v]) {
                        can_reach[u] = 1;
                        break;
                    }
                }
            }
        }
    }

    assert(can_reach[start_st]);
    string path;
    int cur = start_st;
    int cur_t = 0;
    while (cur != goal_st) {
        bool moved = false;
        for (int mv = 0; mv < 5; mv++) {
            int v, nt;
            if (step_move(cur, cur_t, mv, v, nt)) {
                if (nt == dist[v] && can_reach[v]) {
                    path.push_back(MV[mv]);
                    cur = v;
                    cur_t = nt;
                    moved = true;
                    break;
                }
            }
        }
        assert(moved);
    }

    cout << best_t << "|" << path << "\n";
    return 0;
}
'''

LAB_BIN = os.path.join(SCRATCH, "lab_solver")

def ensure_lab_bin():
    if not os.path.exists(LAB_BIN):
        cpp_path = os.path.join(SCRATCH, "lab_solver.cpp")
        with open(cpp_path, "w") as f:
            f.write(LAB_CPP)
        subprocess.run(["g++", "-O3", "-march=native", cpp_path, "-o", LAB_BIN], check=True)

def solve_locked_circuit(spec, data):
    ensure_lab_bin()
    j = data[0]["json"]
    rows = j["rows"]
    tl = j["time_limit"]
    H, W = len(rows), len(rows[0])
    inp = f"{H} {W} {tl}\n" + "\n".join(rows) + "\n"
    res = subprocess.run([LAB_BIN], input=inp, text=True, capture_output=True, check=True)
    ans = res.stdout.strip()
    assert ans != "NO_SOLUTION"
    # Verify simulation in Python!
    t_str, path = ans.split("|")
    exp_t = int(t_str)
    sr = sc = None
    for r in range(H):
        for c in range(W):
            if rows[r][c] == 'S': sr, sc = r, c
    r, c = sr, sc
    t = 0
    picked = set()
    opened = set()
    sw = 0
    dmap = {'D': (1, 0), 'L': (0, -1), 'R': (0, 1), 'U': (-1, 0), 'W': (0, 0)}
    for ch in path:
        if ch == 'W':
            t += 1
            continue
        dr, dc = dmap[ch]
        r += dr; c += dc
        cell = rows[r][c]
        assert cell != '#'
        t += 3 if cell == '~' else 1
        if cell == '!': assert sw == 15
        elif cell == '%': assert (sw & 5) == 5
        elif cell == '?': assert (t % 5) in (0, 1)
        elif cell in 'abc': picked.add(cell)
        elif cell in 'ABC':
            k = cell.lower()
            if cell not in opened:
                assert k in picked
                opened.add(cell)
        elif cell in '1234':
            sw ^= (1 << (int(cell) - 1))
        elif cell == 'X':
            assert picked == {'a', 'b', 'c'} and opened == {'A', 'B', 'C'} and sw == 15
    assert rows[r][c] == 'X' and t == exp_t and t <= tl
    return ans

# ---- Solver: Trajectory Forge ----
def solve_trajectory_forge(spec, data):
    j = data[0]["json"]
    frames = sorted(j["frames"], key=lambda fr: fr["tick"])
    x0, y0 = j["anchored_position"]
    v_lo, v_hi = j["velocity_bounds"]
    a_lo, a_hi = j["acceleration_bounds"]

    ticks = [fr["tick"] for fr in frames]
    pt_sets = [set((p[0], p[1]) for p in fr["points"]) for fr in frames]
    x_sets = [{p[0] for p in fr["points"]} for fr in frames]
    y_sets = [{p[1] for p in fr["points"]} for fr in frames]

    x_cands = []
    for vx in range(v_lo, v_hi + 1):
        for ax in range(a_lo, a_hi + 1):
            if all((x0 + vx * t + ax * t * (t - 1) // 2) in x_sets[i] for i, t in enumerate(ticks)):
                x_cands.append((vx, ax))

    y_cands = []
    for vy in range(v_lo, v_hi + 1):
        for ay in range(a_lo, a_hi + 1):
            if all((y0 + vy * t + ay * t * (t - 1) // 2) in y_sets[i] for i, t in enumerate(ticks)):
                y_cands.append((vy, ay))

    found = []
    for vx, ax in x_cands:
        for vy, ay in y_cands:
            coords = [(x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2) for t in ticks]
            if all(coords[i] in pt_sets[i] for i in range(len(ticks))):
                found.append((vx, vy, ax, ay, coords))
    assert len(found) == 1, f"Expected 1 trajectory, got {len(found)}"
    vx, vy, ax, ay, coords = found[0]
    c_str = ";".join(f"{x},{y}" for x, y in coords)
    return f"{x0},{y0},{vx},{vy},{ax},{ay}|{c_str}"

# ---- Solver: Two Half-Rounds ----
def solve_two_half_rounds(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")

    for hi_is_L in (True, False):
        def split(w):
            return (w >> 4, w & 0xf) if hi_is_L else (w & 0xf, w >> 4)
        def join(L, R):
            return ((L << 4) | R) if hi_is_L else ((R << 4) | L)

        F_votes = [Counter() for _ in range(16)]
        G_votes = [Counter() for _ in range(16)]
        for x, y in probes:
            L, R = split(x)
            Lp, Rp = split(y)
            F_votes[R][L ^ Lp] += 1
            G_votes[Lp][R ^ Rp] += 1
        if any(not v for v in F_votes) or any(not v for v in G_votes):
            continue
        F = [v.most_common(1)[0][0] for v in F_votes]
        G = [v.most_common(1)[0][0] for v in G_votes]
        # Check probes
        ok = True
        for x, y in probes:
            L, R = split(x)
            Lp = L ^ F[R]
            Rp = R ^ G[Lp]
            if join(Lp, Rp) != y:
                ok = False; break
        if not ok:
            continue
        out = bytearray()
        for y in target:
            Lp, Rp = split(y)
            R = Rp ^ G[Lp]
            L = Lp ^ F[R]
            out.append(join(L, R))
        try:
            ans = out.decode('ascii')
        except UnicodeDecodeError:
            continue
        if ans_sha:
            if hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha:
                return ans
        else:
            return ans
    raise RuntimeError("Failed to solve Two Half-Rounds!")

# ---- Solver: Stripe Morgue ----
def solve_stripe_morgue(spec, data):
    import struct, zlib
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    card = by_name["rack-card.json"]["json"]
    p = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    n_cols = card["value_columns"]
    corrupt_per = card["corrupt_per_group"]

    groups = defaultdict(list)
    for f in data:
        if not f["name"].endswith(".bin"):
            continue
        sid = os.path.splitext(os.path.basename(f["name"]))[0]
        raw = base64.b64decode(f["base64"])
        tag = raw[:tag_len].decode('ascii')
        x = raw[tag_len]
        vals = struct.unpack(f">{n_cols}H", raw[tag_len + 1 : tag_len + 1 + 2 * n_cols])
        groups[tag].append((sid, x, vals))

    def eval_p(coeffs, x):
        v = 0
        for c in reversed(coeffs):
            v = (v * x + c) % p
        return v

    chunks = {}
    bad_sids = []
    for tag, shards in groups.items():
        m = len(shards)
        # Find exact corrupt_per shards that disagree in all columns
        found_group = None
        for bad_combo in itertools.combinations(range(m), corrupt_per):
            bad_set = set(bad_combo)
            clean = [shards[i] for i in range(m) if i not in bad_set]
            # Build Vandermonde inverse from first deg+1 clean shards
            samp = clean[:deg + 1]
            V = []
            for _, x, _ in samp:
                row = []
                xp = 1
                for _k in range(deg + 1):
                    row.append(xp)
                    xp = (xp * x) % p
                V.append(row)
            V_inv = mat_inv_mod(V, p)
            if V_inv is None:
                continue
            # Check column 0 first for speed
            ys0 = [s[2][0] % p for s in samp]
            c0 = [sum(V_inv[r][c] * ys0[c] for c in range(deg + 1)) % p for r in range(deg + 1)]
            if not all(eval_p(c0, s[1]) == s[2][0] % p for s in clean[deg + 1:]):
                continue
            if not all(eval_p(c0, shards[bi][1]) != shards[bi][2][0] % p for bi in bad_combo):
                continue
            # Recover all n_cols columns and verify all clean match & all bad disagree
            all_coeffs = [c0]
            ok = True
            for col in range(1, n_cols):
                ys = [s[2][col] % p for s in samp]
                cc = [sum(V_inv[r][c] * ys[c] for c in range(deg + 1)) % p for r in range(deg + 1)]
                if not all(eval_p(cc, s[1]) == s[2][col] % p for s in clean[deg + 1:]):
                    ok = False; break
                if not all(eval_p(cc, shards[bi][1]) != shards[bi][2][col] % p for bi in bad_combo):
                    ok = False; break
                all_coeffs.append(cc)
            if ok:
                found_group = (all_coeffs, [shards[bi][0] for bi in bad_combo])
                break
        assert found_group is not None, f"Failed Stripe Morgue group {tag}"
        all_coeffs, b_ids = found_group
        bad_sids.extend(b_ids)
        # Concatenate 8 rows of 20 bytes, constant first
        frame = bytearray()
        for d in range(deg + 1):
            for col in range(n_cols):
                val = all_coeffs[col][d]
                assert 0 <= val < 256
                frame.append(val)
        cidx = frame[0]
        clen = frame[1]
        chars = bytes(frame[2 : 2 + clen])
        exp_crc = struct.unpack(">I", bytes(frame[2 + clen : 6 + clen]))[0]
        assert (zlib.crc32(bytes(frame[:2 + clen])) & 0xffffffff) == exp_crc
        assert all(b == 0 for b in frame[6 + clen:])
        chunks[cidx] = chars.decode('ascii')

    full_text = "".join(chunks[i] for i in sorted(chunks.keys()))
    bad_sids.sort()
    return f"{full_text}|{','.join(bad_sids)}"

# ---- Solver: Subset Transcript ----
def solve_subset_transcript(spec, data):
    import re
    from collections import defaultdict
    j = data[0]["json"]
    weights = j["weights"]
    target_sum = j["sum"]
    target_chk = j["check"]
    ans_sha = j.get("answer_sha256")
    N = len(weights)
    m = re.search(r'exactly (\d+) set bits', spec)
    K = int(m.group(1)) if m else 15

    cubes = [(i + 1) ** 3 for i in range(N)]
    half = N // 2
    wL, cL = weights[:half], cubes[:half]
    wR, cR = weights[half:], cubes[half:]
    nL, nR = len(wL), len(wR)

    # Enumerate left half iteratively by adding 1 bit at a time: (sum, cube, mask) grouped by popcount
    left_by_k = [[] for _ in range(min(nL, K) + 1)]
    left_by_k[0].append((0, 0, 0))
    for i in range(nL):
        wi, ci, bit = wL[i], cL[i], 1 << i
        for k in range(min(i, K - 1), -1, -1):
            dst = left_by_k[k + 1]
            for s, cb, mk in left_by_k[k]:
                dst.append((s + wi, cb + ci, mk | bit))

    # Index left by (k, sum) -> list of (cube, mask)
    left_map = [defaultdict(list) for _ in range(len(left_by_k))]
    for k in range(len(left_by_k)):
        mp = left_map[k]
        for s, cb, mk in left_by_k[k]:
            mp[s].append((cb, mk))

    # Enumerate right half and match
    right_by_k = [[] for _ in range(min(nR, K) + 1)]
    right_by_k[0].append((0, 0, 0))
    for i in range(nR):
        wi, ci, bit = wR[i], cR[i], 1 << i
        for k in range(min(i, K - 1), -1, -1):
            dst = right_by_k[k + 1]
            for s, cb, mk in right_by_k[k]:
                dst.append((s + wi, cb + ci, mk | bit))

    hits = []
    for kR in range(len(right_by_k)):
        kL = K - kR
        if not (0 <= kL < len(left_map)):
            continue
        mp = left_map[kL]
        for sR, cbR, mkR in right_by_k[kR]:
            need_s = target_sum - sR
            if need_s in mp:
                need_cb = target_chk - cbR
                for cbL, mkL in mp[need_s]:
                    if cbL == need_cb:
                        full_mk = mkL | (mkR << half)
                        idxs = [i for i in range(N) if (full_mk >> i) & 1]
                        ans = ",".join(map(str, idxs))
                        if ans_sha:
                            if hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha:
                                return ans
                        else:
                            hits.append(ans)
    assert len(hits) == 1, f"Expected 1 Subset Transcript hit, got {len(hits)}"
    return hits[0]

# ---- Solver: Glass Orchard: False Plates ----
def solve_glass_orchard(spec, data):
    import io, struct, zlib
    from PIL import Image
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    card = by_name["plate-card.json"]["json"]
    fids = [np.array(col, dtype=np.uint8) for col in card["fiducial_bgr"]]
    frame_bytes = card["frame_bytes"]
    comb_crc = card["combined_crc32"]

    # Discover all plate indices
    plate_ids = sorted({f["name"].split("-")[1] for f in data if f["name"].startswith("plate-") and f["name"].endswith("-reference.bmp")})

    parts_by_idx = defaultdict(set)
    for pid in plate_ids:
        ref = np.array(Image.open(io.BytesIO(base64.b64decode(by_name[f"plate-{pid}-reference.bmp"]["base64"]))))[:, :, ::-1]
        exp = np.array(Image.open(io.BytesIO(base64.b64decode(by_name[f"plate-{pid}-exposed.bmp"]["base64"]))))[:, :, ::-1]
        H, W, _ = ref.shape
        pts = []
        for col in fids:
            ys, xs = np.where(np.all(ref == col, axis=2))
            pts.append(list(zip(xs.tolist(), ys.tolist())))
        # Find valid triads (p0, p1, p2) forming square axis-aligned grid with cells 0..15 in bounds
        for x0, y0 in pts[0]:
            for x1, y1 in pts[1]:
                vx, vy = x1 - x0, y1 - y0
                if (vx == 0) == (vy == 0): # must be axis-aligned and nonzero
                    continue
                L = abs(vx) + abs(vy)
                for x2, y2 in pts[2]:
                    ux, uy = x2 - x0, y2 - y0
                    if vx * ux + vy * uy != 0:
                        continue
                    if abs(ux) + abs(uy) != L:
                        continue
                    # Check corners (0,0), (15,0), (0,15), (15,15) in bounds
                    ok_b = True
                    for gx in (0, 15):
                        for gy in (0, 15):
                            px = x0 + gx * vx + gy * ux
                            py = y0 + gx * vy + gy * uy
                            if not (0 <= px < W and 0 <= py < H):
                                ok_b = False; break
                        if not ok_b:
                            break
                    if not ok_b:
                        continue
                    # Try c in 0..2 and both row-major conventions (outer y inner x, outer x inner y)
                    for c_off in (0, 1, 2):
                        for outer_y in (True, False):
                            bits = []
                            if outer_y:
                                coords = [(x, y) for y in range(1, 16) for x in range(1, 16)]
                            else:
                                coords = [(x, y) for x in range(1, 16) for y in range(1, 16)]
                            for gx, gy in coords[:frame_bytes * 8]:
                                px = x0 + gx * vx + gy * ux
                                py = y0 + gx * vy + gy * uy
                                ch = (gx + 2 * gy + c_off) % 3
                                bit = int((int(exp[py, px, ch]) ^ int(ref[py, px, ch])) & 1)
                                bits.append(bit)
                            raw = bytearray()
                            for bi in range(0, frame_bytes * 8, 8):
                                bval = 0
                                for k in range(8):
                                    bval = (bval << 1) | bits[bi + k]
                                raw.append(bval)
                            part_idx = raw[0]
                            mlen = raw[1]
                            if part_idx in (0, 1, 2) and mlen == frame_bytes - 6:
                                exp_crc = struct.unpack(">I", bytes(raw[-4:]))[0]
                                if (zlib.crc32(bytes(raw[:-4])) & 0xffffffff) == exp_crc:
                                    try:
                                        txt = bytes(raw[2:-4]).decode('ascii')
                                        if txt.isprintable():
                                            parts_by_idx[part_idx].add(txt)
                                    except UnicodeDecodeError:
                                        pass

    hits = []
    for p0 in parts_by_idx[0]:
        for p1 in parts_by_idx[1]:
            for p2 in parts_by_idx[2]:
                full = p0 + p1 + p2
                if (zlib.crc32(full.encode('ascii')) & 0xffffffff) == comb_crc:
                    hits.append(full)
    assert len(hits) == 1, f"Expected 1 Glass Orchard msg, got {len(hits)}"
    return hits[0]

# ---- Solver: Residue Chronicle ----
def solve_residue_chronicle(spec, data):
    from sympy.ntheory.modular import crt
    by_name = {f["name"]: f for f in data}
    cap = by_name["captures.json"]["json"]
    cal = by_name["channel-calibration.json"]["json"]
    bit_lim = cap["bit_limit"]
    faults = cap["faults"]
    exp_sha = cap["sha256"]
    f_per = cal["faults_per_channel"]
    cap_map = {r["channel"]: r["captured"] for r in cap["records"]}

    # Recover (p, r_i) for each channel
    chan_res = [] # (cid, p, r)
    for ch in cal["channels"]:
        cid = ch["channel"]
        p = ch["modulus"]
        tvs = ch["test_vectors"]
        votes = Counter()
        for i in range(len(tvs)):
            x1, y1 = tvs[i]
            for k in range(i + 1, len(tvs)):
                x2, y2 = tvs[k]
                dx = (x1 - x2) % p
                if dx != 0:
                    g = ((y1 - y2) * pow(dx, p - 2, p)) % p
                    if g != 0:
                        b = (y1 - g * x1) % p
                        votes[(g, b)] += 1
        (gain, bias), _ = votes.most_common(1)[0]
        bad = sum(1 for x, y in tvs if (gain * x + bias) % p != y % p)
        assert bad == f_per, f"Channel {cid} bad {bad} != {f_per}"
        r = ((cap_map[cid] - bias) * pow(gain, p - 2, p)) % p
        chan_res.append((cid, p, r))

    # Determine minimum k such that product of smallest k primes > 2^bit_lim
    sorted_ps = sorted(p for _, p, _ in chan_res)
    prod = 1
    k_need = 0
    limit = 1 << bit_lim
    for p in sorted_ps:
        prod *= p
        k_need += 1
        if prod >= limit:
            break

    n_bytes = (bit_lim + 7) // 8
    rng = random.Random(150)
    for _ in range(50000):
        samp = rng.sample(chan_res, k_need)
        val, mod = crt([x[1] for x in samp], [x[2] for x in samp])
        val = int(val)
        if val >= limit:
            continue
        bad_cids = [cid for cid, p, r in chan_res if val % p != r]
        if len(bad_cids) == faults:
            h = hashlib.sha256(val.to_bytes(n_bytes, 'big')).hexdigest()
            if h == exp_sha:
                bad_cids.sort()
                return f"{val}|{','.join(bad_cids)}"
    raise RuntimeError("Failed to solve Residue Chronicle!")

# ---- Solver: Reservoir Relay ----
def solve_reservoir_relay(spec, data):
    from collections import deque
    j = data[0]["json"]
    N = j["nodes"]
    edges = j["edges"] # [id, u, v, cap, cost]
    demand = j["demand"]

    # Build residual graph for exact integer SPFA min-cost max-flow
    adj = [[] for _ in range(N)]
    edge_refs = []
    for eid, u, v, cap, cost in edges:
        fwd_idx = len(adj[u])
        rev_idx = len(adj[v])
        adj[u].append([v, cap, cost, rev_idx, 0]) # [to, cap, cost, rev, flow]
        adj[v].append([u, 0, -cost, fwd_idx, 0])
        edge_refs.append((eid, u, fwd_idx))

    src, snk = 0, N - 1
    total_flow = 0
    total_cost = 0
    INF = 10**30

    while total_flow < demand:
        dist = [INF] * N
        parent = [None] * N # (u, edge_idx)
        in_q = [False] * N
        dist[src] = 0
        q = deque([src])
        in_q[src] = True
        while q:
            u = q.popleft()
            in_q[u] = False
            du = dist[u]
            for ei, e in enumerate(adj[u]):
                v, cap, cost, _, _ = e
                if cap > 0 and du + cost < dist[v]:
                    dist[v] = du + cost
                    parent[v] = (u, ei)
                    if not in_q[v]:
                        in_q[v] = True
                        q.append(v)
        assert dist[snk] < INF, "Cannot route full demand!"
        # Find bottleneck along path
        push = demand - total_flow
        cur = snk
        while cur != src:
            u, ei = parent[cur]
            push = min(push, adj[u][ei][1])
            cur = u
        # Augment
        cur = snk
        while cur != src:
            u, ei = parent[cur]
            e = adj[u][ei]
            re = adj[cur][e[3]]
            e[1] -= push
            e[4] += push
            re[1] += push
            re[4] -= push
            cur = u
        total_flow += push
        total_cost += push * dist[snk]

    used = []
    chk_cost = 0
    for idx, (eid, u, fwd_idx) in enumerate(edge_refs):
        fl = adj[u][fwd_idx][4]
        if fl > 0:
            used.append((eid, fl))
            chk_cost += fl * edges[idx][4]
    assert chk_cost == total_cost
    used.sort(key=lambda x: x[0])
    return f"{total_cost}|{','.join(f'{eid}:{fl}' for eid, fl in used)}"

# ---- Solver: Relative Datum ----
def solve_relative_datum(spec, data):
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    br = by_name["beacon-ranges.json"]["json"]
    rc = by_name["relative-control.json"]["json"]

    frames = rc["frames"]
    gframe = rc["global_frame"]
    scales = rc["scales"]
    gen_per = rc["genuine_per_pair"]
    ties = rc["ties"]

    # Group ties by unordered frame pair
    ties_by_pair = defaultdict(list)
    for t in ties:
        a, b = t["a"], t["b"]
        ties_by_pair[(a, b)].append((t["id"], t["a_local"], t["b_local"]))
        ties_by_pair[(b, a)].append((t["id"], t["b_local"], t["a_local"]))

    # Signed permutation helper: apply (perm, signs, scale, offset) to vec
    # g = scale * [signs[k]*v[perm[k]] for k in 0..2] + offset
    signed_perms = []
    for perm in itertools.permutations([0, 1, 2]):
        for signs in itertools.product([-1, 1], repeat=3):
            signed_perms.append((perm, signs))

    # BFS from global_frame F0 through tie overlap graph
    transforms = {gframe: ((0, 1, 2), (1, 1, 1), 1, (0, 0, 0))}

    def to_global(fr, v):
        perm, signs, s, off = transforms[fr]
        return tuple(s * signs[k] * v[perm[k]] + off[k] for k in range(3))

    queue = [gframe]
    while queue:
        src = queue.pop(0)
        for dst in frames:
            if dst in transforms:
                continue
            pair_ties = ties_by_pair.get((src, dst))
            if not pair_ties:
                continue
            g_ties = [(to_global(src, sv), dv) for _, sv, dv in pair_ties]
            found = []
            for s in scales:
                for perm, signs in signed_perms:
                    cnt = Counter()
                    for gv, fv in g_ties:
                        off = tuple(gv[k] - s * signs[k] * fv[perm[k]] for k in range(3))
                        cnt[off] += 1
                    off, votes = cnt.most_common(1)[0]
                    if votes == gen_per:
                        found.append((perm, signs, s, off))
            assert len(found) == 1, f"Frame {dst} from {src} transform ambiguous: {found}"
            transforms[dst] = found[0]
            queue.append(dst)
    assert len(transforms) == len(frames)

    # Identify corrupted control tie IDs
    bad_ties = []
    for t in ties:
        ga = to_global(t["a"], t["a_local"])
        gb = to_global(t["b"], t["b_local"])
        if ga != gb:
            bad_ties.append(t["id"])
    bad_ties.sort()

    # Transform stations to global frame
    stations = []
    for st in br["stations"]:
        gpos = to_global(st["frame"], st["local"])
        stations.append((st["id"], gpos, st["squared_range"]))

    b_lo, b_hi = br["bounds"]
    gen_ranges = br["genuine_ranges"]

    def count_matches(pt):
        px, py, pz = pt
        m = []
        for sid, (sx, sy, sz), r2 in stations:
            if (px - sx) ** 2 + (py - sy) ** 2 + (pz - sz) ** 2 == r2:
                m.append(sid)
        return m

    # RANSAC 4 stations -> solve 3x3 linear system for (x, y, z)
    rng = random.Random(303)
    beacons = {} # pt -> matched_ids
    for _ in range(10000):
        samp = rng.sample(stations, 4)
        _, (x0, y0, z0), r0 = samp[0]
        c0 = x0*x0 + y0*y0 + z0*z0 - r0
        A = []
        rhs = []
        for _, (xi, yi, zi), ri in samp[1:]:
            ci = xi*xi + yi*yi + zi*zi - ri
            A.append([2*(xi - x0), 2*(yi - y0), 2*(zi - z0)])
            rhs.append(ci - c0)
        A_np = np.array(A, dtype=np.float64)
        if abs(np.linalg.det(A_np)) < 1e-6:
            continue
        sol = np.linalg.solve(A_np, np.array(rhs, dtype=np.float64))
        pt = tuple(int(round(v)) for v in sol)
        if not all(b_lo <= c <= b_hi for c in pt):
            continue
        if pt in beacons:
            continue
        matched = count_matches(pt)
        if len(matched) >= 10:
            beacons[pt] = set(matched)
            if len(beacons) >= 2:
                break

    true_pts = [pt for pt, ms in beacons.items() if len(ms) == gen_ranges]
    assert len(true_pts) == 1, f"Beacons found: { {k: len(v) for k, v in beacons.items()} }"
    true_pt = true_pts[0]
    bad_ranges = sorted(sid for sid, _, _ in stations if sid not in beacons[true_pt])
    return f"{true_pt[0]},{true_pt[1]},{true_pt[2]}|{','.join(bad_ties)}|{','.join(bad_ranges)}"

# ---- Solver: Polyform Foundry ----
def solve_polyform_foundry(spec, data):
    j = data[0]["json"]
    W = j["width"]
    H = j["height"]
    holes = {tuple(p) for p in j["holes"]}
    pieces = j["pieces"]
    anchors = {k: tuple(v) for k, v in j["anchors"].items()}
    pids = sorted(pieces.keys())

    # Valid board cells (x, y) with 0 <= x < W, 0 <= y < H, not in holes
    board_cells = [(x, y) for y in range(H) for x in range(W) if (x, y) not in holes]
    cell_to_bit = {c: i for i, c in enumerate(board_cells)}
    full_mask = (1 << len(board_cells)) - 1

    # Generate all 8 dihedral symmetries of a shape
    def all_orientations(cells):
        orients = set()
        for rx in (-1, 1):
            for ry in (-1, 1):
                for swap in (False, True):
                    pts = []
                    for x, y in cells:
                        nx, ny = (y, x) if swap else (x, y)
                        pts.append((nx * rx, ny * ry))
                    minx = min(p[0] for p in pts)
                    miny = min(p[1] for p in pts)
                    norm = tuple(sorted((p[0] - minx, p[1] - miny) for p in pts))
                    orients.add(norm)
        return list(orients)

    # For each piece, generate all valid placement bitmasks covering its anchor (if any) and no holes
    piece_cands = [] # list of list of (mask, cells_tuple)
    for pid in pids:
        anc = anchors.get(pid)
        cands = {} # mask -> cells_tuple
        for orient in all_orientations(pieces[pid]):
            if anc is not None:
                # Translate so that some cell (ox, oy) of orient lands on anc
                ax, ay = anc
                for ox, oy in orient:
                    dx, dy = ax - ox, ay - oy
                    placed = [(x + dx, y + dy) for x, y in orient]
                    if all(c in cell_to_bit for c in placed):
                        mk = 0
                        for c in placed:
                            mk |= (1 << cell_to_bit[c])
                        cands[mk] = tuple(placed)
            else:
                for dx in range(W):
                    for dy in range(H):
                        placed = [(x + dx, y + dy) for x, y in orient]
                        if all(c in cell_to_bit for c in placed):
                            mk = 0
                            for c in placed:
                                mk |= (1 << cell_to_bit[c])
                            cands[mk] = tuple(placed)
        piece_cands.append(list(cands.items()))

    # MRV exact cover backtracking (choosing either the unplaced piece OR uncovered cell with fewest options)
    n_p = len(pids)
    sols = []
    chosen = [None] * n_p
    placed_p = [False] * n_p

    def dfs(used_mask, n_placed):
        if n_placed == n_p:
            if used_mask == full_mask:
                sols.append(chosen[:])
            return
        # Find unplaced piece with fewest valid placements disjoint from used_mask
        best_pi = -1
        best_opts = None
        for pi in range(n_p):
            if placed_p[pi]:
                continue
            opts = [item for item in piece_cands[pi] if (item[0] & used_mask) == 0]
            if not opts:
                return
            if best_opts is None or len(opts) < len(best_opts):
                best_opts = opts
                best_pi = pi
                if len(best_opts) == 1:
                    break
        # Also check uncovered cells if best_opts > 1
        if len(best_opts) > 1:
            uncov = full_mask ^ used_mask
            # Check if any uncovered cell has 0 or 1 covering options
            best_cell_opts = None
            tmp = uncov
            while tmp:
                lsb = tmp & -tmp
                tmp ^= lsb
                copts = []
                for pi in range(n_p):
                    if placed_p[pi]: continue
                    for item in piece_cands[pi]:
                        if (item[0] & lsb) and (item[0] & used_mask) == 0:
                            copts.append((pi, item))
                            if best_cell_opts is not None and len(copts) >= len(best_cell_opts):
                                break
                if not copts:
                    return
                if best_cell_opts is None or len(copts) < len(best_cell_opts):
                    best_cell_opts = copts
                    if len(best_cell_opts) == 1:
                        break
            if best_cell_opts is not None and len(best_cell_opts) < len(best_opts):
                for pi, item in best_cell_opts:
                    placed_p[pi] = True
                    chosen[pi] = item[1]
                    dfs(used_mask | item[0], n_placed + 1)
                    placed_p[pi] = False
                    if len(sols) > 1:
                        return
                return

        placed_p[best_pi] = True
        for item in best_opts:
            chosen[best_pi] = item[1]
            dfs(used_mask | item[0], n_placed + 1)
            if len(sols) > 1:
                break
        placed_p[best_pi] = False

    dfs(0, 0)
    assert len(sols) == 1, f"Expected 1 Polyform solution, got {len(sols)}"
    sol = sols[0]
    parts = []
    for pi, pid in enumerate(pids):
        # "id:x.y,x.y,... with its covered global cells sorted by row then column" -> row=y, col=x -> (y, x)
        cells_sorted = sorted(sol[pi], key=lambda p: (p[1], p[0]))
        parts.append(f"{pid}:{','.join(f'{x}.{y}' for x, y in cells_sorted)}")
    return "|".join(parts)

# ---- Solver: Copper Ledger: Split Settlement ----
def solve_copper_ledger(spec, data):
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    bal_obj = by_name["balances.json"]["json"]
    cl_obj = by_name["clearing.json"]["json"]
    me_obj = by_name["merchant.json"]["json"]

    # 1. Terminal clock offsets: raw - trusted (5 consistent, 1 damaged per terminal)
    cal_by_t = defaultdict(list)
    for row in cl_obj["clock_calibration"]:
        cal_by_t[row["terminal"]].append(row["raw"] - row["trusted"])
    offsets = {}
    for term, diffs in cal_by_t.items():
        off, cnt = Counter(diffs).most_common(1)[0]
        assert cnt >= 4
        offsets[term] = off

    # 2. Deduplicate identical records by event ID
    def dedup(lst):
        seen = {}
        out = []
        for item in lst:
            iid = item["id"]
            if iid in seen:
                assert seen[iid] == item, f"Conflicting dup {iid}"
            else:
                seen[iid] = item
                out.append(item)
        return out

    payments = dedup(me_obj["events"])
    refunds = dedup(me_obj["refunds"])
    credits = dedup(cl_obj["credits"])
    assert len(payments) == len(credits)

    rates = cl_obj["rates"]
    def convert(rate_id, amount):
        n, d = rates[rate_id]
        return (2 * n * amount + d) // (2 * d)

    # 3. Group and match payments to clearing credits
    pay_groups = defaultdict(list)
    for p in payments:
        conv = convert(p["rate"], p["minor"])
        key = (p["terminal"], p["auth"], p["rate"], conv)
        pay_groups[key].append(p)

    cred_groups = defaultdict(list)
    for c in credits:
        ct = c["raw_time"] - offsets[c["terminal"]]
        c_copy = dict(c)
        c_copy["corr_time"] = ct
        key = (c["terminal"], c["auth"], c["rate"], c["settled_minor"])
        cred_groups[key].append(c_copy)

    assert set(pay_groups.keys()) == set(cred_groups.keys())
    pay_by_id = {}
    cred_for_pay = {}
    for key, plist in pay_groups.items():
        clist = cred_groups[key]
        assert len(plist) == len(clist)
        plist_s = sorted(plist, key=lambda x: (x["time"], x["id"]))
        clist_s = sorted(clist, key=lambda x: (x["corr_time"], x["id"]))
        for p, c in zip(plist_s, clist_s):
            assert c["corr_time"] in (p["time"], p["time"] + 1), f"Time mismatch {p} vs {c}"
            pay_by_id[p["id"]] = p
            cred_for_pay[p["id"]] = c

    # 4. Compute closing balances
    bal = dict(bal_obj["opening"])
    for p in payments:
        c = cred_for_pay[p["id"]]
        bal[p["source"]] -= p["minor"]
        bal[c["destination"]] += c["settled_minor"]

    for r in refunds:
        p = pay_by_id[r["payment"]]
        c = cred_for_pay[p["id"]]
        bal[p["source"]] += r["minor"]
        bal[c["destination"]] -= convert(p["rate"], r["minor"])

    # 5. Find discrepancies against reported_close
    rep = bal_obj["reported_close"]
    diffs = []
    for acc in sorted(rep.keys()):
        d = rep[acc] - bal[acc]
        if d != 0:
            diffs.append(f"{acc}:{d}")
    assert len(diffs) == 11, f"Expected 11 bad balances, got {len(diffs)}: {diffs[:15]}"
    return ",".join(diffs)

# ---- Solver: Adjacent Powers ----
def solve_adjacent_powers(spec, data):
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")

    # probes are [x, p^k(x), p^(k+1)(x)] -> p(u) = v, so p^{-1}(v) = u
    inv_p = {}
    fwd_p = {}
    for x, u, v in probes:
        inv_p[v] = u
        fwd_p[u] = v
    # If 1 label missing, infer from bijection
    n = max(max(inv_p.keys()), max(inv_p.values()), max(target)) + 1
    if len(inv_p) == n - 1:
        miss_k = [i for i in range(n) if i not in inv_p][0]
        miss_v = [i for i in range(n) if i not in fwd_p][0]
        inv_p[miss_k] = miss_v

    ans = ",".join(str(inv_p[y]) for y in target)
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Broken Telegraph: Lost Codebook ----
def build_canonical_huffman_table(lengths_dict):
    # lengths_dict: char -> code_len
    items = sorted(lengths_dict.items(), key=lambda kv: (kv[1], ord(kv[0])))
    max_len = items[-1][1]
    # Verify Kraft sum == 1
    kraft = sum(1 << (max_len - l) for _, l in items)
    assert kraft == (1 << max_len), f"Bad Kraft sum {kraft} vs {1 << max_len}"
    table_sym = [None] * (1 << max_len)
    table_len = [0] * (1 << max_len)
    code = 0
    prev_len = items[0][1]
    for ch, l in items:
        if l > prev_len:
            code <<= (l - prev_len)
            prev_len = l
        shift = max_len - l
        base = code << shift
        for fill in range(1 << shift):
            table_sym[base | fill] = ch
            table_len[base | fill] = l
        code += 1
    return max_len, table_sym, table_len

def solve_broken_telegraph(spec, data):
    import zlib
    j = data[0]["json"]
    partial = j["partial_lengths"]
    erased_ms = sorted(j["erased_length_multiset"])
    lanes = j["lanes"]
    tx_bits = j["transmitted_bits"]
    windows = j["burst_windows"]
    blens = j["burst_lengths"]
    pt_len = j["plaintext_length"]
    exp_crc = j["crc32"]

    L = len(tx_bits)
    # Build mapping: tx_pos -> raw_pos
    lane_lens = [(L + lanes - 1 - l) // lanes for l in range(lanes)]
    tx_to_raw = [0] * L
    tpos = 0
    for l in range(lanes):
        for k in range(lane_lens[l]):
            tx_to_raw[tpos] = k * lanes + l
            tpos += 1
    assert tpos == L

    # Initial deinterleaved raw bits as an integer (bit L-1 is raw[0], bit 0 is raw[L-1])
    raw_arr = [0] * L
    for tp, ch in enumerate(tx_bits):
        raw_arr[tx_to_raw[tp]] = 1 if ch == '1' else 0

    base_int = 0
    for b in raw_arr:
        base_int = (base_int << 1) | b

    # Precompute flip masks for each window burst (in raw_int bit coordinates: raw pos r -> bit (L - 1 - r))
    def window_bursts(w):
        s, e = w
        out = []
        for st in range(s, e):
            for bl in blens:
                if st + bl <= e:
                    mk = 0
                    for tp in range(st, st + bl):
                        r = tx_to_raw[tp]
                        mk |= (1 << (L - 1 - r))
                    out.append((st, bl, mk))
        return out

    b0_list = window_bursts(windows[0])
    b1_list = window_bursts(windows[1])

    missing_chars = sorted(ch for ch, l in partial.items() if l is None)
    assert len(missing_chars) == len(erased_ms)

    # Distinct permutations of erased_ms
    len_perms = sorted(set(itertools.permutations(erased_ms)))

    hits = []
    for lp in len_perms:
        ldict = dict(partial)
        for ch, l in zip(missing_chars, lp):
            ldict[ch] = l
        max_len, t_sym, t_len = build_canonical_huffman_table(ldict)
        mask_ml = (1 << max_len) - 1
        # Pad raw_int by max_len zeros on the right so shifts are always >= 0!
        base_pad = base_int << max_len
        b0_pad = [(st, bl, mk << max_len) for st, bl, mk in b0_list]
        b1_pad = [(st, bl, mk << max_len) for st, bl, mk in b1_list]

        for st0, bl0, mk0 in b0_pad:
            v0 = base_pad ^ mk0
            for st1, bl1, mk1 in b1_pad:
                v = v0 ^ mk1
                # Decode up to pt_len symbols
                pos = 0
                out = []
                ok = True
                # Remaining bits start at bit (L - pos + max_len - 1) down to (L - pos)
                rem_shift = L
                for _ in range(pt_len):
                    if rem_shift <= 0:
                        ok = False; break
                    idx = (v >> rem_shift) & mask_ml
                    cl = t_len[idx]
                    rem_shift -= cl
                    if rem_shift < 0:
                        ok = False; break
                    out.append(t_sym[idx])
                if ok and rem_shift == 0:
                    msg = "".join(out)
                    if (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == exp_crc:
                        miss_str = ",".join(f"{ch}:{l}" for ch, l in zip(missing_chars, lp))
                        hits.append(f"{msg}|{st0}:{bl0},{st1}:{bl1}|{miss_str}")

    assert len(hits) == 1, f"Expected 1 Broken Telegraph hit, got {len(hits)}"
    return hits[0]

# ---- Solver: Root Register ----
def solve_root_register(spec, data):
    import sympy
    j = data[0]["json"]
    p = j["p"]
    coeffs = j["coefficients"] # constant-first
    ans_sha = j.get("answer_sha256")

    x = sympy.Symbol('x')
    poly = sympy.Poly(list(reversed(coeffs)), x, modulus=p)
    roots = sorted(int(r) % p for r in poly.ground_roots().keys())
    ans = ",".join(map(str, roots))
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Serpentine Film ----
def solve_serpentine_film(spec, data):
    j = data[0]["json"]
    W = j["width"]
    rows = j["rows"]
    indices = j["indices"]
    alphabet = j["alphabet"]
    ans_sha = j.get("answer_sha256")

    by_y = {}
    for y, pix, m_xor in rows:
        mask = m_xor ^ 17
        vals = [v ^ mask for v in pix]
        if y % 2 == 1:
            vals.reverse()
        by_y[y] = vals

    flat = []
    for y in range(len(by_y)):
        flat.extend(by_y[y])
    ans = "".join(alphabet[flat[i]] for i in indices)
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Binary Lattice ----
def solve_binary_lattice(spec, data):
    j = data[0]["json"]
    W = j["width"]
    traces = j["traces"]
    capture = j["capture"]
    max_f = j["max_faults_per_output_bit"]
    N_t = len(traces)

    xs = [x | (1 << W) for x, _ in traces]
    rng = random.Random(2020)
    rows_r = []
    bias_c = 0
    for b in range(W):
        yb = [(y >> b) & 1 for _, y in traces]
        best = None
        for _ in range(1000):
            idxs = rng.sample(range(N_t), W + 1)
            sol = gf2_solve([xs[i] for i in idxs], [yb[i] for i in idxs], W + 1)
            if sol is None:
                continue
            r_mask = sol & ((1 << W) - 1)
            c_bit = (sol >> W) & 1
            mm = sum(1 for i in range(N_t) if (((traces[i][0] & r_mask).bit_count() & 1) ^ c_bit) != yb[i])
            if best is None or mm < best[0]:
                best = (mm, r_mask, c_bit)
            if mm <= max_f:
                break
        assert best is not None and best[0] <= max_f, f"Failed Binary Lattice bit {b}: {best}"
        rows_r.append(best[1])
        bias_c |= (best[2] << b)

    # Invert W x W GF(2) matrix
    M = [rows_r[i] | (1 << (W + i)) for i in range(W)]
    for col in range(W):
        bit = 1 << col
        found = None
        for r in range(col, W):
            if M[r] & bit:
                found = r; break
        assert found is not None, "Binary Lattice matrix singular!"
        M[col], M[found] = M[found], M[col]
        pr = M[col]
        for r in range(W):
            if r != col and (M[r] & bit):
                M[r] ^= pr
    inv_rows = [M[i] >> W for i in range(W)]

    hex_w = (W + 3) // 4
    out = []
    for y in capture:
        yc = y ^ bias_c
        x = 0
        for i in range(W):
            if (inv_rows[i] & yc).bit_count() & 1:
                x |= (1 << i)
        out.append(f"{x:0{hex_w}x}")
    return ",".join(out)

# ---- Solver: Black Pendulum: Phantom Clock ----
def solve_black_pendulum(spec, data):
    j = data[0]["json"]
    impulses = j["impulses"]
    T = len(impulses)
    f_pos = j["final_position"]
    fv_lo, fv_hi = j["final_velocity_bounds"]
    ix_lo, ix_hi = j["initial_x_bounds"]
    iv_lo, iv_hi = j["initial_v_bounds"]
    d_lo, d_hi = j["divisors"]
    k_lo, k_hi = j["clock_shifts"]
    gains = j["gain_options"]
    b_lo, b_hi = j["bias_bounds"]
    corr_cnt = j["corrupt_count"]
    readings = j["readings"]

    fvs = np.arange(fv_lo, fv_hi + 1, dtype=np.int64)
    n_fv = len(fvs)
    cands = []
    for d in range(d_lo, d_hi + 1):
        x = np.full(n_fv, f_pos, dtype=np.int64)
        v = fvs.copy()
        for t in range(T - 1, -1, -1):
            x = x - v
            v = v - impulses[t] + np.floor_divide(x, d)
        ok_mask = (x >= ix_lo) & (x <= ix_hi) & (v >= iv_lo) & (v <= iv_hi)
        for idx in np.where(ok_mask)[0]:
            cands.append((int(x[idx]), int(v[idx]), d, int(fvs[idx])))

    found = []
    for ix, iv, d, fv in cands:
        # Simulate forward: x_after[t] is x after tick t update (t = 0..T-1)
        x_cur, v_cur = ix, iv
        x_after = []
        for t in range(T):
            v_cur = v_cur + impulses[t] - (x_cur // d)
            x_cur = x_cur + v_cur
            x_after.append(x_cur)
        assert x_cur == f_pos and v_cur == fv
        for k in range(k_lo, k_hi + 1):
            if any(not (0 <= r["tick"] + k < T) for r in readings):
                continue
            for g in gains:
                cnt = Counter(r["sensor"] - g * x_after[r["tick"] + k] for r in readings)
                bias, votes = cnt.most_common(1)[0]
                if b_lo <= bias <= b_hi and (len(readings) - votes) == corr_cnt:
                    bad_ticks = sorted(r["tick"] for r in readings if g * x_after[r["tick"] + k] + bias != r["sensor"])
                    found.append((ix, iv, d, fv, k, g, bias, bad_ticks))

    assert len(found) == 1, f"Expected 1 Black Pendulum solution, got {len(found)}: {found[:5]}"
    ix, iv, d, fv, k, g, bias, bad_ticks = found[0]
    return f"{ix},{iv},{d},{fv},{k},{g},{bias}|{','.join(map(str, bad_ticks))}"

# ---- Solver: Integer Lifts ----
def solve_integer_lifts(spec, data):
    j = data[0]["json"]
    ops = j["operations"]
    cells = [int(x) for x in j["terminal"]]
    ans_sha = j.get("answer_sha256")

    for i, k, c in reversed(ops):
        assert i != k
        cells[i] -= c * cells[k] * cells[k]
    ans = ",".join(map(str, cells))
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Exponent Ledger ----
def solve_exponent_ledger(spec, data):
    j = data[0]["json"]
    p = j["p"]
    cal = j["calibration"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    n_ch = len(cal)

    # Compute discrete logs for each channel base
    dlog_cache = {}
    invs = []
    for g, y in cal:
        if g not in dlog_cache:
            mp = {}
            cur = 1
            for e in range(p - 1):
                mp[cur] = e
                cur = (cur * g) % p
            dlog_cache[g] = mp
        e = dlog_cache[g][y]
        assert e % 2 == 1
        invs.append(pow(e, -1, p - 1))

    out = bytearray()
    for idx, val in enumerate(target):
        out.append(pow(val, invs[idx % n_ch], p))
    ans = out.decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Trellis Echo ----
def solve_trellis_echo(spec, data):
    import struct, zlib
    by_name = {f["name"]: f for f in data}
    cap = by_name["capture.json"]["json"]
    kn = by_name["known-experiments.json"]["json"]
    mem = kn["memory"]
    n_ch = kn["output_channels"]
    n_states = 1 << mem
    st_mask = n_states - 1

    # 1. Recover (mask, pol) per output channel from training
    xs_all = []
    ys_all = [[] for _ in range(n_ch)]
    for tr in kn["training"]:
        inp = tr["input"]
        out = tr["output"]
        hist = 0
        for i, ch in enumerate(inp):
            b = 1 if ch == '1' else 0
            x = (hist << 1) | b
            hist = x & st_mask
            xs_all.append(x)
            for c in range(n_ch):
                ys_all[c].append(1 if out[i * n_ch + c] == '1' else 0)

    masks = []
    pols = []
    for c in range(n_ch):
        yc = ys_all[c]
        best = None
        for m in range(1, 1 << (mem + 1)):
            for pbit in (0, 1):
                mm = sum(1 for x, y in zip(xs_all, yc) if (((x & m).bit_count() & 1) ^ pbit) != y)
                if best is None or mm < best[0]:
                    best = (mm, m, pbit)
        masks.append(best[1])
        pols.append(best[2])

    # Precompute emit table: emit[x] -> tuple of n_ch bits
    emit = [tuple((((x & masks[c]).bit_count() & 1) ^ pols[c]) for c in range(n_ch)) for x in range(1 << (mem + 1))]

    # 2. Viterbi decoding of capture
    enc = cap["encoded"]
    p_bytes = cap["payload_bytes"]
    t_bits = cap["tail_bits"]
    n_steps = p_bytes * 8 + t_bits
    assert len(enc) == n_steps * n_ch

    INF = 10**9
    dp = [INF] * n_states
    dp[0] = 0
    back_st = [[0] * n_states for _ in range(n_steps)]
    back_bit = [[0] * n_states for _ in range(n_steps)]

    for step in range(n_steps):
        obs = tuple(1 if enc[step * n_ch + c] == '1' else 0 for c in range(n_ch))
        ndp = [INF] * n_states
        allowed_bits = (0,) if step >= p_bytes * 8 else (0, 1)
        for st in range(n_states):
            cost = dp[st]
            if cost >= INF:
                continue
            for b in allowed_bits:
                x = (st << 1) | b
                em = emit[x]
                dc = sum(1 for c in range(n_ch) if em[c] != obs[c])
                nst = x & st_mask
                nc = cost + dc
                if nc < ndp[nst]:
                    ndp[nst] = nc
                    back_st[step][nst] = st
                    back_bit[step][nst] = b
        dp = ndp

    assert dp[0] < INF
    bits = [0] * n_steps
    cur = 0
    for step in range(n_steps - 1, -1, -1):
        bits[step] = back_bit[step][cur]
        cur = back_st[step][cur]
    assert cur == 0

    raw = bytearray()
    for i in range(0, p_bytes * 8, 8):
        v = 0
        for k in range(8):
            v = (v << 1) | bits[i + k]
        raw.append(v)
    msg_bytes = bytes(raw[:-4])
    exp_crc = struct.unpack(">I", bytes(raw[-4:]))[0]
    assert (zlib.crc32(msg_bytes) & 0xffffffff) == exp_crc, "Trellis Echo CRC mismatch!"
    msg = msg_bytes.decode('ascii')
    return f"{msg}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"

# ---- Solver: Ivory Mosaic: Missing Runs ----
def expand_line_clues(runs, total):
    null_idxs = [i for i, r in enumerate(runs) if r is None]
    known_sum = sum(r for r in runs if r is not None)
    rem = total - known_sum
    k = len(null_idxs)
    if k == 0:
        assert rem == 0
        return [tuple(runs)]
    if k == 1:
        assert rem >= 1
        out = list(runs)
        out[null_idxs[0]] = rem
        return [tuple(out)]
    if k == 2:
        res = []
        for a in range(1, rem):
            b = rem - a
            out = list(runs)
            out[null_idxs[0]] = a
            out[null_idxs[1]] = b
            res.append(tuple(out))
        return res
    raise ValueError(f"Unsupported null count {k}")

def line_propagate_single(N, run_tuple, must1, must0):
    # Returns (feasible, poss1_mask, poss0_mask) for a single run tuple on line of length N
    K = len(run_tuple)
    # Prefix sums of 0s and 1s for O(1) range checks:
    # can_fill(i, L): no bit in [i, i+L) is in must0
    # can_zero(i): bit i is not in must1
    if K == 0:
        if must1 != 0:
            return False, 0, 0
        return True, 0, (1 << N) - 1

    # DP forward: pref[j][i] = True if runs[0..j-1] can be placed inside cells [0..i-1],
    # with cell i-1 empty if j < K? Cleaner:
    # pref[j][i] = can place first j runs inside cells [0..i-1] (0 <= j <= K, 0 <= i <= N)
    # Let's require separator 0 AFTER run j only when placing run j+1.
    # Specifically, place run j (length L) at [s, s+L):
    # - if j == 0: [0..s-1] must be all 0 (no must1 in [0..s-1])
    # - if j > 0: cell s-1 must be 0, and pref[j][s-1] must be True!
    # Wait: define pref[j][i] (0 <= i <= N): can place runs[0..j-1] in [0..i-1] where cell i-1 (if j>0 and ends before i) is free.
    # Even cleaner:
    # fwd[j][i] = can place runs[0..j-1] in [0..i-1] (no restriction on i-1 being 0, EXCEPT when transitioning from run j-1 at [s, s+L) we allow trailing zeros up to i).
    # Wait: if run j-1 ends at s+L, then if j < K we MUST put at least one 0 at s+L, so next run can start at s+L+1!
    # So define:
    # fwd_end[j][e] = can place runs[0..j-1] in [0..e-1] such that run j-1 ends AT e (occupies [e-L, e))!
    # And fwd_sep[j][i] = can place runs[0..j-1] in [0..i-1] AND there is at least one 0 after run j-1 (so run j can start at i)!
    # For j=0: fwd_sep[0][i] = True iff no must1 in [0..i-1] (i = 0..N).
    # For j>=1: run j-1 (len L) placed at [s, s+L): valid iff fwd_sep[j-1][s] and no must0 in [s, s+L).
    #   Then fwd_end[j][s+L] = True!
    #   Then fwd_sep[j][i]: for i = s+L+1 .. N, True if (s+L is not must1) and fwd_end[j][s+L] and no must1 in [s+L..i-1].
    #   Actually simpler recursion:
    #   fwd_sep[j][i] = (not must1[i-1]) and (fwd_sep[j][i-1] or fwd_end[j][i-1]) for i >= 1!
    # And for final trailing zeros after run K:
    #   total feasible iff exists e with fwd_end[K][e] and no must1 in [e..N-1]!
    # Backward pass gives exact symmetric bwd_start[j][s] and bwd_sep[j][i]!
    # Then:
    # - Run j can occupy [s, s+L) iff fwd_sep[j][s] and no must0 in [s, s+L) and bwd_end_ok[j][s+L]!
    # - Cell c can be 0 between run j-1 and run j (0 <= j <= K) iff (not must1[c]) and (fwd_end_or_sep[j][c]) and (bwd_start_or_sep[j][c+1])!
    # Let's implement this cleanly with bitmasks / simple bool arrays!

    m1 = [(must1 >> i) & 1 for i in range(N)]
    m0 = [(must0 >> i) & 1 for i in range(N)]
    # Precompute next_m0[i] or block_ok[i][L] using prefix sums of m0 and m1
    p0 = [0] * (N + 1)
    p1 = [0] * (N + 1)
    for i in range(N):
        p0[i + 1] = p0[i] + m0[i]
        p1[i + 1] = p1[i] + m1[i]

    # fwd_sep[j][i]: runs[0..j-1] placed in [0..i-1], ready for run j to start at i (i in 0..N)
    fwd_sep = [[False] * (N + 1) for _ in range(K + 1)]
    fwd_end = [[False] * (N + 1) for _ in range(K + 1)]
    for i in range(N + 1):
        if p1[i] == 0:
            fwd_sep[0][i] = True

    for j in range(1, K + 1):
        L = run_tuple[j - 1]
        fs_prev = fwd_sep[j - 1]
        fe = fwd_end[j]
        for s in range(0, N - L + 1):
            if fs_prev[s] and (p0[s + L] - p0[s] == 0):
                fe[s + L] = True
        fs = fwd_sep[j]
        for i in range(1, N + 1):
            if m1[i - 1] == 0 and (fs[i - 1] or fe[i - 1]):
                fs[i] = True

    # Check feasibility: runs[0..K-1] fit and trailing [e..N-1] has no must1
    # bwd_after[j][e]: runs[j..K-1] can be placed in [e..N-1] given run j-1 just ended at e (so if j < K, cell e must be 0!)
    # bwd_start[j][s]: runs[j..K-1] can be placed in [s..N-1] with run j starting AT s!
    # bwd_sep[j][i]: runs[j..K-1] can be placed in [i..N-1] (with 0 or more leading zeros before run j)!
    bwd_sep = [[False] * (N + 1) for _ in range(K + 1)]
    bwd_after = [[False] * (N + 1) for _ in range(K + 1)]
    # For j == K: bwd_sep[K][i] = True iff no must1 in [i..N-1]
    for i in range(N + 1):
        if p1[N] - p1[i] == 0:
            bwd_sep[K][i] = True
            bwd_after[K][i] = True

    for j in range(K - 1, -1, -1):
        L = run_tuple[j]
        bs_next = bwd_after[j + 1]
        bs = bwd_sep[j]
        bstart = [False] * (N + 1)
        for s in range(N - L, -1, -1):
            if (p0[s + L] - p0[s] == 0) and bs_next[s + L]:
                bstart[s] = True
        for i in range(N, -1, -1):
            if bstart[i]:
                bs[i] = True
            if i < N and m1[i] == 0 and bs[i + 1]:
                bs[i] = True
        # bwd_after[j][e] (for j >= 1, run j-1 ended at e, need at least one 0 at e before run j):
        if j > 0:
            ba = bwd_after[j]
            for e in range(N):
                if m1[e] == 0 and bs[e + 1]:
                    ba[e] = True

    if not bwd_sep[0][0]:
        return False, 0, 0

    # Collect poss1_mask using difference array over all valid (j, s) placements
    diff1 = [0] * (N + 1)
    for j in range(K):
        L = run_tuple[j]
        fs = fwd_sep[j]
        ba = bwd_after[j + 1]
        for s in range(0, N - L + 1):
            if fs[s] and (p0[s + L] - p0[s] == 0) and ba[s + L]:
                diff1[s] += 1
                diff1[s + L] -= 1
    poss1 = 0
    acc = 0
    for i in range(N):
        acc += diff1[i]
        if acc > 0:
            poss1 |= (1 << i)

    # Collect poss0_mask: cell c can be 0 iff m1[c] == 0 and there exists j in 0..K such that
    # runs[0..j-1] can end in [0..c] (i.e. fwd_sep[j][c] or fwd_end[j][c]) AND runs[j..K-1] can live in [c+1..N-1] (bwd_sep[j][c+1])!
    poss0 = 0
    for c in range(N):
        if m1[c] != 0:
            continue
        ok0 = False
        for j in range(K + 1):
            if (fwd_sep[j][c] or fwd_end[j][c]) and bwd_sep[j][c + 1]:
                ok0 = True
                break
        if ok0:
            poss0 |= (1 << c)

    return True, poss1, poss0

def solve_ivory_mosaic(spec, data):
    j = data[0]["json"]
    N = j["size"]
    half = N // 2
    row_cands_init = [expand_line_clues(r["runs"], r["total"]) for r in j["rows"]]
    col_cands_init = [expand_line_clues(c["runs"], c["total"]) for c in j["columns"]]
    quads = j["quadrants"] # TL, TR, BL, BR
    diags = j["diagonals"] # main, anti
    full_line = (1 << N) - 1

    # Quadrant cell lists & diagonal cell lists
    q_cells = [
        [(r, c) for r in range(half) for c in range(half)],
        [(r, c) for r in range(half) for c in range(half, N)],
        [(r, c) for r in range(half, N) for c in range(half)],
        [(r, c) for r in range(half, N) for c in range(half, N)],
    ]
    d_cells = [
        [(i, i) for i in range(N)],
        [(i, N - 1 - i) for i in range(N)],
    ]
    extra_groups = [(q_cells[i], quads[i]) for i in range(4)] + [(d_cells[i], diags[i]) for i in range(2)]

    # Memoize line_propagate_single for speed
    lp_cache = {}
    def lp_cached(run_tuple, m1, m0):
        key = (run_tuple, m1, m0)
        res = lp_cache.get(key)
        if res is None:
            res = line_propagate_single(N, run_tuple, m1, m0)
            lp_cache[key] = res
        return res

    def propagate(r1, r0, rcands, ccands):
        # r1[r], r0[r]: bitmasks of known 1s and 0s in row r
        # Compute c1[c], c0[c] on the fly or maintain both!
        r1 = r1[:]
        r0 = r0[:]
        c1 = [0] * N
        c0 = [0] * N
        for r in range(N):
            for c in range(N):
                if (r1[r] >> c) & 1: c1[c] |= (1 << r)
                if (r0[r] >> c) & 1: c0[c] |= (1 << r)
        rcands = [lst[:] for lst in rcands]
        ccands = [lst[:] for lst in ccands]

        dirty_r = set(range(N))
        dirty_c = set(range(N))

        while True:
            changed = False
            while dirty_r or dirty_c:
                while dirty_r:
                    r = dirty_r.pop()
                    if r1[r] & r0[r]:
                        return None
                    u1, u0 = 0, 0
                    keep = []
                    for rt in rcands[r]:
                        feas, p1, p0 = lp_cached(rt, r1[r], r0[r])
                        if feas:
                            keep.append(rt)
                            u1 |= p1
                            u0 |= p0
                    if not keep:
                        return None
                    rcands[r] = keep
                    new_m1 = (full_line ^ u0) & ~r1[r]
                    new_m0 = (full_line ^ u1) & ~r0[r]
                    if new_m1 & new_m0:
                        return None
                    if new_m1:
                        r1[r] |= new_m1
                        tmp = new_m1
                        while tmp:
                            bit = tmp & -tmp
                            c = bit.bit_length() - 1
                            tmp ^= bit
                            if (c0[c] >> r) & 1: return None
                            c1[c] |= (1 << r)
                            dirty_c.add(c)
                        changed = True
                    if new_m0:
                        r0[r] |= new_m0
                        tmp = new_m0
                        while tmp:
                            bit = tmp & -tmp
                            c = bit.bit_length() - 1
                            tmp ^= bit
                            if (c1[c] >> r) & 1: return None
                            c0[c] |= (1 << r)
                            dirty_c.add(c)
                        changed = True

                while dirty_c:
                    c = dirty_c.pop()
                    if c1[c] & c0[c]:
                        return None
                    u1, u0 = 0, 0
                    keep = []
                    for ct in ccands[c]:
                        feas, p1, p0 = lp_cached(ct, c1[c], c0[c])
                        if feas:
                            keep.append(ct)
                            u1 |= p1
                            u0 |= p0
                    if not keep:
                        return None
                    ccands[c] = keep
                    new_m1 = (full_line ^ u0) & ~c1[c]
                    new_m0 = (full_line ^ u1) & ~c0[c]
                    if new_m1 & new_m0:
                        return None
                    if new_m1:
                        c1[c] |= new_m1
                        tmp = new_m1
                        while tmp:
                            bit = tmp & -tmp
                            r = bit.bit_length() - 1
                            tmp ^= bit
                            if (r0[r] >> c) & 1: return None
                            r1[r] |= (1 << c)
                            dirty_r.add(r)
                        changed = True
                    if new_m0:
                        c0[c] |= new_m0
                        tmp = new_m0
                        while tmp:
                            bit = tmp & -tmp
                            r = bit.bit_length() - 1
                            tmp ^= bit
                            if (r1[r] >> c) & 1: return None
                            r0[r] |= (1 << c)
                            dirty_r.add(r)
                        changed = True

            # Check quadrant & diagonal sums
            g_changed = False
            for cells, target in extra_groups:
                k1 = 0
                unks = []
                for r, c in cells:
                    if (r1[r] >> c) & 1:
                        k1 += 1
                    elif not ((r0[r] >> c) & 1):
                        unks.append((r, c))
                if k1 > target or k1 + len(unks) < target:
                    return None
                if unks:
                    if k1 == target:
                        for r, c in unks:
                            r0[r] |= (1 << c)
                            c0[c] |= (1 << r)
                            dirty_r.add(r); dirty_c.add(c)
                        g_changed = True
                    elif k1 + len(unks) == target:
                        for r, c in unks:
                            r1[r] |= (1 << c)
                            c1[c] |= (1 << r)
                            dirty_r.add(r); dirty_c.add(c)
                        g_changed = True
            if not g_changed:
                break
        return r1, r0, rcands, ccands

    sols = []
    def search(r1, r0, rcands, ccands):
        res = propagate(r1, r0, rcands, ccands)
        if res is None:
            return
        r1, r0, rcands, ccands = res
        # Check if solved
        unk_cells = []
        for r in range(N):
            unk = full_line ^ (r1[r] | r0[r])
            if unk:
                tmp = unk
                while tmp:
                    bit = tmp & -tmp
                    c = bit.bit_length() - 1
                    tmp ^= bit
                    unk_cells.append((r, c))
        if not unk_cells:
            sols.append(r1[:])
            return
        # Branch on an unknown cell in the most constrained row/col (fewest unknowns > 0)
        best_cell = None
        best_score = 10**9
        for r, c in unk_cells:
            ru = (full_line ^ (r1[r] | r0[r])).bit_count()
            score = ru + len(rcands[r]) * 2 + len(ccands[c]) * 2
            if score < best_score:
                best_score = score
                best_cell = (r, c)
        br, bc = best_cell
        # Try 1 then 0
        nr1 = r1[:]; nr1[br] |= (1 << bc)
        search(nr1, r0, rcands, ccands)
        if len(sols) > 1:
            return
        nr0 = r0[:]; nr0[br] |= (1 << bc)
        search(r1, nr0, rcands, ccands)

    search([0] * N, [0] * N, row_cands_init, col_cands_init)
    assert len(sols) == 1, f"Expected 1 Ivory Mosaic solution, got {len(sols)}"
    sol = sols[0]
    bits = []
    for r in range(N):
        for c in range(N):
            bits.append('1' if ((sol[r] >> c) & 1) else '0')
    return "".join(bits)

# ---- Solver: Cipher Cages ----
def solve_cipher_cages(spec, data):
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import csc_matrix
    j = data[0]["json"]
    N = j["size"]
    cages = j["cages"]
    givens = j["givens"]

    # Binary vars x[r, c, d] for r,c in 0..N-1, d in 0..N-1 (represents digit d+1)
    def vid(r, c, d):
        return (r * N + c) * N + d
    nvars = N * N * N

    rows, cols, vals = [], [], []
    lb_c, ub_c = [], []
    row_i = 0

    # 1. Each cell has 1 digit
    for r in range(N):
        for c in range(N):
            for d in range(N):
                rows.append(row_i); cols.append(vid(r, c, d)); vals.append(1.0)
            lb_c.append(1.0); ub_c.append(1.0); row_i += 1

    # 2. Each row has each digit once
    for r in range(N):
        for d in range(N):
            for c in range(N):
                rows.append(row_i); cols.append(vid(r, c, d)); vals.append(1.0)
            lb_c.append(1.0); ub_c.append(1.0); row_i += 1

    # 3. Each col has each digit once
    for c in range(N):
        for d in range(N):
            for r in range(N):
                rows.append(row_i); cols.append(vid(r, c, d)); vals.append(1.0)
            lb_c.append(1.0); ub_c.append(1.0); row_i += 1

    # 4. Cage sums
    for cg in cages:
        for cell in cg["cells"]:
            r, c = divmod(cell, N)
            for d in range(N):
                rows.append(row_i); cols.append(vid(r, c, d)); vals.append(float(d + 1))
        lb_c.append(float(cg["sum"])); ub_c.append(float(cg["sum"])); row_i += 1

    A = csc_matrix((vals, (rows, cols)), shape=(row_i, nvars))
    lb_v = np.zeros(nvars)
    ub_v = np.ones(nvars)
    for cell, dig in givens:
        r, c = divmod(cell, N)
        for d in range(N):
            if d == dig - 1:
                lb_v[vid(r, c, d)] = 1.0
            else:
                ub_v[vid(r, c, d)] = 0.0

    res = milp(c=np.zeros(nvars), integrality=np.ones(nvars, dtype=int),
               bounds=Bounds(lb_v, ub_v), constraints=LinearConstraint(A, lb_c, ub_c))
    assert res.success, f"Cipher Cages MILP failed: {res.message}"

    grid = []
    for r in range(N):
        row_g = []
        for c in range(N):
            d = int(np.argmax([res.x[vid(r, c, k)] for k in range(N)])) + 1
            row_g.append(d)
        grid.append(row_g)

    # Verify
    for r in range(N):
        assert sorted(grid[r]) == list(range(1, N + 1))
    for c in range(N):
        assert sorted(grid[r][c] for r in range(N)) == list(range(1, N + 1))
    flat = [grid[r][c] for r in range(N) for c in range(N)]
    for cell, dig in givens:
        assert flat[cell] == dig
    for cg in cages:
        assert sum(flat[cell] for cell in cg["cells"]) == cg["sum"]
    return "".join(str(x) for x in flat)

# ---- Solver: Twofold Inventory ----
def solve_twofold_inventory(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    items = j["items"]
    t_mass = j["total_mass"]
    t_flux = j["total_flux"]
    c_counts = j["class_counts"]
    n_cls = len(c_counts)

    by_cls = [[] for _ in range(n_cls)]
    for it in items:
        by_cls[it["class"]].append((it["id"], it["mass"], it["flux"]))

    # Precompute combinations per class: list of (mass_sum, flux_sum, tuple_of_ids)
    cls_combos = []
    for c in range(n_cls):
        k = c_counts[c]
        arr = []
        for comb in itertools.combinations(by_cls[c], k):
            ms = sum(x[1] for x in comb)
            fs = sum(x[2] for x in comb)
            ids = tuple(x[0] for x in comb)
            arr.append((ms, fs, ids))
        cls_combos.append(arr)

    # Split classes into two balanced halves
    order_c = sorted(range(n_cls), key=lambda c: -len(cls_combos[c]))
    left_c, right_c = [], []
    pL, pR = 1, 1
    for c in order_c:
        if pL <= pR:
            left_c.append(c); pL *= len(cls_combos[c])
        else:
            right_c.append(c); pR *= len(cls_combos[c])

    def combine_group(cs):
        cur = [(0, 0, ())]
        for c in cs:
            nxt = []
            for ms, fs, ids in cur:
                for cm, cf, cids in cls_combos[c]:
                    nxt.append((ms + cm, fs + cf, ids + cids))
            cur = nxt
        return cur

    left_list = combine_group(left_c)
    right_list = combine_group(right_c)

    left_map = defaultdict(list)
    for ms, fs, ids in left_list:
        left_map[(ms, fs)].append(ids)

    hits = []
    for rm, rf, rids in right_list:
        key = (t_mass - rm, t_flux - rf)
        if key in left_map:
            for lids in left_map[key]:
                hits.append(sorted(lids + rids))

    assert len(hits) == 1, f"Expected 1 Twofold Inventory solution, got {len(hits)}"
    return ",".join(hits[0])

# ---- Solver: Scarred Inscription ----
def edit_distance_le2(a, b):
    # Exact Levenshtein distance
    n, m = len(a), len(b)
    if abs(n - m) > 2:
        return 3
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        ai = a[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ai == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[m]

def solve_scarred_inscription(spec, data):
    import zlib
    j = data[0]["json"]
    alphabet = j["alphabet"]
    L = j["original_length"]
    records = sorted(j["records"], key=lambda r: r["index"])

    def align_copy(c, ref):
        # Return aligned string of length L (with None at deleted position) minimizing mismatches with ref
        best = None
        if len(c) == L + 1:
            # Remove 1 char at pos p in 0..L
            for p in range(L + 1):
                cand = c[:p] + c[p+1:]
                mm = sum(1 for a, b in zip(cand, ref) if a != b)
                if best is None or mm < best[0]:
                    best = (mm, list(cand))
        elif len(c) == L - 1:
            # Insert 1 gap at pos p in 0..L-1
            for p in range(L):
                cand = list(c[:p]) + [None] + list(c[p:])
                mm = sum(1 for a, b in zip(cand, ref) if a is not None and a != b)
                if best is None or mm < best[0]:
                    best = (mm, cand)
        else:
            raise ValueError(f"Unexpected copy len {len(c)} vs {L}")
        return best[1]

    parts = []
    for rec in records:
        copies = rec["copies"]
        exp_crc = rec["crc32"]
        # Initial guess from closer end of each copy
        guess = []
        for i in range(L):
            if i < L // 2:
                ch = Counter(c[i] for c in copies).most_common(1)[0][0]
            else:
                ch = Counter(c[len(c) - (L - i)] for c in copies).most_common(1)[0][0]
            guess.append(ch)
        S = "".join(guess)

        # Iterative alignment + majority vote
        for _ in range(5):
            aligned = [align_copy(c, S) for c in copies]
            new_S = []
            for i in range(L):
                cnt = Counter(al[i] for al in aligned if al[i] is not None)
                new_S.append(cnt.most_common(1)[0][0])
            new_S = "".join(new_S)
            if new_S == S:
                break
            S = new_S

        # Check CRC32; if off by 1 char, try single-char fixes
        if (zlib.crc32(S.encode('ascii')) & 0xffffffff) != exp_crc:
            fixed = None
            for i in range(L):
                for ch in alphabet:
                    cand = S[:i] + ch + S[i+1:]
                    if (zlib.crc32(cand.encode('ascii')) & 0xffffffff) == exp_crc:
                        if all(edit_distance_le2(cand, c) <= 2 for c in copies):
                            fixed = cand
                            break
                if fixed is not None:
                    break
            assert fixed is not None, f"CRC mismatch for record {rec['index']}: {S}"
            S = fixed
        assert all(edit_distance_le2(S, c) <= 2 for c in copies)
        parts.append(S)
    return "".join(parts)

# ---- Solver: Rotated Bit Bus ----
def solve_rotated_bit_bus(spec, data):
    import struct
    j = data[0]["json"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")

    # y_j = x_{perm[j]} ^ pol[j] for j in 0..31
    mapping = {}
    for pb in range(32):
        best = None
        for lb in range(32):
            for pol in (0, 1):
                mm = sum(1 for x, y in probes if ((y >> pb) & 1) != (((x >> lb) & 1) ^ pol))
                if best is None or mm < best[0]:
                    best = (mm, lb, pol)
        mapping[pb] = best
    assert len(set(v[1] for v in mapping.values())) == 32

    out = bytearray()
    for y in target:
        x = 0
        for pb, (_, lb, pol) in mapping.items():
            bit = ((y >> pb) & 1) ^ pol
            if bit:
                x |= (1 << lb)
        out.extend(struct.pack("<I", x))
    ans = out.decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Triangular Function ----
def solve_triangular_function(spec, data):
    j = data[0]["json"]
    W = j["width"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    N_p = len(probes)

    # For each bit i: y_i ^ x_i = c_i ^ sum_{j<i} a_{i,j} x_j ^ (x_u & x_v if i >= 2)
    funcs = [] # (lin_mask, const_bit, pair_or_None)
    for i in range(W):
        zi = [((x >> i) ^ (y >> i)) & 1 for x, y in probes]
        if i == 0:
            c0 = Counter(zi).most_common(1)[0][0]
            assert all(z == c0 for z in zi)
            funcs.append((0, c0, None))
            continue
        # Feature mask for affine function of bits 0..i-1 plus constant at bit i
        n_unk = i + 1
        feats = [(x & ((1 << i) - 1)) | (1 << i) for x, _ in probes]
        # Find n_unk linearly independent probe indices ONCE for this bit i!
        basis_rows = []
        basis_idxs = []
        for idx in range(N_p):
            v = feats[idx]
            tmp = v
            for br in basis_rows:
                lsb = br & -br
                if tmp & lsb:
                    tmp ^= br
            if tmp != 0:
                basis_rows.append(tmp)
                basis_idxs.append(idx)
                if len(basis_idxs) == n_unk:
                    break
        assert len(basis_idxs) == n_unk, f"Rank deficient at bit {i}"
        # Precompute inverse of basis matrix (n_unk x n_unk) over GF(2) so solving each RHS is O(n_unk)!
        M = [feats[idx] | (1 << (n_unk + r)) for r, idx in enumerate(basis_idxs)]
        for col in range(n_unk):
            bit = 1 << col
            piv = next(r for r in range(col, n_unk) if M[r] & bit)
            M[col], M[piv] = M[piv], M[col]
            pr = M[col]
            for r in range(n_unk):
                if r != col and (M[r] & bit):
                    M[r] ^= pr
        inv_rows = [M[r] >> n_unk for r in range(n_unk)]

        def solve_fast(rhs_all):
            rhs_bits = 0
            for r, idx in enumerate(basis_idxs):
                if rhs_all[idx]:
                    rhs_bits |= (1 << r)
            sol = 0
            for col in range(n_unk):
                if (inv_rows[col] & rhs_bits).bit_count() & 1:
                    sol |= (1 << col)
            lin_m = sol & ((1 << i) - 1)
            c_b = (sol >> i) & 1
            if all((((probes[k][0] & lin_m).bit_count() & 1) ^ c_b) == rhs_all[k] for k in range(N_p)):
                return (lin_m, c_b)
            return None

        if i == 1:
            res = solve_fast(zi)
            assert res is not None
            funcs.append((res[0], res[1], None))
        else:
            found = None
            for u in range(i):
                for v in range(u + 1, i):
                    rhs = [zi[k] ^ (((probes[k][0] >> u) & 1) & ((probes[k][0] >> v) & 1)) for k in range(N_p)]
                    res = solve_fast(rhs)
                    if res is not None:
                        found = (res[0], res[1], (u, v))
                        break
                if found is not None:
                    break
            assert found is not None, f"Failed Triangular Function at bit {i}"
            funcs.append(found)

    # Invert each target word bit by bit from 0 to W-1
    out = bytearray()
    n_bytes = W // 8
    for y in target:
        x = 0
        for i in range(W):
            lin_m, c_b, pair = funcs[i]
            fval = ((x & lin_m).bit_count() & 1) ^ c_b
            if pair is not None:
                u, v = pair
                fval ^= (((x >> u) & 1) & ((x >> v) & 1))
            xi = ((y >> i) & 1) ^ fval
            if xi:
                x |= (1 << i)
        out.extend(x.to_bytes(n_bytes, 'little'))
    while out and out[-1] == 0:
        out.pop()
    ans = out.decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Nonlinear Parity ----
def solve_nonlinear_parity(spec, data):
    import zlib
    j = data[0]["json"]
    W = j["width"]
    deg = j["algebraic_degree_bound"]
    examples = j["examples"]
    ct = j["ciphertext"]
    exp_crc = j["crc32"]

    # Build monomials of degree <= deg over W bits
    monoms = [0] # constant term = mask 0
    for d in range(1, deg + 1):
        for comb in itertools.combinations(range(W), d):
            mk = 0
            for b in comb:
                mk |= (1 << b)
            monoms.append(mk)
    n_m = len(monoms)

    def feat_vec(x):
        v = 0
        for idx, mk in enumerate(monoms):
            if (x & mk) == mk:
                v |= (1 << idx)
        return v

    all_feats_256 = [feat_vec(x) for x in range(1 << W)]
    ex_feats = [all_feats_256[x] for x, _ in examples]
    N_ex = len(examples)

    rng = random.Random(4242)
    anfs = []
    for b in range(W):
        yb = [(y >> b) & 1 for _, y in examples]
        best = None
        for _ in range(1000):
            idxs = rng.sample(range(N_ex), n_m)
            sol = gf2_solve([ex_feats[i] for i in idxs], [yb[i] for i in idxs], n_m)
            if sol is None:
                continue
            mm = sum(1 for i in range(N_ex) if ((ex_feats[i] & sol).bit_count() & 1) != yb[i])
            if best is None or mm < best[0]:
                best = (mm, sol)
            if mm <= 5:
                break
        assert best is not None, f"Failed Nonlinear Parity bit {b}"
        anfs.append(best[1])

    # Evaluate full permutation table 0..255
    perm = []
    for x in range(1 << W):
        fx = all_feats_256[x]
        y = 0
        for b in range(W):
            if (fx & anfs[b]).bit_count() & 1:
                y |= (1 << b)
        perm.append(y)
    assert len(set(perm)) == (1 << W), "Recovered map is not a bijection!"
    inv_perm = [0] * (1 << W)
    for x, y in enumerate(perm):
        inv_perm[y] = x

    pt = bytes(inv_perm[c] for c in ct)
    assert (zlib.crc32(pt) & 0xffffffff) == exp_crc, "Nonlinear Parity CRC mismatch!"
    msg = pt.decode('ascii')
    return f"{msg}|{bytes(perm).hex()}"

# ---- Solver: Parity Cathedral: Twin Choirs ----
def solve_parity_cathedral(spec, data):
    import sympy
    j = data[0]["json"]
    p = j["modulus"]
    deg = j["degree_each"]
    bad_pairs = j["bad_pairs"]

    pts = []
    for row in j["rows"]:
        pair = row.get("unordered_pair")
        if pair is None:
            continue
        x = row["x"] % p
        u, v = pair[0] % p, pair[1] % p
        pts.append((x, u, v, (u + v) % p, (u * v) % p))

    def eval_poly(coeffs, x):
        val = 0
        for c in reversed(coeffs):
            val = (val * x + c) % p
        return val

    rng = random.Random(777)
    S_poly = None
    clean_pts = None
    bad_xs = None
    for _ in range(50000):
        samp = rng.sample(pts, deg + 1)
        A = []
        b_v = []
        for x, _, _, s, _ in samp:
            row = []
            xp = 1
            for _k in range(deg + 1):
                row.append(xp)
                xp = (xp * x) % p
            A.append(row)
            b_v.append(s)
        sol = gauss_mod(A, b_v, p)
        if sol is None:
            continue
        cl = []
        bd = []
        for pt in pts:
            if eval_poly(sol, pt[0]) == pt[3]:
                cl.append(pt)
            else:
                bd.append(pt)
        if len(bd) == bad_pairs:
            S_poly = sol
            clean_pts = cl
            bad_xs = sorted(pt[0] for pt in bd)
            break
    assert S_poly is not None, "Failed Parity Cathedral S(x)!"

    assert len(clean_pts) >= 2 * deg + 1
    A_m = []
    b_m = []
    for x, _, _, _, m in clean_pts[:2 * deg + 1]:
        row = []
        xp = 1
        for _k in range(2 * deg + 1):
            row.append(xp)
            xp = (xp * x) % p
        A_m.append(row)
        b_m.append(m)
    M_poly = gauss_mod(A_m, b_m, p)
    assert M_poly is not None
    for pt in clean_pts:
        assert eval_poly(M_poly, pt[0]) == pt[4]
    bad_set = set(bad_xs)
    for pt in pts:
        if pt[0] in bad_set:
            assert eval_poly(M_poly, pt[0]) != pt[4]

    D = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for k in range(deg + 1):
            D[i + k] = (D[i + k] + S_poly[i] * S_poly[k]) % p
    for i in range(2 * deg + 1):
        D[i] = (D[i] - 4 * M_poly[i]) % p
    assert D[2 * deg] != 0

    r_lead = sympy.sqrt_mod(D[2 * deg], p)
    assert r_lead is not None
    R = [0] * (deg + 1)
    R[deg] = r_lead
    inv2r = pow((2 * r_lead) % p, p - 2, p)
    for k in range(deg - 1, -1, -1):
        acc = 0
        for j_i in range(k + 1, deg):
            acc = (acc + R[j_i] * R[deg + k - j_i]) % p
        R[k] = ((D[deg + k] - acc) * inv2r) % p

    inv2 = pow(2, p - 2, p)
    P_poly = [((S_poly[i] + R[i]) * inv2) % p for i in range(deg + 1)]
    Q_poly = [((S_poly[i] - R[i]) * inv2) % p for i in range(deg + 1)]
    for x, u, v, _, _ in clean_pts:
        assert sorted([eval_poly(P_poly, x), eval_poly(Q_poly, x)]) == sorted([u, v])

    v1, v2 = (P_poly, Q_poly) if P_poly < Q_poly else (Q_poly, P_poly)
    return f"{','.join(map(str, v1))}|{','.join(map(str, v2))}|{','.join(map(str, bad_xs))}"

# ---- Solver: Blackout Timetable ----
def solve_blackout_timetable(spec, data):
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    ge = by_name["gate-experiments.json"]["json"]
    nw = by_name["network.json"]["json"]

    p_lo, p_hi = ge["period_range"]
    gates = {} # tag -> (p, a, s)
    for g in ge["gates"]:
        tag = g["gate"]
        obs = g["observations"]
        best_mm = 10**9
        best_list = []
        for p in range(p_lo, p_hi + 1):
            for a in range(p):
                for s in range(1, p):
                    mm = sum(1 for t, val in obs if (1 if ((t - a) % p) < s else 0) != val)
                    if mm < best_mm:
                        best_mm = mm
                        best_list = [(p, a, s)]
                    elif mm == best_mm:
                        best_list.append((p, a, s))
        assert len(best_list) == 1, f"Gate {tag} ambiguous: {best_list} (mm={best_mm})"
        gates[tag] = best_list[0]

    nodes = nw["nodes"]
    N = len(nodes)
    idx_of = {nd: i for i, nd in enumerate(nodes)}
    cp0 = idx_of[nw["checkpoints"][0]]
    cp1 = idx_of[nw["checkpoints"][1]]
    max_E = nw["energy"]
    max_R = nw["risk"]
    deadline = nw["deadline"]
    perm_col = nw["permit_color"]
    perm_disc = nw["permit_discount"]
    chg_fee = nw["change_fee"]

    adj = [[] for _ in range(N)]
    for eid, u_s, v_s, toll, dur, eng, rsk, col, gtag in nw["edges"]:
        u, v = idx_of[u_s], idx_of[v_s]
        assert u < v, "Expected DAG!"
        adj[u].append((eid, v, toll, dur, eng, rsk, col, gates[gtag]))

    # Precompute suffix lower bounds (min energy, min risk, min duration to reach target, cp0, cp1)
    def min_to(target_node):
        INF = 10**9
        me = [INF] * N
        mr = [INF] * N
        mt = [INF] * N
        me[target_node] = mr[target_node] = mt[target_node] = 0
        for u in range(target_node - 1, -1, -1):
            for _, v, _, dur, eng, rsk, _, _ in adj[u]:
                if v <= target_node:
                    if me[v] + eng < me[u]: me[u] = me[v] + eng
                    if mr[v] + rsk < mr[u]: mr[u] = mr[v] + rsk
                    if mt[v] + dur < mt[u]: mt[u] = mt[v] + dur
        return me, mr, mt

    me_end, mr_end, mt_end = min_to(N - 1)
    me_cp0, mr_cp0, mt_cp0 = min_to(cp0)
    me_cp1, mr_cp1, mt_cp1 = min_to(cp1)

    # Topological DP with Pareto pruning on (cost, energy, risk) per (u, vouch, cp1_vis, cmask, last_c, time)
    # Wait: in fact, for fixed (u, vouch, cp1_vis, cmask, last_c, time), keep Pareto front of (cost, eng, rsk, path_tuple, veid)!
    # A point (c1, e1, r1, p1, v1) dominates (c2, e2, r2, p2, v2) iff c1 <= c2 and e1 <= e2 and r1 <= r2
    # (if all three equal, keep smaller (p, v)!).
    layers = [defaultdict(list) for _ in range(N)]
    init_v = 1 if 0 == cp0 else 0
    init_c1 = 1 if 0 == cp1 else 0
    layers[0][(init_v, init_c1, 0, -1, 0)].append((0, 0, 0, (nodes[0],), ""))

    def insert_pareto(lst, cand):
        c, e, r, pth, ve = cand
        # Check if dominated by existing
        for oc, oe, orsk, opth, ove in lst:
            if oc <= c and oe <= e and orsk <= r:
                if oc < c or oe < e or orsk < r or (opth, ove) <= (pth, ve):
                    return
        # Remove any existing dominated by cand
        new_lst = [x for x in lst if not (c <= x[0] and e <= x[1] and r <= x[2])]
        new_lst.append(cand)
        lst[:] = new_lst

    for u in range(N - 1):
        layer = layers[u]
        if not layer:
            continue
        for (vouch, cp1_v, cmask, last_c, t), front in layer.items():
            # Prune impossible checkpoint reachability
            if vouch == 0 and u > cp0:
                continue
            if cp1_v == 0 and u > cp1:
                continue
            for eid, v, toll, dur, eng, rsk, col, (gp, ga, gs) in adj[u]:
                # Earliest legal departure >= t
                rem = (t - ga) % gp
                dep = t if rem < gs else t + (gp - rem)
                nt = dep + dur
                if nt > deadline:
                    continue
                nv_base = vouch
                if v == cp0 and nv_base == 0:
                    nv_base = 1
                ncp1 = cp1_v | (1 if v == cp1 else 0)
                if nv_base == 0 and v > cp0:
                    continue
                if ncp1 == 0 and v > cp1:
                    continue
                # Check remaining lower bounds to end (and to next required checkpoint)
                if nt + mt_end[v] > deadline:
                    continue
                if nv_base == 0 and nt + mt_cp0[v] > deadline:
                    continue
                if ncp1 == 0 and nt + mt_cp1[v] > deadline:
                    continue

                ncmask = cmask | (1 << col)
                cf = chg_fee if (last_c != -1 and last_c != col) else 0
                # Voucher options:
                # Can use voucher on THIS edge ONLY if we ALREADY had voucher at u (vouch == 1) and col == perm_col!
                v_choices = [(nv_base, toll + cf, None)]
                if vouch == 1 and col == perm_col:
                    v_choices.append((2, max(0, toll - perm_disc) + cf, eid))

                for nv, add_cost, use_eid in v_choices:
                    dst_list = layers[v][(nv, ncp1, ncmask, col, nt)]
                    for cost, ce, cr, pth, ve in front:
                        ne = ce + eng
                        nr = cr + rsk
                        if ne + me_end[v] > max_E or nr + mr_end[v] > max_R:
                            continue
                        if nv == 0 and (ne + me_cp0[v] > max_E or nr + mr_cp0[v] > max_R):
                            continue
                        if ncp1 == 0 and (ne + me_cp1[v] > max_E or nr + mr_cp1[v] > max_R):
                            continue
                        insert_pareto(dst_list, (cost + add_cost, ne, nr, pth + (nodes[v],), use_eid if use_eid is not None else ve))

    # Extract best terminal solution at N - 1: vouch == 2, cp1_v == 1, cmask == 15
    best = None # (cost, arrival, path_tuple, veid)
    for (vouch, cp1_v, cmask, last_c, t), front in layers[N - 1].items():
        if vouch == 2 and cp1_v == 1 and cmask == 15:
            for cost, ce, cr, pth, ve in front:
                cand = (cost, t, pth, ve)
                if best is None or cand < best:
                    best = cand
    assert best is not None, "No valid Blackout Timetable route found!"
    opt_cost, opt_arr, opt_path, opt_veid = best

    gate_str = ";".join(f"{tag}:{gates[tag][0]},{gates[tag][1]},{gates[tag][2]}" for tag in sorted(gates.keys()))
    route_str = ">".join(opt_path)
    return f"{gate_str}|{route_str}|{opt_veid}|{opt_cost}|{opt_arr}"

# ---- Solver: Latent Channel ----
def solve_latent_channel(spec, data):
    j = data[0]["json"]
    states = j["states"]
    S = len(states)
    tr = j["transition_cost"]
    em = j["emission_cost"]
    start = j["start"]
    term = j["terminal"]
    obs = j["observations"]
    T = len(obs)
    INF = 10**18

    # Backward DP: dp[t][s] = min cost from obs[t..T-1] starting IN state s at step t
    dp = [[INF] * S for _ in range(T)]
    dp[T - 1][term] = em[term][obs[T - 1]]
    for t in range(T - 2, -1, -1):
        ot = obs[t]
        nxt = dp[t + 1]
        for s in range(S):
            best = INF
            trs = tr[s]
            for ns in range(S):
                v = trs[ns] + nxt[ns]
                if v < best:
                    best = v
            dp[t][s] = em[s][ot] + best

    opt_cost = min(tr[start][s] + dp[0][s] for s in range(S))
    s_order = sorted(range(S), key=lambda i: states[i])

    # Forward lexicographical reconstruction
    path = []
    cur_s = next(s for s in s_order if tr[start][s] + dp[0][s] == opt_cost)
    path.append(cur_s)
    for t in range(1, T):
        need = dp[t - 1][cur_s] - em[cur_s][obs[t - 1]]
        cur_s = next(ns for ns in s_order if tr[cur_s][ns] + dp[t][ns] == need)
        path.append(cur_s)
    assert path[-1] == term

    # Verify cost
    chk = tr[start][path[0]] + em[path[0]][obs[0]]
    for t in range(1, T):
        chk += tr[path[t - 1]][path[t]] + em[path[t]][obs[t]]
    assert chk == opt_cost
    return f"{opt_cost}|{''.join(states[s] for s in path)}"

# ---- Solver: Hidden Dendrite ----
def solve_hidden_dendrite(spec, data):
    from collections import defaultdict
    j = data[0]["json"]
    leaves = sorted(j["leaves"])
    N = len(leaves)
    pair_vals = defaultdict(list)
    for a, b, h in j["replicates"]:
        u, v = (a, b) if a < b else (b, a)
        pair_vals[(u, v)].append(h)

    assert len(pair_vals) == N * (N - 1) // 2
    dist = {}
    by_h = defaultdict(list)
    for (u, v), hs in pair_vals.items():
        h, cnt = Counter(hs).most_common(1)[0]
        assert cnt >= 4, f"Ambiguous pair {(u, v)}: {hs}"
        dist[(u, v)] = h
        dist[(v, u)] = h
        by_h[h].append((u, v))

    # Merge clusters in increasing height order
    cluster_of = {lf: {lf} for lf in leaves}
    merges = []
    for h in sorted(by_h.keys()):
        edges = by_h[h]
        # Distinct clusters touched at height h
        touched = []
        seen_ids = set()
        for u, v in edges:
            for x in (u, v):
                cid = id(cluster_of[x])
                if cid not in seen_ids:
                    seen_ids.add(cid)
                    touched.append(cluster_of[x])
        assert len(touched) == 2, f"Non-binary merge at height {h}: {len(touched)} clusters"
        c1, c2 = touched
        # Verify complete bipartite distances == h
        for u in c1:
            for v in c2:
                assert dist[(u, v)] == h
        merged = c1 | c2
        for x in merged:
            cluster_of[x] = merged
        merges.append((h, sorted(merged)))

    assert len(merges) == N - 1
    return ";".join(f"{h}:{','.join(ms)}" for h, ms in merges)

# ---- Solver: Resonance Kernel ----
def solve_resonance_kernel(spec, data):
    import zlib
    by_name = {f["name"]: f for f in data}
    cal = by_name["impulse-calibration.json"]["json"]
    ring = by_name["shuffled-ring.json"]["json"]

    K = cal["kernel_length"]
    c_lo, c_hi = cal["coefficient_range"]
    b_lo, b_hi = cal["bias_range"]
    faults = cal["faults"]
    trials = cal["trials"]

    X = np.array([t[0] for t in trials], dtype=np.int64) # (N, K)
    Y = np.array([t[1] for t in trials], dtype=np.int64)
    N = len(trials)
    # h[0] == 1; unknowns = [h[1..K-1], bias] (K unknowns)
    M_int = np.hstack([X[:, 1:], np.ones((N, 1), dtype=np.int64)])
    M_f = M_int.astype(np.float64)
    rhs_int = Y - X[:, 0]
    rhs_f = rhs_int.astype(np.float64)

    rng = random.Random(909)
    found_hb = None
    for _ in range(20000):
        idxs = rng.sample(range(N), K)
        sub = M_f[idxs]
        if abs(np.linalg.det(sub)) < 1e-6:
            continue
        sol = np.rint(np.linalg.solve(sub, rhs_f[idxs])).astype(np.int64)
        hs = sol[:K - 1]
        bias = int(sol[K - 1])
        if not (b_lo <= bias <= b_hi):
            continue
        if np.any(hs < c_lo) or np.any(hs > c_hi):
            continue
        mm = int(np.sum((M_int @ sol) != rhs_int))
        if mm == faults:
            found_hb = ([1] + hs.tolist(), bias)
            break
    assert found_hb is not None, "Failed to recover Resonance Kernel!"
    h, bias = found_hb

    hist = ring["history_oldest_first"]
    samples = ring["samples"]
    exp_crc = ring["message_crc32"]
    L = len(samples)

    hits = []
    for rot in range(L):
        ys = samples[rot:] + samples[:rot]
        buf = list(hist)
        ok = True
        msg_bytes = bytearray()
        for y in ys:
            acc = bias
            for k in range(1, K):
                acc += h[k] * buf[-k]
            xv = y - acc
            if not (32 <= xv < 127):
                ok = False; break
            buf.append(xv)
            msg_bytes.append(xv)
        if ok and (zlib.crc32(bytes(msg_bytes)) & 0xffffffff) == exp_crc:
            hits.append(msg_bytes.decode('ascii'))
    assert len(hits) == 1, f"Expected 1 Resonance Kernel rotation, got {len(hits)}"
    return f"{hits[0]}|{','.join(map(str, h + [bias]))}"

# ---- Solver: Projection Calc ----
def solve_projection_calc(spec, data):
    from scipy.optimize import linprog, milp, LinearConstraint, Bounds
    j = data[0]["json"]
    W = j["width"]
    H = j["height"]
    max_c = j["max_cell"]
    rtot = j["row_totals"]
    ctot = j["column_totals"]
    meas = j["measurements"]
    faults = j["faults"]
    N = W * H
    M = len(meas)

    masks = np.array([m["mask"] for m in meas], dtype=np.int64)
    reads = np.array([m["reading"] for m in meas], dtype=np.int64)
    mids = [m["id"] for m in meas]

    # Row/col equality matrix (H + W, N)
    A_eq = np.zeros((H + W, N), dtype=np.float64)
    b_eq = np.zeros(H + W, dtype=np.float64)
    for r in range(H):
        A_eq[r, r * W : (r + 1) * W] = 1.0
        b_eq[r] = float(rtot[r])
    for c in range(W):
        A_eq[H + c, c::W] = 1.0
        b_eq[H + c] = float(ctot[c])

    def verify_grid(x_int):
        if np.any(x_int < 0) or np.any(x_int > max_c):
            return None
        g = x_int.reshape((H, W))
        if not np.array_equal(g.sum(axis=1), rtot) or not np.array_equal(g.sum(axis=0), ctot):
            return None
        preds = masks @ x_int
        bad = [mids[i] for i in range(M) if preds[i] != reads[i]]
        if len(bad) == faults:
            return sorted(bad)
        return None

    # Method 1: L1 LP
    masks_f = masks.astype(np.float64)
    reads_f = reads.astype(np.float64)
    c_lp = np.concatenate([np.zeros(N), np.ones(M)])
    A_ub = np.vstack([
        np.hstack([masks_f, -np.eye(M)]),
        np.hstack([-masks_f, -np.eye(M)]),
    ])
    b_ub = np.concatenate([reads_f, -reads_f])
    A_eq_lp = np.hstack([A_eq, np.zeros((H + W, M))])
    bounds = [(0, max_c)] * N + [(0, None)] * M
    res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq_lp, b_eq=b_eq, bounds=bounds, method="highs")
    bad_ids = None
    grid_sol = None
    if res.success:
        cand = np.rint(res.x[:N]).astype(np.int64)
        b_chk = verify_grid(cand)
        if b_chk is not None:
            grid_sol = cand
            bad_ids = b_chk

    # Method 2: Exact MILP fallback
    if grid_sol is None:
        M_big = float(N * max_c + np.abs(reads).max() + 10)
        nvars = N + M
        A_all = np.vstack([
            np.hstack([A_eq, np.zeros((H + W, M))]),
            np.hstack([masks_f, -M_big * np.eye(M)]),
            np.hstack([-masks_f, -M_big * np.eye(M)]),
        ])
        lb_c = np.concatenate([b_eq, np.full(2 * M, -np.inf)])
        ub_c = np.concatenate([b_eq, reads_f, -reads_f])
        lb_v = np.zeros(nvars)
        ub_v = np.concatenate([np.full(N, float(max_c)), np.ones(M)])
        res_m = milp(c=np.concatenate([np.zeros(N), np.ones(M)]),
                     integrality=np.ones(nvars, dtype=int),
                     bounds=Bounds(lb_v, ub_v),
                     constraints=LinearConstraint(A_all, lb_c, ub_c))
        assert res_m.success, f"Projection Calc MILP failed: {res_m.message}"
        cand = np.rint(res_m.x[:N]).astype(np.int64)
        bad_ids = verify_grid(cand)
        assert bad_ids is not None, "MILP solution failed verification!"
        grid_sol = cand

    return f"{''.join(map(str, grid_sol.tolist()))}|{','.join(bad_ids)}"

# ---- Solver: Single-Pass Itinerary ----
def solve_single_pass_itinerary(spec, data):
    j = data[0]["json"]
    costs = j["costs"]
    prec = j["precedence"]
    N = len(costs)
    start_node = 0
    end_node = N - 1

    # prec_mask[v] = bitmask of nodes that must be visited before v
    prec_mask = [0] * N
    for a, b in prec:
        prec_mask[b] |= (1 << a)
    # Transitive closure of precedence? Actually direct check suffices since all must be in mask before v!
    # Also node 0 is visited first, node N-1 is visited last.
    # Intermediate nodes are 1..N-2 (M = N - 2 bits)
    M = N - 2
    full_inter = (1 << M) - 1
    INF = 10**18

    # Forward reachability of valid intermediate masks (to only visit valid masks)
    # Mask bit i represents node (i + 1)
    inter_prec = [0] * N
    for v in range(N):
        pm = prec_mask[v]
        # Exclude start_node (always visited)
        im = 0
        for a in range(1, N - 1):
            if (pm >> a) & 1:
                im |= (1 << (a - 1))
        inter_prec[v] = im

    # Group valid masks by popcount
    # A mask `mk` of intermediate nodes is valid wrt precedence iff for every bit i in mk, (mk & inter_prec[i+1]) == inter_prec[i+1]
    by_pop = [[] for _ in range(M + 1)]
    valid_mask = [False] * (1 << M)
    valid_mask[0] = True
    by_pop[0].append(0)
    for pc in range(M):
        for mk in by_pop[pc]:
            for i in range(M):
                bit = 1 << i
                if not (mk & bit) and (mk & inter_prec[i + 1]) == inter_prec[i + 1]:
                    nmk = mk | bit
                    if not valid_mask[nmk]:
                        valid_mask[nmk] = True
                        by_pop[pc + 1].append(nmk)

    # Backward DP: dp[mk][u] = min cost to visit remaining intermediate nodes + end_node from current node u (u in 0..N-2)
    # When mk == full_inter, only transition is u -> end_node!
    dp = {}
    for u in range(N - 1):
        c = costs[u][end_node]
        dp[(full_inter, u)] = c if c is not None else INF

    for pc in range(M - 1, -1, -1):
        for mk in by_pop[pc]:
            # Possible current nodes u: 0 if pc == 0 else any i+1 with bit i in mk
            us = [0] if pc == 0 else [i + 1 for i in range(M) if (mk >> i) & 1]
            # Allowed next intermediate nodes v
            nexts = [i + 1 for i in range(M) if not ((mk >> i) & 1) and (mk & inter_prec[i + 1]) == inter_prec[i + 1]]
            for u in us:
                best = INF
                cu = costs[u]
                for v in nexts:
                    w = cu[v]
                    if w is not None:
                        val = w + dp[(mk | (1 << (v - 1)), v)]
                        if val < best:
                            best = val
                dp[(mk, u)] = best

    opt = dp[(0, 0)]
    assert opt < INF, "No valid itinerary!"

    # Forward lexicographical reconstruction
    path = [0]
    mk = 0
    u = 0
    for _ in range(M):
        need = dp[(mk, u)]
        chosen = None
        for v in range(1, N - 1):
            bit = 1 << (v - 1)
            if not (mk & bit) and (mk & inter_prec[v]) == inter_prec[v]:
                w = costs[u][v]
                if w is not None and w + dp[(mk | bit, v)] == need:
                    chosen = v
                    break
        assert chosen is not None
        path.append(chosen)
        mk |= (1 << (chosen - 1))
        u = chosen
    path.append(end_node)

    # Verify
    pos_of = {nd: i for i, nd in enumerate(path)}
    assert len(path) == N and len(set(path)) == N
    for a, b in prec:
        assert pos_of[a] < pos_of[b]
    chk = sum(costs[path[i]][path[i + 1]] for i in range(N - 1))
    assert chk == opt
    return f"{opt}|{','.join(map(str, path))}"

# ---- Solver: Archive of Echoes: Broken Directory ----
def solve_archive_of_echoes(spec, data):
    import struct, zlib
    from collections import defaultdict
    by_name = {f["name"]: f for f in data}
    card = by_name["directory-card.json"]["json"]
    n_blocks = card["blocks"]
    term_crc = card["terminal_crc32"]
    arch_sha = card["archive_sha256"]

    def try_decode(raw):
        results = []
        if len(raw) < 8:
            return results
        # Revision A: <BBHI -> parent_tag, ordinal, payload_len, pt_crc; pairs (count, value)
        ptag, ord_a, plen, crc_a = struct.unpack("<BBHI", raw[:8])
        if ord_a < 8 and len(raw) == 8 + plen and plen % 2 == 0:
            w = (ptag ^ ((ord_a * 29) & 0xff)) & 0xff
            buf = bytes(b ^ w for b in raw[8:])
            ok = True
            deltas = bytearray()
            for i in range(0, plen, 2):
                cnt, val = buf[i], buf[i + 1]
                if cnt == 0:
                    ok = False; break
                deltas.extend([val] * cnt)
            if ok:
                pt = bytearray(len(deltas))
                prev = 0
                for i, d in enumerate(deltas):
                    prev ^= d
                    pt[i] = prev
                pt_b = bytes(pt)
                if (zlib.crc32(pt_b) & 0xffffffff) == crc_a:
                    results.append((ord_a, ptag, crc_a, pt_b))

        # Revision B: >IBBH -> pt_crc, ordinal, parent_tag, payload_len; pairs (value, count)
        crc_b, ord_b, ptag_b, plen_b = struct.unpack(">IBBH", raw[:8])
        if ord_b < 8 and len(raw) == 8 + plen_b and plen_b % 2 == 0:
            w = (ptag_b ^ ((ord_b * 29) & 0xff)) & 0xff
            buf = bytes(b ^ w for b in raw[8:])
            ok = True
            deltas = bytearray()
            for i in range(0, plen_b, 2):
                val, cnt = buf[i], buf[i + 1]
                if cnt == 0:
                    ok = False; break
                deltas.extend([val] * cnt)
            if ok:
                pt = bytearray(len(deltas))
                prev = 0
                for i, d in enumerate(deltas):
                    prev ^= d
                    pt[i] = prev
                pt_b = bytes(pt)
                if (zlib.crc32(pt_b) & 0xffffffff) == crc_b:
                    results.append((ord_b, ptag_b, crc_b, pt_b))
        return results

    seen = set()
    by_ord_crclow = defaultdict(list) # (ordinal, crc & 0xff) -> list of (ptag, crc, pt_b)
    term_cands = []
    for f in data:
        if not f["name"].endswith(".bin"):
            continue
        raw = base64.b64decode(f["base64"])
        for item in try_decode(raw):
            if item not in seen:
                seen.add(item)
                ord_i, ptag, crc, pt_b = item
                by_ord_crclow[(ord_i, crc & 0xff)].append((ptag, crc, pt_b))
                if ord_i == (n_blocks - 1) % 8 and crc == term_crc:
                    term_cands.append((ptag, crc, pt_b))

    # DFS backwards from pos = n_blocks - 1 down to 0
    hits = []
    def dfs(pos, need_ptag, acc_rev):
        if pos == 0:
            if need_ptag == 0:
                full = b"".join(reversed(acc_rev))
                if hashlib.sha256(full).hexdigest() == arch_sha:
                    hits.append(full.decode('utf-8'))
            return
        prev_pos = pos - 1
        for ptag, crc, pt_b in by_ord_crclow[(prev_pos % 8, need_ptag)]:
            if prev_pos == 0 and ptag != 0:
                continue
            dfs(prev_pos, ptag, acc_rev + [pt_b])

    for ptag, crc, pt_b in term_cands:
        dfs(n_blocks - 1, ptag, [pt_b])

    assert len(hits) == 1, f"Expected 1 Archive of Echoes chain, got {len(hits)}"
    return hits[0]

# ---- Solver: Circular Multiplication ----
def solve_circular_multiplication(spec, data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    target = j["target"]
    ans_sha = j.get("answer_sha256")
    L = len(probes[0][0])

    # Try standard circular convolution: y[i] = sum_k ker[k] * x[(i - k) % L] mod p
    ker = None
    for x, y in probes:
        M = [[x[(i - k) % L] % p for k in range(L)] for i in range(L)]
        cand = gauss_mod(M, [v % p for v in y], p)
        if cand is not None:
            # Verify across all probes
            ok = True
            for px, py in probes:
                pred = [sum(cand[k] * px[(i - k) % L] for k in range(L)) % p for i in range(L)]
                if pred != [v % p for v in py]:
                    ok = False; break
            if ok:
                ker = cand
                break
    assert ker is not None, "Failed to recover circular convolution kernel!"

    # Build circulant matrix C where y = C x, i.e., C[i][j] = ker[(i - j) % L]
    C = [[ker[(i - c) % L] for c in range(L)] for i in range(L)]
    C_inv = mat_inv_mod(C, p)
    assert C_inv is not None

    vals = []
    for y in target:
        x = [sum(C_inv[i][c] * y[c] for c in range(L)) % p for i in range(L)]
        vals.extend(x)
    while vals and vals[-1] == 0:
        vals.pop()
    ans = bytes(vals).decode('ascii')
    if ans_sha:
        assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
    return ans

# ---- Solver: Ghost Instrument: Coupled Sensors ----
def solve_ghost_instrument(spec, data):
    by_name = {f["name"]: f for f in data}
    cal = by_name["calibration.json"]["json"]
    inst_a = by_name["instrument-a.json"]["json"]
    inst_b = by_name["instrument-b.json"]["json"]

    # 1. Recover B permutation: sensor_b[j] == canonical[perm[j]]
    fpairs = cal["feature_pairs"]
    fp_faults = cal["feature_pair_faults"]
    D = len(fpairs[0]["canonical"])
    perm = []
    for j in range(D):
        best = None
        for i in range(D):
            m = sum(1 for row in fpairs if row["sensor_b"][j] == row["canonical"][i])
            if best is None or m > best[0]:
                best = (m, i)
        perm.append(best[1])
    assert len(set(perm)) == D
    bad_fp = sum(1 for row in fpairs if any(row["sensor_b"][j] != row["canonical"][perm[j]] for j in range(D)))
    assert bad_fp == fp_faults

    # 2. Recover gain and bias
    gcal = cal["gain_calibration"]
    gfaults = cal["gain_faults"]
    g_opts = cal["gain_options"]
    b_lo, b_hi = cal["bias_bounds"]
    Q = cal["quantum"]
    gb_found = []
    for g in g_opts:
        for bias in range(b_lo, b_hi + 1):
            bad = sum(1 for row in gcal if ((g * row["level"] + bias) // Q) * Q != row["reading"])
            if bad == gfaults:
                gb_found.append((g, bias))
    assert len(gb_found) == 1, f"Ambiguous (gain, bias): {gb_found}"
    gain, bias = gb_found[0]

    # Prepare A and unpermuted B matrices
    A_rows = inst_a["rows"]
    A_bad_exp = inst_a["bad_count"]
    XA = np.array([[1] + r["features"] for r in A_rows], dtype=np.int64)
    YA = np.array([r["reading"] for r in A_rows], dtype=np.int64)
    idsA = [r["id"] for r in A_rows]

    B_rows = inst_b["rows"]
    B_bad_exp = inst_b["bad_count"]
    XB_list = []
    for r in B_rows:
        cf = [0] * D
        bf = r["features"]
        for j in range(D):
            cf[perm[j]] = bf[j]
        XB_list.append([1] + cf)
    XB = np.array(XB_list, dtype=np.int64)
    YB = np.array([r["reading"] for r in B_rows], dtype=np.int64)
    idsB = [r["id"] for r in B_rows]

    def test_model(coeffs):
        if np.any(np.abs(coeffs) > 27):
            return None
        predA = XA @ coeffs
        badA_mask = (predA != YA)
        if int(badA_mask.sum()) != A_bad_exp:
            return None
        predB = ((gain * (XB @ coeffs) + bias) // Q) * Q
        badB_mask = (predB != YB)
        if int(badB_mask.sum()) != B_bad_exp:
            return None
        bad_ids = sorted([idsA[i] for i in range(len(idsA)) if badA_mask[i]] +
                         [idsB[i] for i in range(len(idsB)) if badB_mask[i]])
        return bad_ids

    # Iterative RANSAC + peeling on A
    rng = random.Random(4747)
    rem_idxs = list(range(len(A_rows)))
    XA_f = XA.astype(np.float64)
    YA_f = YA.astype(np.float64)
    k_unk = D + 1
    found = None

    for peel_round in range(6):
        if len(rem_idxs) < k_unk:
            break
        best_inliers = []
        best_sol = None
        for _ in range(3000):
            samp = rng.sample(rem_idxs, k_unk)
            sub = XA_f[samp]
            if abs(np.linalg.det(sub)) < 1e-6:
                continue
            sol = np.rint(np.linalg.solve(sub, YA_f[samp])).astype(np.int64)
            if np.any(np.abs(sol) > 27):
                continue
            # Check full A & B first!
            res = test_model(sol)
            if res is not None:
                found = (sol.tolist(), res)
                break
            inliers = [i for i in rem_idxs if int(XA[i] @ sol) == int(YA[i])]
            if len(inliers) > len(best_inliers):
                best_inliers = inliers
                best_sol = sol
                if len(best_inliers) >= max(k_unk + 4, len(rem_idxs) // 2):
                    break
        if found is not None:
            break
        if len(best_inliers) >= k_unk + 2:
            inl_set = set(best_inliers)
            rem_idxs = [i for i in rem_idxs if i not in inl_set]
        else:
            break

    assert found is not None, "Failed to solve Ghost Instrument!"
    coeffs, bad_ids = found
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, perm))}|{gain},{bias}|{','.join(bad_ids)}"

SOLVERS = {
    "Coupled Placement": solve_coupled_placement,
    "Frozen Recurrence": solve_frozen_recurrence,
    "Packed Oracle": solve_packed_oracle,
    "Halfword Machine": solve_halfword_machine,
    "Predicate Machine": solve_predicate_machine,
    "Quadrature Watermark": solve_quadrature_watermark,
    "Interference Spectrum": solve_interference_spectrum,
    "Factory Interlock": solve_factory_interlock,
    "Fragmented Seating": solve_fragmented_seating,
    "Eight-Lane Stegogram": solve_eight_lane_stegogram,
    "Postfix Scriptorium": solve_postfix_scriptorium,
    "Rational Refraction": solve_rational_refraction,
    "Split Codeword": solve_split_codeword,
    "Projective Alphabet": solve_projective_alphabet,
    "Fractional Press": solve_fractional_press,
    "Threefold Budget": solve_threefold_budget,
    "Mosaic of Salt: Damaged Tesserae": solve_mosaic_of_salt,
    "Last Logbook: Anonymous Media": solve_last_logbook,
    "Textile Codec": solve_textile_codec,
    "Physical Instruction Bus": solve_physical_instruction_bus,
    "State Echo": solve_state_echo,
    "Masked Parity Volume": solve_masked_parity_volume,
    "Sheared Codebook": solve_sheared_codebook,
    "Serial Operators": solve_serial_operators,
    "State Bus": solve_state_bus,
    "Reversible Loom": solve_reversible_loom,
    "Noncommuting Operations": solve_noncommuting_operations,
    "Spectrum Card": solve_spectrum_card,
    "Column Cipher": solve_column_cipher,
    "Balanced Severance": solve_balanced_severance,
    "Interaction Ghost": solve_interaction_ghost,
    "Unwritten Parities": solve_unwritten_parities,
    "Network Projection": solve_network_projection,
    "Matching Vault": solve_matching_vault,
    "Unglossed Register": solve_unglossed_register,
    "Prism Matrix": solve_prism_matrix,
    "Feedback Alphabet": solve_feedback_alphabet,
    "Sable Grammar: Fractured Dialects": solve_sable_grammar,
    "Causal Order": solve_causal_order,
    "Phase Mesh": solve_phase_mesh,
    "Red Dispatch: Shared Rig": solve_red_dispatch,
    "Parity-Coupled Permutation": solve_parity_coupled_permutation,
    "Clockwork Oracle: Scrambled Register Bus": solve_clockwork_oracle,
    "Field of Mirrors": solve_field_of_mirrors,
    "Sequence Alignment": solve_sequence_alignment,
    "Quiet Carrier: Overlapping Frames": solve_quiet_carrier,
    "Mixed Radix": solve_mixed_radix,
    "Feedback Cell": solve_feedback_cell,
    "Composite Register": solve_composite_register,
    "Congruence Matrix": solve_congruence_matrix,
    "Drift Register": solve_drift_register,
    "Weighted Syntax": solve_weighted_syntax,
    "Carry Cipher": solve_carry_cipher,
    "Phantom Choir: Detuned Pilot": solve_phantom_choir,
    "Extension Field Bus": solve_extension_field_bus,
    "Numbered Shares": solve_numbered_shares,
    "Overlapping Export": solve_overlapping_export,
    "Locked Circuit: Clockwork Labyrinth": solve_locked_circuit,
    "Trajectory Forge": solve_trajectory_forge,
    "Two Half-Rounds": solve_two_half_rounds,
    "Stripe Morgue": solve_stripe_morgue,
    "Subset Transcript": solve_subset_transcript,
    "Glass Orchard: False Plates": solve_glass_orchard,
    "Residue Chronicle": solve_residue_chronicle,
    "Reservoir Relay": solve_reservoir_relay,
    "Relative Datum": solve_relative_datum,
    "Polyform Foundry": solve_polyform_foundry,
    "Copper Ledger: Split Settlement": solve_copper_ledger,
    "Adjacent Powers": solve_adjacent_powers,
    "Broken Telegraph: Lost Codebook": solve_broken_telegraph,
    "Root Register": solve_root_register,
    "Serpentine Film": solve_serpentine_film,
    "Binary Lattice": solve_binary_lattice,
    "Black Pendulum: Phantom Clock": solve_black_pendulum,
    "Integer Lifts": solve_integer_lifts,
    "Exponent Ledger": solve_exponent_ledger,
    "Trellis Echo": solve_trellis_echo,
    "Ivory Mosaic: Missing Runs": solve_ivory_mosaic,
    "Cipher Cages": solve_cipher_cages,
    "Twofold Inventory": solve_twofold_inventory,
    "Scarred Inscription": solve_scarred_inscription,
    "Rotated Bit Bus": solve_rotated_bit_bus,
    "Triangular Function": solve_triangular_function,
    "Nonlinear Parity": solve_nonlinear_parity,
    "Parity Cathedral: Twin Choirs": solve_parity_cathedral,
    "Blackout Timetable": solve_blackout_timetable,
    "Latent Channel": solve_latent_channel,
    "Hidden Dendrite": solve_hidden_dendrite,
    "Resonance Kernel": solve_resonance_kernel,
    "Projection Calc": solve_projection_calc,
    "Single-Pass Itinerary": solve_single_pass_itinerary,
    "Archive of Echoes: Broken Directory": solve_archive_of_echoes,
    "Circular Multiplication": solve_circular_multiplication,
    "Ghost Instrument: Coupled Sensors": solve_ghost_instrument,
}

def inspect_tasks(seq, tasks):
    print(f"\n================ RECORD {seq} ({len(tasks)} tasks) ================")
    for i, t in enumerate(tasks):
        print(f"--- Task {i}: {t['title']} ---")
        print(t['spec'])
        files = t['data']
        if len(files) > 8:
            print(f"  ({len(files)} files; showing first 5 and last 1)")
            show = files[:5] + [files[-1]]
        else:
            show = files
        for fobj in show:
            keys = list(fobj.keys())
            print(f"  File: {fobj.get('name')} keys={keys}")
            if 'json' in fobj:
                val = fobj['json']
                if isinstance(val, dict):
                    for k, v in val.items():
                        s = json.dumps(v)
                        print(f"    {k}: {s[:200]}{'...' if len(s)>200 else ''}")
                else:
                    s = json.dumps(val)
                    print(f"    json: {s[:300]}{'...' if len(s)>300 else ''}")
            elif 'text' in fobj:
                s = fobj['text']
                print(f"    text ({len(s)} chars): {s[:300]!r}")
            elif 'base64' in fobj:
                print(f"    base64 ({len(fobj['base64'])} chars): {fobj['base64'][:120]}...")
            else:
                s = json.dumps(fobj)
                print(f"    raw: {s[:300]}")

def run():
    cache = load_vcd_cache()
    st = load_state()
    total = cache["control"]["count"]
    for seq in range(1, total + 1):
        prev = get_prev(cache, st, seq)
        blob = decrypt_record(cache, seq, prev)
        if not blob.startswith(b'FWR3'):
            print(f"\n*** TERMINAL RECORD {seq} ***")
            print(blob.decode('utf-8', errors='replace'))
            return
        tasks = parse_fwr3(blob)
        if str(seq) in st["answers"]:
            print(f"[Rec {seq:2d}] cached ({', '.join(t['title'] for t in tasks)})")
            continue
        unknown = [t for t in tasks if t['title'] not in SOLVERS]
        if unknown:
            print(f"[Rec {seq:2d}] Missing solvers for: {[t['title'] for t in unknown]}")
            inspect_tasks(seq, tasks)
            return
        t0 = time.time()
        ans_list = []
        for idx, t in enumerate(tasks):
            a = SOLVERS[t['title']](t['spec'], t['data'])
            print(f"  [Rec {seq:2d} Task {idx}] {t['title']} -> {a[:100]}{'...' if len(a)>100 else ''}")
            ans_list.append(a)
        combined = "\n".join(ans_list)
        # Verify by decrypting seq + 1!
        if seq < total:
            try:
                next_blob = decrypt_record(cache, seq + 1, combined)
                print(f"[Rec {seq:2d}] VERIFIED in {time.time()-t0:.2f}s! Next magic={next_blob[:8]}")
                st["answers"][str(seq)] = combined
                save_state(st)
            except Exception as e:
                print(f"[Rec {seq:2d}] VERIFICATION FAILED: {e}")
                print("Combined answer was:\n" + combined)
                inspect_tasks(seq, tasks)
                return
        else:
            print(f"[Rec {seq:2d}] Solved last record? Answer:\n{combined}")

if __name__ == "__main__":
    run()
