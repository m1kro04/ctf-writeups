
#include <bits/stdc++.h>
using namespace std;

static inline long long floordiv(long long a, long long b) {
    long long q = a / b;
    long long r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) q--;
    return q;
}

int main() {
    int T; cin >> T;
    vector<long long> imp(T);
    for (int i = 0; i < T; i++) cin >> imp[i];
    long long xf, vf_lo, vf_hi, x0_lo, x0_hi, v0_lo, v0_hi, d_lo, d_hi, k_lo, k_hi, b_lo, b_hi;
    cin >> xf >> vf_lo >> vf_hi >> x0_lo >> x0_hi >> v0_lo >> v0_hi >> d_lo >> d_hi >> k_lo >> k_hi >> b_lo >> b_hi;
    int ng, corrupt, nr;
    cin >> ng;
    vector<long long> gains(ng);
    for (int i = 0; i < ng; i++) cin >> gains[i];
    cin >> corrupt >> nr;
    vector<int> rt(nr);
    vector<long long> rv(nr);
    for (int i = 0; i < nr; i++) cin >> rt[i] >> rv[i];

    vector<long long> xs(T);
    int surv = 0;
    for (long long d = d_lo; d <= d_hi; d++) {
        for (long long vf = vf_lo; vf <= vf_hi; vf++) {
            long long x = xf, v = vf;
            for (int t = T - 1; t >= 0; t--) {
                xs[t] = x; // position AFTER update on tick t
                x = x - v;
                v = v - imp[t] + floordiv(x, d);
            }
            if (x < x0_lo || x > x0_hi || v < v0_lo || v > v0_hi) continue;
            surv++;
            for (int k = (int)k_lo; k <= (int)k_hi; k++) {
                for (long long g : gains) {
                    // compute bias for each reading
                    long long bs[64];
                    for (int i = 0; i < nr; i++) {
                        int pt = rt[i] + k;
                        bs[i] = rv[i] - g * xs[pt];
                    }
                    // find mode
                    for (int i = 0; i < nr; i++) {
                        long long b = bs[i];
                        if (b < b_lo || b > b_hi) continue;
                        int cnt = 0;
                        for (int j = 0; j < nr; j++) if (bs[j] == b) cnt++;
                        if (cnt == nr - corrupt) {
                            cout << x << "," << v << "," << d << "," << vf << "," << k << "," << g << "," << b << "|";
                            vector<int> bad;
                            for (int j = 0; j < nr; j++) if (bs[j] != b) bad.push_back(rt[j]);
                            sort(bad.begin(), bad.end());
                            for (size_t j = 0; j < bad.size(); j++) {
                                if (j) cout << ",";
                                cout << bad[j];
                            }
                            cout << "\n";
                            break;
                        }
                    }
                }
            }
        }
    }
    cerr << "Survivors: " << surv << "\n";
    return 0;
}
