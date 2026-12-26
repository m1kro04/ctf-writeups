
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
