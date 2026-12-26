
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
