import json, sys, zlib, subprocess
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(34)

# --- Record 0: Sheared Codebook ---
def encode_hamming74(nib):
    # nib is 0..15; data bits MSB-first at 1-based positions 3,5,6,7 -> 0-based 2,4,5,6
    d1 = (nib >> 3) & 1
    d2 = (nib >> 2) & 1
    d3 = (nib >> 1) & 1
    d4 = nib & 1
    p1 = d1 ^ d2 ^ d4
    p2 = d1 ^ d3 ^ d4
    p4 = d2 ^ d3 ^ d4
    return [p1, p2, d1, p4, d2, d3, d4]

def decode_hamming74(b):
    b = list(b)
    s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
    s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
    s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
    syn = s1 | (s2 << 1) | (s4 << 2)
    if syn != 0:
        b[syn - 1] ^= 1
    return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    cap = by_name["capture.json"]
    cal = by_name["codebook-calibration.json"]

    training = [(encode_hamming74(nib), obs) for nib, obs in cal["training"]]
    perm = []
    pol = []
    for slot in range(7):
        best = None
        for cpos in range(7):
            for pbit in (0, 1):
                errs = sum(1 for enc, obs in training if (enc[cpos] ^ pbit) != obs[slot])
                if best is None or errs < best[0]:
                    best = (errs, cpos, pbit)
        errs, cpos, pbit = best
        print(f"Rec0 slot {slot}: canon={cpos} pol={pbit} errs={errs}/{len(training)}")
        perm.append(cpos)
        pol.append(pbit)
    assert sorted(perm) == list(range(7))

    # Reconstruct exported planes -> words
    tag_to_slot = {x["tag"]: x["actual_plane"] for x in cal["plane_tags"]}
    W = cap["word_count"]
    bits_str = cap["bits"]
    assert len(bits_str) == 7 * W
    slot_planes = [None] * 7
    for pi, tag in enumerate(cap["planes"]):
        slot = tag_to_slot[tag]
        slot_planes[slot] = [int(c) for c in bits_str[pi * W : (pi + 1) * W]]

    nibbles = []
    for wi in range(W):
        cw = [0] * 7
        for slot in range(7):
            cw[perm[slot]] = slot_planes[slot][wi] ^ pol[slot]
        nibbles.append(decode_hamming74(cw))

    raw = bytes((nibbles[2*k] << 4) | nibbles[2*k + 1] for k in range(W // 2))
    msg_bytes = raw[:-4]
    crc_s = int.from_bytes(raw[-4:], "big")
    assert (zlib.crc32(msg_bytes) & 0xffffffff) == crc_s
    msg = msg_bytes.decode("ascii")
    ans = f"{msg}|{','.join(map(str, perm))}|{''.join(map(str, pol))}"
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Balanced Severance ---
def solve_rec1(data):
    j = data[0]["json"]
    V = j["vertices"]
    L = j["left_size"]
    edges = j["edges"]
    quotas = j["quotas"]

    cpp = r'''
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
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/balcut.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/balcut"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    lines = [f"{V} {L} {len(edges)} {len(quotas)}"]
    for u, v, w in edges:
        lines.append(f"{u} {v} {w}")
    for q in quotas:
        lines.append(f"{len(q['vertices'])} {q['left_count']} " + " ".join(map(str, q["vertices"])))
    res = subprocess.run([bin_path], input="\n".join(lines), text=True, capture_output=True, check=True)
    print(res.stderr.strip())
    ans = res.stdout.strip()
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(34, [a0, a1])
