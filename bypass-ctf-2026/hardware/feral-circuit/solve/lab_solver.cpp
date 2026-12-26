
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
