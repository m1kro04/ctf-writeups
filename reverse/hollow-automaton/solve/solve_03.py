import json, sys, hashlib, itertools, random
from collections import Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(3)

# --- Record 0 ---
def solve_rec0(data):
    j = data[0]["json"]
    asmb = j["assembly"]
    # Inspect logical column ranges
    for col in range(4):
        vals = sorted(set(row[0][col] for row in asmb))
        print(f"Rec0 logical col {col}: n={len(vals)} vals={vals[:12]}")

    # Find permutation and mask: phys[i] = log[perm[i]] ^ mask[i]
    best = None
    for perm in itertools.permutations(range(4)):
        mask = []
        for i in range(4):
            c = Counter(row[1][i] ^ row[0][perm[i]] for row in asmb)
            mask.append(c.most_common(1)[0][0])
        exact = sum(1 for row in asmb if all((row[0][perm[i]] ^ mask[i]) == row[1][i] for i in range(4)))
        if best is None or exact > best[0]:
            best = (exact, perm, mask)
    exact, perm, mask = best
    print(f"Rec0 perm={perm} mask={mask} exact={exact}/{len(asmb)}")

    inv_perm = [0]*4
    for i, p in enumerate(perm):
        inv_perm[p] = i

    def dec(phys):
        return tuple(phys[inv_perm[k]] ^ mask[inv_perm[k]] for k in range(4))

    traces = j["traces"]
    # Check decoded opcodes in traces and program
    prog = [dec(x) for x in j["program"]]
    opcodes = sorted(set(x[0] for x in prog))
    print("Rec0 prog opcodes:", opcodes)
    for op in opcodes:
        print(f"  op {op}: a in [{min(x[1] for x in prog if x[0]==op)}..{max(x[1] for x in prog if x[0]==op)}], "
              f"b in [{min(x[2] for x in prog if x[0]==op)}..{max(x[2] for x in prog if x[0]==op)}], "
              f"c in [{min(x[3] for x in prog if x[0]==op)}..{max(x[3] for x in prog if x[0]==op)}]")

    # Test both interpretations (cell[b], cell[c] vs imm b, c) across all 24 opcode assignments
    def run_op(mode, name, reg, a, b, c):
        if name == "XOR":
            if mode == "cell":
                reg[a] ^= (reg[b] ^ reg[c])
            else:
                reg[a] ^= (b ^ c)
        elif name == "ADD":
            if mode == "cell":
                reg[a] = (reg[a] + reg[b] - reg[c]) & 0xff
            else:
                reg[a] = (reg[a] + b - c) & 0xff
        elif name == "ROL":
            r = reg[b] & 7
            v = reg[a]
            reg[a] = ((v << r) | (v >> (8 - r))) & 0xff if r else v
        elif name == "SWAP":
            reg[a], reg[b] = reg[b], reg[a]

    dec_traces = [(t[0], [dec(x) for x in t[1]], t[2]) for t in traces]
    found = None
    for mode in ["cell", "imm", "cell_bc_diff"]:
        if mode == "cell_bc_diff":
            continue
        for names in itertools.permutations(["XOR", "ADD", "ROL", "SWAP"]):
            omap = dict(zip(opcodes, names))
            ok = True
            for bef, ins, aft in dec_traces:
                reg = list(bef)
                for op, a, b, c in ins:
                    run_op(mode, omap[op], reg, a, b, c)
                if reg != aft:
                    ok = False
                    break
            if ok:
                found = (mode, omap)
                break
        if found:
            break
    assert found is not None, "Could not match traces!"
    mode, omap = found
    print("Rec0 matched! mode=", mode, "omap=", omap)

    # Invert program on terminal
    reg = list(j["terminal"])
    for op, a, b, c in reversed(prog):
        name = omap[op]
        if name == "XOR":
            if mode == "cell":
                assert a != b and a != c
                reg[a] ^= (reg[b] ^ reg[c])
            else:
                reg[a] ^= (b ^ c)
        elif name == "ADD":
            if mode == "cell":
                assert a != b and a != c
                reg[a] = (reg[a] - reg[b] + reg[c]) & 0xff
            else:
                reg[a] = (reg[a] - b + c) & 0xff
        elif name == "ROL":
            assert a != b
            r = reg[b] & 7
            v = reg[a]
            reg[a] = ((v >> r) | (v << (8 - r))) & 0xff if r else v
        elif name == "SWAP":
            reg[a], reg[b] = reg[b], reg[a]

    # Forward verify!
    chk = list(reg)
    for op, a, b, c in prog:
        run_op(mode, omap[op], chk, a, b, c)
    assert chk == j["terminal"]
    ans = bytes(reg).hex()
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Sparse Quadratic over F257 with 18 outliers ---
def solve_rec1(data):
    import subprocess, tempfile, os
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"]
    # Build C++ RANSAC solver for 29 vars mod 257 (blazing fast)
    cpp = r'''
#include <bits/stdc++.h>
using namespace std;

const int P = 257;
int inv_tab[P];

int main() {
    for (int i = 1; i < P; i++) {
        int r = 1, a = i, e = P - 2;
        while (e) { if (e & 1) r = r * a % P; a = a * a % P; e >>= 1; }
        inv_tab[i] = r;
    }
    int N;
    cin >> N;
    vector<array<int, 30>> rows(N);
    for (int i = 0; i < N; i++) {
        int x[7], y;
        for (int k = 0; k < 7; k++) cin >> x[k];
        cin >> y;
        int col = 0;
        rows[i][col++] = 1;
        for (int k = 0; k < 7; k++) rows[i][col++] = x[k] % P;
        for (int a = 0; a < 7; a++)
            for (int b = a + 1; b < 7; b++)
                rows[i][col++] = (x[a] * x[b]) % P;
        rows[i][29] = y % P;
    }
    mt19937 rng(123456);
    vector<int> idx(N);
    iota(idx.begin(), idx.end(), 0);
    int M[29][30];
    int sol[29];
    for (int trial = 0; trial < 200000; trial++) {
        for (int i = 0; i < 29; i++) {
            int j = i + rng() % (N - i);
            swap(idx[i], idx[j]);
        }
        for (int r = 0; r < 29; r++)
            for (int c = 0; c < 30; c++)
                M[r][c] = rows[idx[r]][c];
        bool ok = true;
        for (int col = 0; col < 29; col++) {
            int piv = -1;
            for (int r = col; r < 29; r++) if (M[r][col]) { piv = r; break; }
            if (piv == -1) { ok = false; break; }
            if (piv != col) for (int c = col; c < 30; c++) swap(M[col][c], M[piv][c]);
            int inv = inv_tab[M[col][col]];
            for (int c = col; c < 30; c++) M[col][c] = M[col][c] * inv % P;
            for (int r = 0; r < 29; r++) if (r != col && M[r][col]) {
                int f = M[r][col];
                for (int c = col; c < 30; c++) {
                    M[r][c] = (M[r][c] - f * M[col][c]) % P;
                    if (M[r][c] < 0) M[r][c] += P;
                }
            }
        }
        if (!ok) continue;
        for (int c = 0; c < 29; c++) sol[c] = M[c][29];
        int match = 0;
        for (int i = 0; i < N; i++) {
            int s = 0;
            for (int c = 0; c < 29; c++) s += rows[i][c] * sol[c];
            if (s % P == rows[i][29]) match++;
        }
        if (match >= N - 18) {
            for (int c = 0; c < 29; c++) {
                if (c) cout << ",";
                cout << sol[c];
            }
            cout << "\n";
            cerr << "Found at trial " << trial << " match=" << match << "\n";
            return 0;
        }
    }
    return 1;
}
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/ransac257.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/ransac257"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    inp = [str(len(probes))]
    for xs, y in probes:
        inp.append(" ".join(map(str, xs)) + f" {y}")
    res = subprocess.run([bin_path], input="\n".join(inp), text=True, capture_output=True, check=True)
    print(res.stderr.strip())
    ans = res.stdout.strip()
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(3, [a0, a1])
