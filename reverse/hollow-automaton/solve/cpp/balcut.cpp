
#include <bits/stdc++.h>
using namespace std;

int main() {
    int V, L, E, Q;
    cin >> V >> L >> E >> Q;
    vector<int> eu(E), ev(E), ew(E);
    for (int i = 0; i < E; i++) cin >> eu[i] >> ev[i] >> ew[i];
    vector<int> qmask(Q), qcnt(Q);
    for (int i = 0; i < Q; i++) {
        int sz, cnt;
        cin >> sz >> cnt;
        int m = 0;
        for (int k = 0; k < sz; k++) { int v; cin >> v; m |= (1 << v); }
        qmask[i] = m;
        qcnt[i] = cnt;
    }

    // Enumerate all subsets of {1..V-1} of size L-1 (vertex 0 always in left)
    // Wait: lexicographic smallest ascending left vertex vector corresponds to:
    // comparing two sorted lists of size L: smaller smallest differing vertex -> bitmask with LOWER bit set first!
    // Wait: let's compare directly as vector<int> when cost ties!
    int M = V - 1;
    int K = L - 1;
    long long best_cost = (1LL << 60);
    vector<int> best_vec;
    int valid_cnt = 0;

    // Gosper's hack to iterate all K-subsets of 0..M-1
    int comb = (1 << K) - 1;
    int limit = 1 << M;
    while (comb < limit) {
        int mask = (comb << 1) | 1; // vertex 0 is bit 0
        bool ok = true;
        for (int q = 0; q < Q; q++) {
            if (__builtin_popcount(mask & qmask[q]) != qcnt[q]) {
                ok = false;
                break;
            }
        }
        if (ok) {
            valid_cnt++;
            long long cost = 0;
            for (int e = 0; e < E; e++) {
                int a = (mask >> eu[e]) & 1;
                int b = (mask >> ev[e]) & 1;
                if (a != b) cost += ew[e];
            }
            if (cost <= best_cost) {
                vector<int> vec;
                for (int v = 0; v < V; v++) if ((mask >> v) & 1) vec.push_back(v);
                if (cost < best_cost || vec < best_vec) {
                    best_cost = cost;
                    best_vec = vec;
                }
            }
        }
        int c = comb & -comb;
        int r = comb + c;
        comb = (((r ^ comb) >> 2) / c) | r;
    }
    cerr << "Valid partitions: " << valid_cnt << "\n";
    cout << best_cost << "|";
    for (size_t i = 0; i < best_vec.size(); i++) {
        if (i) cout << ",";
        cout << best_vec[i];
    }
    cout << "\n";
    return 0;
}
