import json, sys, subprocess
import z3
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(36)

# --- Record 0: Cipher Cages ---
def solve_rec0(data):
    j = data[0]["json"]
    N = j["size"]
    s = z3.Solver()
    X = [z3.Int(f"x_{i}") for i in range(N * N)]
    for x in X:
        s.add(x >= 1, x <= N)
    for r in range(N):
        s.add(z3.Distinct([X[r * N + c] for c in range(N)]))
    for c in range(N):
        s.add(z3.Distinct([X[r * N + c] for r in range(N)]))
    for cage in j["cages"]:
        s.add(sum(X[idx] for idx in cage["cells"]) == cage["sum"])
    for idx, val in j["givens"]:
        s.add(X[idx] == val)

    assert s.check() == z3.sat
    m = s.model()
    vals = [m[x].as_long() for x in X]
    # Verify uniqueness
    s.add(z3.Or([X[i] != vals[i] for i in range(N * N)]))
    assert s.check() == z3.unsat, "Non-unique solution!"
    ans = "".join(map(str, vals))
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Interference Spectrum ---
def solve_rec1(data):
    j = data[0]["json"]
    costs = j["costs"]
    edges = j["edges"]
    N = len(costs)

    cpp = r'''
#include <bits/stdc++.h>
using namespace std;

int N, E;
int cost_m[32][4];
int adj[32];
int order[32];
int col[32];
int best_col[32];
long long best_cost = (1LL << 60);

void dfs(int idx, long long cur_cost) {
    if (cur_cost > best_cost) return;
    if (idx == N) {
        if (cur_cost < best_cost) {
            best_cost = cur_cost;
            for (int i = 0; i < N; i++) best_col[i] = col[i];
        } else if (cur_cost == best_cost) {
            bool less = false;
            for (int i = 0; i < N; i++) {
                if (col[i] != best_col[i]) {
                    less = (col[i] < best_col[i]);
                    break;
                }
            }
            if (less) for (int i = 0; i < N; i++) best_col[i] = col[i];
        }
        return;
    }
    // Lower bound over unassigned vertices
    long long lb = cur_cost;
    for (int k = idx; k < N; k++) {
        int u = order[k];
        int forb = 0;
        for (int p = 0; p < idx; p++) {
            int v = order[p];
            if ((adj[u] >> v) & 1) forb |= (1 << col[v]);
        }
        int mc = 1e9;
        for (int c = 0; c < 4; c++) {
            if (!((forb >> c) & 1) && cost_m[u][c] < mc) mc = cost_m[u][c];
        }
        if (mc >= 1e9) return;
        lb += mc;
        if (lb > best_cost) return;
    }

    int u = order[idx];
    int forb = 0;
    for (int p = 0; p < idx; p++) {
        int v = order[p];
        if ((adj[u] >> v) & 1) forb |= (1 << col[v]);
    }
    pair<int, int> cands[4];
    int nc = 0;
    for (int c = 0; c < 4; c++) {
        if (!((forb >> c) & 1)) cands[nc++] = {cost_m[u][c], c};
    }
    sort(cands, cands + nc);
    for (int i = 0; i < nc; i++) {
        col[u] = cands[i].second;
        dfs(idx + 1, cur_cost + cands[i].first);
    }
}

int main() {
    cin >> N >> E;
    for (int i = 0; i < N; i++) for (int c = 0; c < 4; c++) cin >> cost_m[i][c];
    for (int i = 0; i < E; i++) {
        int u, v; cin >> u >> v;
        adj[u] |= (1 << v);
        adj[v] |= (1 << u);
    }
    // Greedy DSATUR-like static ordering: pick next vertex with most edges to already-ordered vertices
    vector<bool> picked(N, false);
    for (int i = 0; i < N; i++) {
        int best_u = -1, best_sc = -1, best_deg = -1;
        for (int u = 0; u < N; u++) if (!picked[u]) {
            int sc = 0, deg = __builtin_popcount(adj[u]);
            for (int p = 0; p < i; p++) if ((adj[u] >> order[p]) & 1) sc++;
            if (sc > best_sc || (sc == best_sc && deg > best_deg)) {
                best_sc = sc; best_deg = deg; best_u = u;
            }
        }
        order[i] = best_u;
        picked[best_u] = true;
    }
    dfs(0, 0);
    cout << best_cost << "|";
    for (int i = 0; i < N; i++) cout << best_col[i];
    cout << "\n";
    return 0;
}
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/col4.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/col4"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    lines = [f"{N} {len(edges)}"]
    for row in costs: lines.append(" ".join(map(str, row)))
    for u, v in edges: lines.append(f"{u} {v}")
    res = subprocess.run([bin_path], input="\n".join(lines), text=True, capture_output=True, check=True)
    ans = res.stdout.strip()
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(36, [a0, a1])
