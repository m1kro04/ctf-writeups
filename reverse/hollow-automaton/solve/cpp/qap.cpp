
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
