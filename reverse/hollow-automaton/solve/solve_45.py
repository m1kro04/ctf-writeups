import json, sys, itertools, random, subprocess
from collections import defaultdict, Counter
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(45)

# --- Record 0: Relative Datum ---
def apply_transform(p, axes, signs, scale, trans):
    return (
        scale * signs[0] * p[axes[0]] + trans[0],
        scale * signs[1] * p[axes[1]] + trans[1],
        scale * signs[2] * p[axes[2]] + trans[2],
    )

def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    rc = by_name["relative-control.json"]
    br = by_name["beacon-ranges.json"]

    frames = rc["frames"]
    gframe = rc["global_frame"]
    scales = rc["scales"]
    need_ties = rc["genuine_per_pair"]

    # Group ties by unordered frame pair
    pair_ties = defaultdict(list)
    for t in rc["ties"]:
        fa, fb = t["a"], t["b"]
        pair_ties[(fa, fb)].append((t["id"], t["a_local"], t["b_local"]))
        pair_ties[(fb, fa)].append((t["id"], t["b_local"], t["a_local"]))

    # BFS from global_frame (identity transform)
    transforms = {gframe: ((0, 1, 2), (1, 1, 1), 1, (0, 0, 0))}
    signed_perms = [(axes, signs) for axes in itertools.permutations((0, 1, 2))
                    for signs in itertools.product((1, -1), repeat=3)]

    while len(transforms) < len(frames):
        progressed = False
        for known in list(transforms.keys()):
            ka, ks, ksc, kt = transforms[known]
            for unk in frames:
                if unk in transforms:
                    continue
                tlist = pair_ties.get((known, unk))
                if not tlist:
                    continue
                gpts = [apply_transform(pa, ka, ks, ksc, kt) for _, pa, _ in tlist]
                lpts = [pb for _, _, pb in tlist]
                cands = []
                for sc in scales:
                    for axes, signs in signed_perms:
                        cnt = Counter()
                        for gp, lp in zip(gpts, lpts):
                            rp = (sc * signs[0] * lp[axes[0]],
                                  sc * signs[1] * lp[axes[1]],
                                  sc * signs[2] * lp[axes[2]])
                            cnt[(gp[0] - rp[0], gp[1] - rp[1], gp[2] - rp[2])] += 1
                        trans, votes = cnt.most_common(1)[0]
                        if votes == need_ties:
                            cands.append((axes, signs, sc, trans))
                if cands:
                    assert len(cands) == 1, (known, unk, cands)
                    transforms[unk] = cands[0]
                    progressed = True
        assert progressed, "Disconnected frame graph!"

    print("Rec0 transforms:", transforms)
    bad_ties = []
    for t in rc["ties"]:
        ga = apply_transform(t["a_local"], *transforms[t["a"]])
        gb = apply_transform(t["b_local"], *transforms[t["b"]])
        if ga != gb:
            bad_ties.append(t["id"])
    bad_ties.sort()
    print(f"Rec0 bad ties ({len(bad_ties)}): {bad_ties[:6]}...")

    # Convert all stations to global coordinates
    stations = []
    for st in br["stations"]:
        gp = apply_transform(st["local"], *transforms[st["frame"]])
        stations.append((st["id"], gp, st["squared_range"]))

    b_lo, b_hi = br["bounds"]
    gen_cnt = br["genuine_ranges"]

    # Trilateration RANSAC: 4 stations -> 3x3 linear system
    rng = random.Random(42)
    found_beacons = {}
    for _ in range(10000):
        sub = rng.sample(stations, 4)
        _, s0, r0 = sub[0]
        n0 = s0[0]**2 + s0[1]**2 + s0[2]**2
        A = []
        b = []
        for _, si, ri in sub[1:]:
            ni = si[0]**2 + si[1]**2 + si[2]**2
            A.append([2*(si[0] - s0[0]), 2*(si[1] - s0[1]), 2*(si[2] - s0[2])])
            b.append((ni - n0) - (ri - r0))
        try:
            sol = np.linalg.solve(np.array(A, dtype=np.float64), np.array(b, dtype=np.float64))
        except np.linalg.LinAlgError:
            continue
        xi, yi, zi = [int(round(v)) for v in sol]
        if not (b_lo <= xi <= b_hi and b_lo <= yi <= b_hi and b_lo <= zi <= b_hi):
            continue
        pt = (xi, yi, zi)
        if pt in found_beacons:
            continue
        hits = sum(1 for _, (sx, sy, sz), r2 in stations if (xi - sx)**2 + (yi - sy)**2 + (zi - sz)**2 == r2)
        if hits >= 10:
            found_beacons[pt] = hits
            print(f"Rec0 candidate beacon {pt} matches {hits}/{len(stations)} stations")
            if hits == gen_cnt:
                pass

    true_cands = [pt for pt, h in found_beacons.items() if h == gen_cnt]
    assert len(true_cands) == 1, found_beacons
    bx, by, bz = true_cands[0]
    bad_ranges = sorted(sid for sid, (sx, sy, sz), r2 in stations
                        if (bx - sx)**2 + (by - sy)**2 + (bz - sz)**2 != r2)
    print(f"Rec0 beacon=({bx},{by},{bz}), bad_ranges={len(bad_ranges)}")
    ans = f"{bx},{by},{bz}|{','.join(bad_ties)}|{','.join(bad_ranges)}"
    print("Rec0 ans head:", ans[:120], "...")
    return ans

# --- Record 1: Locked Circuit: Clockwork Labyrinth ---
def solve_rec1(data):
    j = data[0]["json"]
    rows = j["rows"]
    tlim = j["time_limit"]
    H = len(rows)
    W = len(rows[0])

    cpp = r'''
#include <bits/stdc++.h>
#include <cassert>
using namespace std;

// kd_state for 3 keys/doors: each in {0: unpicked, 1: picked+closed, 2: picked+open} -> 0..26
// sw_mask: 4 bits (0..15)
// t5: 0..4
// cell_id: 0..NC-1

int H, W, TLIM;
vector<string> grid;
int cell_id[32][32];
int cell_r[400], cell_c[400];
char cell_ch[400];
int NC = 0;
int S_cell = -1, X_cell = -1;

// Move order: D, L, R, U, W (lexicographic!)
const int DR[5] = {1, 0, 0, -1, 0};
const int DC[5] = {0, -1, 1, 0, 0};
const char MNAME[5] = {'D', 'L', 'R', 'U', 'W'};

inline int encode(int cid, int kd, int sw, int t5) {
    return (((cid * 27 + kd) * 16 + sw) * 5 + t5);
}

// Compute transition from (cid, kd, sw, t5) via move m (0..4). Returns -1 if illegal, else (next_state, cost).
pair<int, int> step(int cid, int kd, int sw, int t5, int m) {
    if (m == 4) {
        // Wait W: cost 1, does not toggle/collect, allowed anywhere
        int nt5 = (t5 + 1) % 5;
        return {encode(cid, kd, sw, nt5), 1};
    }
    int nr = cell_r[cid] + DR[m];
    int nc = cell_c[cid] + DC[m];
    if (nr < 0 || nr >= H || nc < 0 || nc >= W) return {-1, 0};
    int ncid = cell_id[nr][nc];
    if (ncid < 0) return {-1, 0};
    char ch = cell_ch[ncid];
    int cost = (ch == '~') ? 3 : 1;
    int nt5 = (t5 + cost) % 5;

    // Decode kd
    int k0 = kd % 3, k1 = (kd / 3) % 3, k2 = kd / 9;
    int nsw = sw;

    if (ch == 'a') { if (k0 == 0) k0 = 1; }
    else if (ch == 'b') { if (k1 == 0) k1 = 1; }
    else if (ch == 'c') { if (k2 == 0) k2 = 1; }
    else if (ch == 'A') { if (k0 == 0) return {-1, 0}; if (k0 == 1) k0 = 2; }
    else if (ch == 'B') { if (k1 == 0) return {-1, 0}; if (k1 == 1) k1 = 2; }
    else if (ch == 'C') { if (k2 == 0) return {-1, 0}; if (k2 == 1) k2 = 2; }
    else if (ch == '1') { nsw ^= 1; }
    else if (ch == '2') { nsw ^= 2; }
    else if (ch == '3') { nsw ^= 4; }
    else if (ch == '4') { nsw ^= 8; }
    else if (ch == '!') { if (sw != 15) return {-1, 0}; }
    else if (ch == '%') { if ((sw & 5) != 5) return {-1, 0}; }
    else if (ch == '?') { if (nt5 != 0 && nt5 != 1) return {-1, 0}; }
    else if (ch == 'X') {
        if (k0 != 2 || k1 != 2 || k2 != 2 || sw != 15) return {-1, 0};
    }

    int nkd = k0 + k1 * 3 + k2 * 9;
    return {encode(ncid, nkd, nsw, nt5), cost};
}

int main() {
    cin >> H >> W >> TLIM;
    grid.resize(H);
    for (int r = 0; r < H; r++) {
        cin >> grid[r];
        for (int c = 0; c < W; c++) {
            if (grid[r][c] == '#') {
                cell_id[r][c] = -1;
            } else {
                cell_id[r][c] = NC;
                cell_r[NC] = r; cell_c[NC] = c; cell_ch[NC] = grid[r][c];
                if (grid[r][c] == 'S') S_cell = NC;
                if (grid[r][c] == 'X') X_cell = NC;
                NC++;
            }
        }
    }
    int NS = NC * 27 * 16 * 5;
    const int INF = 1e9;
    vector<int> dist_fwd(NS, INF);
    // Forward Dijkstra (bucket queue since costs are 1 or 3!)
    vector<vector<int>> buckets(TLIM + 4);
    int start_st = encode(S_cell, 0, 0, 0);
    dist_fwd[start_st] = 0;
    buckets[0].push_back(start_st);

    // Also store reverse edges only for reachable states to build exact backward shortest distances!
    vector<vector<pair<int, int>>> rev_adj(NS);

    int best_T = INF;
    for (int d = 0; d <= TLIM; d++) {
        auto& b = buckets[d];
        for (size_t idx = 0; idx < b.size(); idx++) {
            int st = b[idx];
            if (dist_fwd[st] != d) continue;
            int tmp = st;
            int t5 = tmp % 5; tmp /= 5;
            int sw = tmp % 16; tmp /= 16;
            int kd = tmp % 27; tmp /= 27;
            int cid = tmp;
            if (cid == X_cell && kd == 26 && sw == 15) {
                best_T = min(best_T, d);
                continue; // don't leave X
            }
            if (d >= best_T) continue;
            for (int m = 0; m < 5; m++) {
                auto [nst, cost] = step(cid, kd, sw, t5, m);
                if (nst < 0) continue;
                int nd = d + cost;
                if (nd <= TLIM && nd <= best_T) {
                    rev_adj[nst].push_back({st, cost});
                    if (nd < dist_fwd[nst]) {
                        dist_fwd[nst] = nd;
                        buckets[nd].push_back(nst);
                    }
                }
            }
        }
    }
    assert(best_T <= TLIM);
    cerr << "best_T = " << best_T << "\n";

    // Backward Dijkstra from (X_cell, 26, 15, best_T % 5)
    vector<int> dist_bwd(NS, INF);
    vector<vector<int>> bbuckets(best_T + 4);
    int goal_st = encode(X_cell, 26, 15, best_T % 5);
    dist_bwd[goal_st] = 0;
    bbuckets[0].push_back(goal_st);
    for (int d = 0; d <= best_T; d++) {
        auto& b = bbuckets[d];
        for (size_t idx = 0; idx < b.size(); idx++) {
            int st = b[idx];
            if (dist_bwd[st] != d) continue;
            for (auto [pst, cost] : rev_adj[st]) {
                int nd = d + cost;
                if (nd <= best_T && nd < dist_bwd[pst]) {
                    dist_bwd[pst] = nd;
                    bbuckets[nd].push_back(pst);
                }
            }
        }
    }
    assert(dist_bwd[start_st] == best_T);

    // Greedy forward lexicographic reconstruction
    string moves;
    int cur = start_st;
    int t = 0;
    while (cur != goal_st) {
        int tmp = cur;
        int t5 = tmp % 5; tmp /= 5;
        int sw = tmp % 16; tmp /= 16;
        int kd = tmp % 27; tmp /= 27;
        int cid = tmp;
        bool moved = false;
        for (int m = 0; m < 5; m++) {
            auto [nst, cost] = step(cid, kd, sw, t5, m);
            if (nst < 0) continue;
            if (t + cost + dist_bwd[nst] == best_T) {
                moves.push_back(MNAME[m]);
                cur = nst;
                t += cost;
                moved = true;
                break;
            }
        }
        assert(moved);
    }
    cout << best_T << "|" << moves << "\n";
    return 0;
}
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/labyrinth.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/labyrinth"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    inp = f"{H} {W} {tlim}\n" + "\n".join(rows) + "\n"
    res = subprocess.run([bin_path], input=inp, text=True, capture_output=True, check=True)
    print(res.stderr.strip())
    ans = res.stdout.strip()
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(45, [a0, a1])
