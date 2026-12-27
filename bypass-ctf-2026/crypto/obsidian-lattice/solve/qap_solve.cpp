#include <algorithm>
#include <climits>
#include <cstdio>
#include <vector>
using namespace std;

int N;
int P[20][20];
bool allowed[20][20];
int W[20][20];
int D[20][20];
int order_i[20];
int pos_of[20];
int best_pos[20];
long long best_cost = LLONG_MAX;
int sol_count = 0;

// Precomputed sorted minimum nonzero distances for unassigned pairs
int min_d_global = INT_MAX;

void dfs(int depth, int used_mask, long long cur_cost) {
    if (cur_cost >= best_cost) return;
    if (depth == N) {
        if (cur_cost < best_cost) {
            best_cost = cur_cost;
            for (int i = 0; i < N; i++) best_pos[i] = pos_of[i];
            sol_count = 1;
        }
        return;
    }
    // Tight lower bound:
    // 1. For each remaining instrument i, min over available sites s of (P[i][s] + sum_{assigned j} W[i][j] * D[s][pos[j]])
    // 2. Plus for each remaining pair (i1, i2), W[i1][i2] * min_{avail s1 != s2} D[s1][s2]
    long long lb = cur_cost;
    int avail_sites[20], na = 0;
    for (int s = 0; s < N; s++) if (!(used_mask & (1 << s))) avail_sites[na++] = s;

    int min_pair_d = INT_MAX;
    for (int a = 0; a < na; a++) {
        for (int b = a + 1; b < na; b++) {
            int d = D[avail_sites[a]][avail_sites[b]];
            if (d < min_pair_d) min_pair_d = d;
        }
    }
    if (min_pair_d == INT_MAX) min_pair_d = 0;

    long long rem_w = 0;
    for (int d1 = depth; d1 < N; d1++) {
        int i = order_i[d1];
        long long best_i = LLONG_MAX;
        for (int a = 0; a < na; a++) {
            int s = avail_sites[a];
            if (!allowed[i][s]) continue;
            long long c = P[i][s];
            for (int dj = 0; dj < depth; dj++) {
                int j = order_i[dj];
                c += (long long)W[i][j] * D[s][pos_of[j]];
            }
            if (c < best_i) best_i = c;
        }
        if (best_i == LLONG_MAX) return; // infeasible
        lb += best_i;
        if (lb >= best_cost) return;
        for (int d2 = d1 + 1; d2 < N; d2++) {
            rem_w += W[i][order_i[d2]];
        }
    }
    lb += rem_w * min_pair_d;
    if (lb >= best_cost) return;

    int i = order_i[depth];
    // Try available sites ordered by immediate incremental cost
    pair<long long, int> cands[20];
    int nc = 0;
    for (int a = 0; a < na; a++) {
        int s = avail_sites[a];
        if (!allowed[i][s]) continue;
        long long inc = P[i][s];
        for (int dj = 0; dj < depth; dj++) {
            int j = order_i[dj];
            inc += (long long)W[i][j] * D[s][pos_of[j]];
        }
        cands[nc++] = {inc, s};
    }
    sort(cands, cands + nc);
    for (int k = 0; k < nc; k++) {
        long long nxt_cost = cur_cost + cands[k].first;
        if (nxt_cost >= best_cost) break;
        int s = cands[k].second;
        pos_of[i] = s;
        dfs(depth + 1, used_mask | (1 << s), nxt_cost);
    }
}

int main() {
    if (scanf("%d", &N) != 1) return 1;
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++)
            scanf("%d", &D[i][j]);
    for (int i = 0; i < N; i++) {
        for (int s = 0; s < N; s++) {
            int v;
            scanf("%d", &v);
            if (v < 0) { allowed[i][s] = false; P[i][s] = 0; }
            else { allowed[i][s] = true; P[i][s] = v; }
        }
    }
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++)
            scanf("%d", &W[i][j]);

    // Order instruments by (fewest allowed sites, highest total interaction weight)
    for (int i = 0; i < N; i++) order_i[i] = i;
    sort(order_i, order_i + N, [](int a, int b) {
        int ca = 0, cb = 0, wa = 0, wb = 0;
        for (int s = 0; s < N; s++) { ca += allowed[a][s]; cb += allowed[b][s]; wa += W[a][s]; wb += W[b][s]; }
        if (ca != cb) return ca < cb;
        return wa > wb;
    });

    dfs(0, 0, 0);
    printf("%lld", best_cost);
    for (int i = 0; i < N; i++) printf(" %d", best_pos[i]);
    printf("\n");
    return 0;
}
