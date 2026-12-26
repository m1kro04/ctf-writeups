import json, sys, subprocess
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(22)

# --- Record 0: Coupled Placement (QAP N=11) ---
def solve_rec0(data):
    j = data[0]["json"]
    N = len(j["sites"])
    dist = j["distance"]
    place = j["placement"]
    inter = j["interaction"]
    # Verify Manhattan distance matches distance matrix
    for a in range(N):
        for b in range(N):
            assert dist[a][b] == abs(j["sites"][a][0] - j["sites"][b][0]) + abs(j["sites"][a][1] - j["sites"][b][1])

    cpp = r'''
#include <bits/stdc++.h>
using namespace std;

int N;
int dist_m[16][16];
int place_m[16][16];
int inter_m[16][16];
int order[16];
int inv_order[16];
int assign_site[16];
int best_assign[16];
long long best_cost = (1LL << 60);
int best_count = 0;

// Lower bound for unassigned instruments
int min_place_rem[16];
int min_dist_val = 1e9;

void dfs(int idx, int used_mask, long long cur_cost) {
    if (cur_cost >= best_cost) return;
    if (idx == N) {
        best_cost = cur_cost;
        for (int i = 0; i < N; i++) best_assign[order[i]] = assign_site[i];
        best_count = 1;
        return;
    }
    // Lower bound: remaining instruments' minimum valid placement cost (optimistic: ignoring mask conflicts)
    long long lb = cur_cost;
    for (int k = idx; k < N; k++) {
        int inst = order[k];
        int mp = 1e9;
        for (int s = 0; s < N; s++) {
            if (!(used_mask & (1 << s)) && place_m[inst][s] >= 0) {
                int c = place_m[inst][s];
                // Also add exact interaction with already assigned instruments!
                for (int p = 0; p < idx; p++) {
                    c += inter_m[inst][order[p]] * dist_m[s][assign_site[p]];
                }
                if (c < mp) mp = c;
            }
        }
        if (mp >= 1e9) return;
        lb += mp;
        if (lb >= best_cost) return;
    }

    int inst = order[idx];
    // Try candidate sites sorted by incremental cost
    pair<int, int> cands[16];
    int nc = 0;
    for (int s = 0; s < N; s++) {
        if (!(used_mask & (1 << s)) && place_m[inst][s] >= 0) {
            int inc = place_m[inst][s];
            for (int p = 0; p < idx; p++) {
                inc += inter_m[inst][order[p]] * dist_m[s][assign_site[p]];
            }
            cands[nc++] = {inc, s};
        }
    }
    sort(cands, cands + nc);
    for (int i = 0; i < nc; i++) {
        if (cur_cost + cands[i].first >= best_cost) break;
        assign_site[idx] = cands[i].second;
        dfs(idx + 1, used_mask | (1 << cands[i].second), cur_cost + cands[i].first);
    }
}

int main() {
    cin >> N;
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) cin >> dist_m[i][j];
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) cin >> place_m[i][j];
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) cin >> inter_m[i][j];

    // Order instruments by fewest allowed sites (tie-break by highest total interaction)
    vector<tuple<int, int, int>> ord;
    for (int i = 0; i < N; i++) {
        int cnt = 0, isum = 0;
        for (int s = 0; s < N; s++) if (place_m[i][s] >= 0) cnt++;
        for (int j = 0; j < N; j++) isum += inter_m[i][j];
        ord.push_back({cnt, -isum, i});
    }
    sort(ord.begin(), ord.end());
    for (int i = 0; i < N; i++) order[i] = get<2>(ord[i]);

    dfs(0, 0, 0);
    for (int i = 0; i < N; i++) {
        if (i) cout << ",";
        cout << best_assign[i];
    }
    cout << "|" << best_cost << "\n";
    return 0;
}
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/qap.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/qap"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    lines = [str(N)]
    for row in dist: lines.append(" ".join(map(str, row)))
    for row in place: lines.append(" ".join(str(-1 if x is None else x) for x in row))
    for row in inter: lines.append(" ".join(map(str, row)))
    res = subprocess.run([bin_path], input="\n".join(lines), text=True, capture_output=True, check=True)
    ans = res.stdout.strip()
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Parity Cathedral: Twin Choirs ---
def poly_trim(a, p):
    a = [c % p for c in a]
    while len(a) > 1 and a[-1] == 0:
        a.pop()
    return a

def poly_divmod(a, b, p):
    a = poly_trim(a, p)
    b = poly_trim(b, p)
    da, db = len(a) - 1, len(b) - 1
    if da < db or (da == 0 and a[0] == 0):
        return [0], a
    inv_lb = pow(b[-1], -1, p)
    q = [0] * (da - db + 1)
    r = a[:]
    for k in range(da - db, -1, -1):
        coef = (r[k + db] * inv_lb) % p
        q[k] = coef
        if coef:
            for i in range(db + 1):
                r[k + i] = (r[k + i] - coef * b[i]) % p
    return poly_trim(q, p), poly_trim(r, p)

def poly_mul(a, b, p):
    res = [0] * (len(a) + len(b) - 1)
    for i, ca in enumerate(a):
        for j, cb in enumerate(b):
            res[i + j] = (res[i + j] + ca * cb) % p
    return poly_trim(res, p)

def poly_eval(a, x, p):
    res = 0
    for c in reversed(a):
        res = (res * x + c) % p
    return res

def gauss_mod_p(M, ncols, p):
    nrows = len(M)
    M = [r[:] for r in M]
    piv_row = 0
    piv_cols = []
    for col in range(ncols):
        piv = None
        for r in range(piv_row, nrows):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            continue
        M[piv_row], M[piv] = M[piv], M[piv_row]
        inv = pow(M[piv_row][col], -1, p)
        M[piv_row] = [(v * inv) % p for v in M[piv_row]]
        for r in range(nrows):
            if r != piv_row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[piv_row][c]) % p for c in range(ncols + 1)]
        piv_cols.append(col)
        piv_row += 1
    assert len(piv_cols) == ncols, f"Rank {len(piv_cols)} < {ncols}"
    return [M[i][ncols] for i in range(ncols)]

def solve_rec1(data):
    j = data[0]["json"]
    p = j["modulus"]
    deg = j["degree_each"]
    t = j["bad_pairs"]
    surv = [r for r in j["rows"] if r["unordered_pair"] is not None]
    assert len(j["rows"]) - len(surv) == j["erasures"]

    # Step 1: Welch-Berlekamp on sum S(x) = P(x) + Q(x) (degree <= deg, t errors)
    # N(x) = S(x) E(x) of degree <= deg + t; E(x) monic of degree t
    # N(x) - y * E_rest(x) = y * x^t
    nn = deg + t + 1
    ne = t
    ncols = nn + ne
    M = []
    for r in surv:
        x = r["x"]
        y = (r["unordered_pair"][0] + r["unordered_pair"][1]) % p
        row = [0] * (ncols + 1)
        xp = 1
        for k in range(nn):
            row[k] = xp
            xp = (xp * x) % p
        xp = 1
        for k in range(ne):
            row[nn + k] = (-y * xp) % p
            xp = (xp * x) % p
        row[ncols] = (y * xp) % p
        M.append(row)
    sol = gauss_mod_p(M, ncols, p)
    N_poly = poly_trim(sol[:nn], p)
    E_poly = poly_trim(sol[nn:] + [1], p)
    S_poly, rem = poly_divmod(N_poly, E_poly, p)
    assert rem == [0]
    S_poly = S_poly + [0] * (deg + 1 - len(S_poly))

    clean = []
    bad_xs = []
    for r in surv:
        x = r["x"]
        y_sum = (r["unordered_pair"][0] + r["unordered_pair"][1]) % p
        if poly_eval(S_poly, x, p) == y_sum:
            clean.append(r)
        else:
            bad_xs.append(x)
    bad_xs.sort()
    assert len(bad_xs) == t, f"Expected {t} bad pairs, got {len(bad_xs)}"

    # Step 2: Interpolate product M(x) = P(x) * Q(x) of degree 2*deg from clean rows
    m_len = 2 * deg + 1
    Mp = []
    for r in clean[:m_len]:
        x = r["x"]
        y_prod = (r["unordered_pair"][0] * r["unordered_pair"][1]) % p
        row = []
        xp = 1
        for k in range(m_len):
            row.append(xp)
            xp = (xp * x) % p
        row.append(y_prod)
        Mp.append(row)
    Prod_poly = gauss_mod_p(Mp, m_len, p)
    # Verify on all clean rows!
    for r in clean:
        x = r["x"]
        y_prod = (r["unordered_pair"][0] * r["unordered_pair"][1]) % p
        assert poly_eval(Prod_poly, x, p) == y_prod

    # Step 3: Delta(x) = S(x)^2 - 4*Prod(x) = (P(x) - Q(x))^2 of degree 2*deg
    S2 = poly_mul(S_poly, S_poly, p)
    S2 = S2 + [0] * (m_len - len(S2))
    Delta = [(S2[k] - 4 * Prod_poly[k]) % p for k in range(m_len)]
    assert Delta[-1] != 0

    # Square root of Delta(x) of degree deg
    d_lead = None
    for cand in range(p):
        if (cand * cand) % p == Delta[-1]:
            d_lead = cand
            break
    assert d_lead is not None
    D = [0] * (deg + 1)
    D[deg] = d_lead
    inv_2dl = pow((2 * d_lead) % p, -1, p)
    for k in range(deg - 1, -1, -1):
        # coeff of x^{deg+k} in D^2 = 2*D[deg]*D[k] + sum_{i=k+1..deg-1} D[i]*D[deg+k-i]
        s = 0
        for i in range(k + 1, deg):
            j_idx = deg + k - i
            if 0 <= j_idx < deg:
                s = (s + D[i] * D[j_idx]) % p
        D[k] = ((Delta[deg + k] - s) * inv_2dl) % p

    assert poly_mul(D, D, p) == poly_trim(Delta, p)
    inv2 = pow(2, -1, p)
    P_poly = [((S_poly[k] + D[k]) * inv2) % p for k in range(deg + 1)]
    Q_poly = [((S_poly[k] - D[k]) * inv2) % p for k in range(deg + 1)]
    assert P_poly[-1] != 0 and Q_poly[-1] != 0 and P_poly[-1] != Q_poly[-1]

    # Verify against ALL clean and bad rows!
    for r in clean:
        x = r["x"]
        assert sorted([poly_eval(P_poly, x, p), poly_eval(Q_poly, x, p)]) == sorted(r["unordered_pair"])
    for r in surv:
        if r["x"] in bad_xs:
            y_sum = (r["unordered_pair"][0] + r["unordered_pair"][1]) % p
            y_prod = (r["unordered_pair"][0] * r["unordered_pair"][1]) % p
            assert y_sum != poly_eval(S_poly, r["x"], p) and y_prod != poly_eval(Prod_poly, r["x"], p)

    lo, hi = (P_poly, Q_poly) if P_poly < Q_poly else (Q_poly, P_poly)
    ans = ",".join(map(str, lo)) + "|" + ",".join(map(str, hi)) + "|" + ",".join(map(str, bad_xs))
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(22, [a0, a1])
