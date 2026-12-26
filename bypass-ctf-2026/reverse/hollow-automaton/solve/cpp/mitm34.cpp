
#include <bits/stdc++.h>
using namespace std;

struct Key {
    long long w;
    long long c;
    int k;
    bool operator==(const Key& o) const { return w == o.w && c == o.c && k == o.k; }
};
struct KeyHash {
    size_t operator()(const Key& x) const {
        uint64_t h = (uint64_t)x.w * 0x9e3779b97f4a7c15ULL;
        h ^= (uint64_t)x.c * 0xbf58476d1ce4e5b9ULL;
        h ^= (uint64_t)x.k * 0x94d049bb133111ebULL;
        return (size_t)(h ^ (h >> 30));
    }
};

int main() {
    int N, K;
    long long TW, TC;
    cin >> N >> K >> TW >> TC;
    vector<long long> W(N), C(N);
    for (int i = 0; i < N; i++) {
        cin >> W[i];
        long long p = i + 1;
        C[i] = p * p * p;
    }
    int L = N / 2;
    int R = N - L;
    unordered_map<Key, vector<int>, KeyHash> left;
    left.reserve(1 << L);
    for (int m = 0; m < (1 << L); m++) {
        int k = __builtin_popcount(m);
        if (k > K) continue;
        long long sw = 0, sc = 0;
        for (int i = 0; i < L; i++) if ((m >> i) & 1) { sw += W[i]; sc += C[i]; }
        if (sw <= TW && sc <= TC) {
            left[{sw, sc, k}].push_back(m);
        }
    }
    for (int m = 0; m < (1 << R); m++) {
        int k = __builtin_popcount(m);
        if (k > K) continue;
        long long sw = 0, sc = 0;
        for (int i = 0; i < R; i++) if ((m >> i) & 1) { sw += W[L + i]; sc += C[L + i]; }
        if (sw <= TW && sc <= TC) {
            Key need{TW - sw, TC - sc, K - k};
            auto it = left.find(need);
            if (it != left.end()) {
                for (int lm : it->second) {
                    vector<int> idxs;
                    for (int i = 0; i < L; i++) if ((lm >> i) & 1) idxs.push_back(i);
                    for (int i = 0; i < R; i++) if ((m >> i) & 1) idxs.push_back(L + i);
                    for (size_t i = 0; i < idxs.size(); i++) {
                        if (i) cout << ",";
                        cout << idxs[i];
                    }
                    cout << "\n";
                }
            }
        }
    }
    return 0;
}
