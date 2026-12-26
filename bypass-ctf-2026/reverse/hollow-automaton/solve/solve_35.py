import json, sys, hashlib, zlib, subprocess
from collections import defaultdict, Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(35)

# --- Record 0: Subset Transcript (MITM 17+17) ---
def solve_rec0(data):
    j = data[0]["json"]
    weights = j["weights"]
    N = len(weights)
    target_sum = j["sum"]
    target_chk = j["check"]
    K = 15

    cpp = r'''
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
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/mitm34.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/mitm34"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    inp = f"{N} {K} {target_sum} {target_chk}\n" + " ".join(map(str, weights)) + "\n"
    res = subprocess.run([bin_path], input=inp, text=True, capture_output=True, check=True)
    cands = [l.strip() for l in res.stdout.strip().splitlines() if l.strip()]
    print("Rec0 MITM cands:", cands)
    ans = None
    for c in cands:
        if hashlib.sha256(c.encode()).hexdigest() == j["answer_sha256"]:
            ans = c
            break
    assert ans is not None
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: State Echo ---
def solve_rec1(data):
    by_name = {f["name"]: f["json"] for f in data}
    ct = by_name["compound-traces.json"]
    rec = by_name["recording.json"]
    states = sorted(ct["states"])
    syms = list(ct["input_symbols"])
    traces = ct["traces"]

    # 1. Trusted first emission gives out[(s, a)]
    out_tbl = {}
    for tr in traces:
        key = (tr["start"], tr["inputs"][0])
        val = tr["outputs"][0]
        if key in out_tbl:
            assert out_tbl[key] == val
        out_tbl[key] = val
    assert len(out_tbl) == len(states) * len(syms)
    # Check distinct outputs per state
    for s in states:
        vals = [out_tbl[(s, a)] for a in syms]
        assert len(set(vals)) == len(syms)

    # 2. Infer next[(s, a)] by matching outputs[1] against out_tbl[(s', inputs[1])]!
    by_sa = defaultdict(list)
    for tr in traces:
        by_sa[(tr["start"], tr["inputs"][0])].append(tr)

    next_tbl = {}
    for s in states:
        for a in syms:
            trs = by_sa[(s, a)]
            scores = []
            for sp in states:
                hits = sum(1 for tr in trs if out_tbl[(sp, tr["inputs"][1])] == tr["outputs"][1])
                scores.append((hits, sp))
            scores.sort(reverse=True)
            assert scores[0][0] > scores[1][0], (s, a, scores[:3])
            next_tbl[(s, a)] = scores[0][1]

    # Verify ALL traces: exact end state, and every mismatch is ONLY at position 1!
    pos_mism = Counter()
    for tr in traces:
        cur = tr["start"]
        for i, (ch, ob) in enumerate(zip(tr["inputs"], tr["outputs"])):
            if out_tbl[(cur, ch)] != ob:
                pos_mism[i] += 1
            cur = next_tbl[(cur, ch)]
        assert cur == tr["end"], f"End mismatch on {tr}: got {cur}"
    print("Rec1 trace output mismatches by position:", dict(pos_mism))

    # 3. Decode recording.json
    inv_out = {(s, out_tbl[(s, a)]): (a, next_tbl[(s, a)]) for s in states for a in syms}
    cur = rec["initial"]
    inps = []
    for ob in rec["encoded"]:
        a, nxt = inv_out[(cur, ob)]
        inps.append(a)
        cur = nxt
    assert cur == rec["terminal"]
    msg = "".join(inps)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == rec["crc32"]

    # Transition table SHA-256: state ascending, input alphabet order
    tbl_lines = []
    for s in states:
        for a in syms:
            tbl_lines.append(f"{s},{a},{out_tbl[(s, a)]},{next_tbl[(s, a)]}")
    tbl_sha = hashlib.sha256("\n".join(tbl_lines).encode("ascii")).hexdigest()
    ans = f"{msg}|{tbl_sha}"
    print("Rec1 ans head:", ans[:100], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(35, [a0, a1])
