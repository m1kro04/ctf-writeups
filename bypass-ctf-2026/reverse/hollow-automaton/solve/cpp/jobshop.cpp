
#include <bits/stdc++.h>
#include <cassert>
using namespace std;

int M, J, K;
int mach[8][8], dur[8][8];
int rem_job[8][8]; // rem_job[j][p] = sum dur[j][p..K-1]
int best_ms = 1e9;
int best_seq[32];
int cur_seq[32];
int prog[8], jr[8], mr[8], rem_m[8];

struct State {
    uint64_t a, b;
    bool operator==(const State& o) const { return a == o.a && b == o.b; }
};
struct StateHash {
    size_t operator()(const State& s) const {
        uint64_t h = s.a * 0x9e3779b97f4a7c15ULL ^ (s.b * 0xbf58476d1ce4e5b9ULL);
        return (size_t)(h ^ (h >> 30));
    }
};

State encode_state() {
    uint64_t a = 0, b = 0;
    for (int i = 0; i < J; i++) a = (a << 3) | prog[i];
    for (int i = 0; i < J; i++) a = (a << 8) | jr[i];
    for (int i = 0; i < M; i++) b = (b << 10) | mr[i];
    return {a, b};
}

unordered_map<State, int, StateHash> best_seen;

int calc_lb() {
    int lb = 0;
    for (int i = 0; i < J; i++) lb = max(lb, jr[i] + rem_job[i][prog[i]]);
    for (int m = 0; m < M; m++) lb = max(lb, mr[m] + rem_m[m]);
    return lb;
}

// Pass 1: find minimum makespan
void dfs_min(int step) {
    int lb = calc_lb();
    if (lb >= best_ms) return;
    if (step == J * K) {
        int ms = 0;
        for (int i = 0; i < J; i++) ms = max(ms, jr[i]);
        if (ms < best_ms) best_ms = ms;
        return;
    }
    State st = encode_state();
    auto it = best_seen.find(st);
    if (it != best_seen.end() && it->second <= best_ms) return;
    best_seen[st] = best_ms;

    // Order jobs by earliest completion time
    pair<int, int> cands[8];
    int nc = 0;
    for (int j = 0; j < J; j++) if (prog[j] < K) {
        int p = prog[j];
        int m = mach[j][p];
        int fin = max(jr[j], mr[m]) + dur[j][p];
        cands[nc++] = {fin, j};
    }
    sort(cands, cands + nc);
    for (int i = 0; i < nc; i++) {
        int j = cands[i].second;
        int p = prog[j];
        int m = mach[j][p];
        int d = dur[j][p];
        int ojr = jr[j], omr = mr[m];
        int fin = max(ojr, omr) + d;
        prog[j]++; jr[j] = fin; mr[m] = fin; rem_m[m] -= d;
        dfs_min(step + 1);
        prog[j]--; jr[j] = ojr; mr[m] = omr; rem_m[m] += d;
    }
}

// Pass 2: find lexicographically smallest sequence achieving best_ms
unordered_set<State, StateHash> dead;
bool found_lex = false;

bool dfs_lex(int step) {
    int lb = calc_lb();
    if (lb > best_ms) return false;
    if (step == J * K) {
        int ms = 0;
        for (int i = 0; i < J; i++) ms = max(ms, jr[i]);
        if (ms == best_ms) {
            for (int i = 0; i < J * K; i++) best_seq[i] = cur_seq[i];
            return true;
        }
        return false;
    }
    State st = encode_state();
    if (dead.count(st)) return false;

    for (int j = 0; j < J; j++) if (prog[j] < K) {
        int p = prog[j];
        int m = mach[j][p];
        int d = dur[j][p];
        int ojr = jr[j], omr = mr[m];
        int fin = max(ojr, omr) + d;
        if (fin <= best_ms) {
            cur_seq[step] = j;
            prog[j]++; jr[j] = fin; mr[m] = fin; rem_m[m] -= d;
            if (dfs_lex(step + 1)) return true;
            prog[j]--; jr[j] = ojr; mr[m] = omr; rem_m[m] += d;
        }
    }
    dead.insert(st);
    return false;
}

int main() {
    cin >> M >> J >> K;
    for (int j = 0; j < J; j++) {
        for (int p = 0; p < K; p++) {
            cin >> mach[j][p] >> dur[j][p];
            rem_m[mach[j][p]] += dur[j][p];
        }
        rem_job[j][K] = 0;
        for (int p = K - 1; p >= 0; p--) rem_job[j][p] = rem_job[j][p + 1] + dur[j][p];
    }
    dfs_min(0);
    bool ok = dfs_lex(0);
    assert(ok);
    cout << best_ms << "|";
    for (int i = 0; i < J * K; i++) {
        if (i) cout << ",";
        cout << best_seq[i];
    }
    cout << "\n";
    return 0;
}
