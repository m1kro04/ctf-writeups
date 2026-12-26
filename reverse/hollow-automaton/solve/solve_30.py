import json, sys, subprocess
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(30)

# --- Record 0: Threefold Budget ---
def solve_rec0(data):
    j = data[0]["json"]
    items = sorted(j["items"], key=lambda x: x["id"])
    N = len(items)
    B = j["budgets"]
    cpp = r'''
#include <bits/stdc++.h>
using namespace std;

int N, B0, B1, B2;
int c0[32], c1[32], c2[32], val[32];
int suf_val[33];
int best_val = -1;
vector<int> best_sel;
vector<int> cur_sel;

void dfs(int i, int r0, int r1, int r2, int v) {
    if (v + suf_val[i] < best_val) return;
    if (i == N) {
        if (v > best_val || (v == best_val && cur_sel < best_sel)) {
            best_val = v;
            best_sel = cur_sel;
        }
        return;
    }
    // Include i first (helps find high value early AND lexicographically smaller first)
    if (c0[i] <= r0 && c1[i] <= r1 && c2[i] <= r2) {
        cur_sel.push_back(i);
        dfs(i + 1, r0 - c0[i], r1 - c1[i], r2 - c2[i], v + val[i]);
        cur_sel.pop_back();
    }
    dfs(i + 1, r0, r1, r2, v);
}

int main() {
    cin >> N >> B0 >> B1 >> B2;
    for (int i = 0; i < N; i++) cin >> c0[i] >> c1[i] >> c2[i] >> val[i];
    suf_val[N] = 0;
    for (int i = N - 1; i >= 0; i--) suf_val[i] = suf_val[i + 1] + val[i];
    dfs(0, B0, B1, B2, 0);
    cout << best_val << "\n";
    for (size_t i = 0; i < best_sel.size(); i++) {
        if (i) cout << " ";
        cout << best_sel[i];
    }
    cout << "\n";
    return 0;
}
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/knap3d.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/knap3d"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    lines = [f"{N} {B[0]} {B[1]} {B[2]}"]
    for it in items:
        c = it["costs"]
        lines.append(f"{c[0]} {c[1]} {c[2]} {it['value']}")
    res = subprocess.run([bin_path], input="\n".join(lines), text=True, capture_output=True, check=True)
    out_lines = res.stdout.strip().splitlines()
    best_val = int(out_lines[0])
    idxs = [int(x) for x in out_lines[1].split()] if len(out_lines) > 1 and out_lines[1] else []
    sel_ids = [items[i]["id"] for i in idxs]
    ans = f"{best_val}|{','.join(sel_ids)}"
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Fracture Plane (Min-weight triangulation) ---
def solve_rec1(data):
    j = data[0]["json"]
    N = j["vertices"]
    dc = j["diagonal_cost"]
    # Note: boundary segments (i, i+1) and (0, N-1) are free!
    # dp[i][j] = (min_cost, sorted_tuple_of_internal_diagonals) for sub-polygon i..j
    # where (i, j) itself is NOT counted in dp[i][j], only diagonals strictly inside (i..j)!
    dp = [[None] * N for _ in range(N)]
    for i in range(N - 1):
        dp[i][i + 1] = (0, ())
    for length in range(2, N):
        for i in range(N - length):
            k_end = i + length
            best = None
            for m in range(i + 1, k_end):
                cL, dL = dp[i][m]
                cR, dR = dp[m][k_end]
                extra_c = 0
                extra_d = []
                if m - i >= 2:
                    extra_c += dc[i][m]
                    extra_d.append((i, m))
                if k_end - m >= 2:
                    extra_c += dc[m][k_end]
                    extra_d.append((m, k_end))
                tot_c = cL + cR + extra_c
                if best is not None and tot_c > best[0]:
                    continue
                diags = tuple(sorted(dL + dR + tuple(extra_d)))
                cand = (tot_c, diags)
                if best is None or cand < best:
                    best = cand
            dp[i][k_end] = best

    cost, diags = dp[0][N - 1]
    assert len(diags) == N - 3
    ans = f"{cost}|" + ",".join(f"{a}-{b}" for a, b in diags)
    print("Rec1 ans head:", ans[:120], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(30, [a0, a1])
