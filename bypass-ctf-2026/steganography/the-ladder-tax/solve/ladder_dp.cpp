#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <algorithm>
using namespace std;

static const int N = 43;
static const int RL_MAX = 4;
static const int DL_MAX = 6;
static const int TURNS_MAX = 22;
static const int MOD_S = 11;

// Index: ((((((r * 43 + c) * 5 + rl) * 7 + dl) * 23 + turns) * 2 + dir) * 11 + st)
static inline int idx(int r, int c, int rl, int dl, int t, int d, int st) {
    return ((((((r * N + c) * (RL_MAX + 1) + rl) * (DL_MAX + 1) + dl) * (TURNS_MAX + 1) + t) * 2 + d) * MOD_S + st);
}

static const int TOTAL_STATES = N * N * (RL_MAX + 1) * (DL_MAX + 1) * (TURNS_MAX + 1) * 2 * MOD_S;
static const uint32_t INF = 0xFFFFFFFFu;

int M[N][N];
int prim_base[N][N];
int sec_val[N][N];
int stamp_val[N][N];

int main() {
    for (int r = 0; r < N; r++) {
        for (int c = 0; c < N; c++) {
            if (scanf("%d", &M[r][c]) != 1) return 1;
            int v = M[r][c];
            prim_base[r][c] = v & 15;
            sec_val[r][c] = ((131 * r + 197 * c + 53 * v) ^ ((r + 1) * (c + 1))) % 997;
            stamp_val[r][c] = (((r + 1) * (c + 1)) ^ v) % 11;
        }
    }

    vector<uint32_t> dp(TOTAL_STATES, INF);
    vector<uint8_t> par(TOTAL_STATES, 255);
    vector<uint8_t> ties(TOTAL_STATES, 0);

    // Initial moves from (0, 0)
    // move_code: 0=R1, 1=D1, 2=R3, 3=D3; prev_dir: 0=R, 1=D, 2=START
    auto try_init = [&](int nr, int nc, int rl, int dl, int dir, int mcode, int lad) {
        if (nr >= N || nc >= N) return;
        uint32_t p = prim_base[nr][nc] + (lad ? 4 : 0);
        uint32_t sc = sec_val[nr][nc];
        uint32_t cost = (p << 16) | sc;
        int st = stamp_val[nr][nc];
        int id = idx(nr, nc, rl, dl, 0, dir, st);
        if (cost < dp[id]) {
            dp[id] = cost;
            par[id] = (uint8_t)(mcode * 3 + 2);
            ties[id] = 0;
        } else if (cost == dp[id]) {
            ties[id] = 1;
        }
    };

    try_init(0, 1, 0, 0, 0, 0, 0);
    try_init(1, 0, 0, 0, 1, 1, 0);
    if (M[0][0] & 16) try_init(0, 3, 1, 0, 0, 2, 1);
    if (M[0][0] & 32) try_init(3, 0, 0, 1, 1, 3, 1);

    for (int r = 0; r < N; r++) {
        for (int c = 0; c < N; c++) {
            if (r == 0 && c == 0) continue;
            if (r == N - 1 && c == N - 1) continue;
            bool can_r3 = ((M[r][c] & 16) != 0) && (c + 3 < N);
            bool can_d3 = ((M[r][c] & 32) != 0) && (r + 3 < N);
            bool can_r1 = (c + 1 < N);
            bool can_d1 = (r + 1 < N);

            // Max remaining rightward/downward ladders check for pruning
            int max_rem_r3 = (N - 1 - c) / 3;
            int max_rem_d3 = (N - 1 - r) / 3;
            int min_rl = max(0, RL_MAX - max_rem_r3);
            int min_dl = max(0, DL_MAX - max_rem_d3);

            int base_rc = (r * N + c) * (RL_MAX + 1);
            for (int rl = min_rl; rl <= RL_MAX; rl++) {
                if (rl * 3 > c) break;
                for (int dl = min_dl; dl <= DL_MAX; dl++) {
                    if (dl * 3 > r) break;
                    int base_rldl = ((base_rc + rl) * (DL_MAX + 1) + dl) * (TURNS_MAX + 1);
                    for (int t = 0; t <= TURNS_MAX; t++) {
                        for (int d = 0; d < 2; d++) {
                            int base_st = ((base_rldl + t) * 2 + d) * MOD_S;
                            for (int st = 0; st < MOD_S; st++) {
                                uint32_t cur = dp[base_st + st];
                                if (cur == INF) continue;
                                uint32_t cur_p = cur >> 16;
                                uint32_t cur_s = cur & 0xFFFFu;

                                // 0: R1
                                if (can_r1) {
                                    int nt = t + (d != 0 ? 1 : 0);
                                    if (nt <= TURNS_MAX) {
                                        int nr = r, nc = c + 1;
                                        int nst = st + stamp_val[nr][nc];
                                        if (nst >= MOD_S) nst -= MOD_S;
                                        uint32_t ncst = ((cur_p + prim_base[nr][nc]) << 16) | (cur_s + sec_val[nr][nc]);
                                        int nid = idx(nr, nc, rl, dl, nt, 0, nst);
                                        if (ncst < dp[nid]) {
                                            dp[nid] = ncst;
                                            par[nid] = (uint8_t)(0 * 3 + d);
                                            ties[nid] = ties[base_st + st];
                                        } else if (ncst == dp[nid]) {
                                            ties[nid] = 1;
                                        }
                                    }
                                }
                                // 1: D1
                                if (can_d1) {
                                    int nt = t + (d != 1 ? 1 : 0);
                                    if (nt <= TURNS_MAX) {
                                        int nr = r + 1, nc = c;
                                        int nst = st + stamp_val[nr][nc];
                                        if (nst >= MOD_S) nst -= MOD_S;
                                        uint32_t ncst = ((cur_p + prim_base[nr][nc]) << 16) | (cur_s + sec_val[nr][nc]);
                                        int nid = idx(nr, nc, rl, dl, nt, 1, nst);
                                        if (ncst < dp[nid]) {
                                            dp[nid] = ncst;
                                            par[nid] = (uint8_t)(1 * 3 + d);
                                            ties[nid] = ties[base_st + st];
                                        } else if (ncst == dp[nid]) {
                                            ties[nid] = 1;
                                        }
                                    }
                                }
                                // 2: R3
                                if (can_r3 && rl < RL_MAX) {
                                    int nt = t + (d != 0 ? 1 : 0);
                                    if (nt <= TURNS_MAX) {
                                        int nr = r, nc = c + 3;
                                        int nst = st + stamp_val[nr][nc];
                                        if (nst >= MOD_S) nst -= MOD_S;
                                        uint32_t ncst = ((cur_p + prim_base[nr][nc] + 4) << 16) | (cur_s + sec_val[nr][nc]);
                                        int nid = idx(nr, nc, rl + 1, dl, nt, 0, nst);
                                        if (ncst < dp[nid]) {
                                            dp[nid] = ncst;
                                            par[nid] = (uint8_t)(2 * 3 + d);
                                            ties[nid] = ties[base_st + st];
                                        } else if (ncst == dp[nid]) {
                                            ties[nid] = 1;
                                        }
                                    }
                                }
                                // 3: D3
                                if (can_d3 && dl < DL_MAX) {
                                    int nt = t + (d != 1 ? 1 : 0);
                                    if (nt <= TURNS_MAX) {
                                        int nr = r + 3, nc = c;
                                        int nst = st + stamp_val[nr][nc];
                                        if (nst >= MOD_S) nst -= MOD_S;
                                        uint32_t ncst = ((cur_p + prim_base[nr][nc] + 4) << 16) | (cur_s + sec_val[nr][nc]);
                                        int nid = idx(nr, nc, rl, dl + 1, nt, 1, nst);
                                        if (ncst < dp[nid]) {
                                            dp[nid] = ncst;
                                            par[nid] = (uint8_t)(3 * 3 + d);
                                            ties[nid] = ties[base_st + st];
                                        } else if (ncst == dp[nid]) {
                                            ties[nid] = 1;
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    int id0 = idx(N - 1, N - 1, RL_MAX, DL_MAX, TURNS_MAX, 0, 5);
    int id1 = idx(N - 1, N - 1, RL_MAX, DL_MAX, TURNS_MAX, 1, 5);
    fprintf(stderr, "Finish dir=0: p=%u s=%u ties=%d | dir=1: p=%u s=%u ties=%d\n",
            dp[id0] >> 16, dp[id0] & 0xFFFFu, ties[id0],
            dp[id1] >> 16, dp[id1] & 0xFFFFu, ties[id1]);

    int best_d = (dp[id0] <= dp[id1]) ? 0 : 1;
    int cur_id = (best_d == 0) ? id0 : id1;
    if (dp[cur_id] == INF) {
        fprintf(stderr, "NO SOLUTION!\n");
        return 2;
    }

    struct Step { int r, c, lad; };
    vector<Step> path;
    int r = N - 1, c = N - 1, rl = RL_MAX, dl = DL_MAX, t = TURNS_MAX, d = best_d, st = 5;
    while (true) {
        int id = idx(r, c, rl, dl, t, d, st);
        uint8_t pcode = par[id];
        int mcode = pcode / 3;
        int prev_d = pcode % 3;
        int lad = (mcode >= 2) ? 1 : 0;
        path.push_back({r, c, lad});
        int prev_st = (st - stamp_val[r][c] + MOD_S) % MOD_S;
        if (mcode == 0) c -= 1;
        else if (mcode == 1) r -= 1;
        else if (mcode == 2) { c -= 3; rl -= 1; }
        else if (mcode == 3) { r -= 3; dl -= 1; }
        if (prev_d == 2) {
            path.push_back({0, 0, 0});
            break;
        }
        if (prev_d != d) t -= 1;
        d = prev_d;
        st = prev_st;
    }
    reverse(path.begin(), path.end());
    printf("[");
    for (size_t i = 0; i < path.size(); i++) {
        if (i) printf(",");
        printf("[%d,%d,%d]", path[i].r, path[i].c, path[i].lad);
    }
    printf("]\n");
    return 0;
}
