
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
