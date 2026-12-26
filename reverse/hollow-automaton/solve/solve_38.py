import json, sys, hashlib, subprocess
from collections import defaultdict, Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(38)

# --- Record 0: Factory Interlock ---
def solve_rec0(data):
    j = data[0]["json"]
    M = j["machines"]
    jobs = j["jobs"]
    J = len(jobs)
    K = len(jobs[0])

    cpp = r'''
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
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/jobshop.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/jobshop"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    lines = [f"{M} {J} {K}"]
    for job in jobs:
        lines.append(" ".join(f"{m} {d}" for m, d in job))
    res = subprocess.run([bin_path], input="\n".join(lines), text=True, capture_output=True, check=True)
    ans = res.stdout.strip()
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Noncommuting Operations ---
def solve_rec1(data):
    j = data[0]["json"]
    p = j["p"]
    by_lbl = defaultdict(list)
    for lbl, x, y in j["probes"]:
        by_lbl[lbl].append((x, y))
    D = len(j["terminal"])

    ops = {}
    for lbl, pts in sorted(by_lbl.items()):
        # Majority changed coordinate i
        chg = Counter()
        for x, y in pts:
            for k in range(D):
                if x[k] != y[k]:
                    chg[k] += 1
        i_idx = chg.most_common(1)[0][0]
        # Try each j_idx != i_idx
        best = None
        for j_idx in range(D):
            if j_idx == i_idx:
                continue
            ab_cnt = Counter()
            for a_i in range(len(pts)):
                x1, y1 = pts[a_i]
                dy1 = (y1[i_idx] - x1[i_idx]) % p
                for b_i in range(a_i + 1, len(pts)):
                    x2, y2 = pts[b_i]
                    dy2 = (y2[i_idx] - x2[i_idx]) % p
                    dx = (x1[j_idx] - x2[j_idx]) % p
                    if dx != 0:
                        a = ((dy1 - dy2) * pow(dx, -1, p)) % p
                        if a != 0:
                            b = (dy1 - a * x1[j_idx]) % p
                            ab_cnt[(a, b)] += 1
            if ab_cnt:
                (a, b), _ = ab_cnt.most_common(1)[0]
                exact = 0
                for x, y in pts:
                    pred = list(x)
                    pred[i_idx] = (pred[i_idx] + a * pred[j_idx] + b) % p
                    if pred == y:
                        exact += 1
                if best is None or exact > best[0]:
                    best = (exact, j_idx, a, b)
        exact, j_idx, a, b = best
        ops[lbl] = (i_idx, j_idx, a, b)

    # Verify total probe mismatches == 10 and each has 1 false cell
    bad_probes = 0
    for lbl, x, y in j["probes"]:
        i_idx, j_idx, a, b = ops[lbl]
        pred = list(x)
        pred[i_idx] = (pred[i_idx] + a * pred[j_idx] + b) % p
        diffs = sum(1 for u, v in zip(pred, y) if u != v)
        if diffs > 0:
            assert diffs == 1
            bad_probes += 1
    print(f"Rec1 inferred {len(ops)} ops, bad_probes={bad_probes}")
    assert bad_probes == 10

    cells = list(j["terminal"])
    for lbl in reversed(j["program"]):
        i_idx, j_idx, a, b = ops[lbl]
        cells[i_idx] = (cells[i_idx] - a * cells[j_idx] - b) % p
    ans = ",".join(map(str, cells))
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(38, [a0, a1])
