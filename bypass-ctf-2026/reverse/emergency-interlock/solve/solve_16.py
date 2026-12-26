import hashlib
import json
import math
import os
import subprocess
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_16.json")) as f:
    p16 = json.load(f)

data = p16["evidence"][0]["json"]
P = data["p"]
probes = data["probes"]
ans_sha = data["answer_sha256"]
N = len(probes)
K = 29  # 1 + 7 + 21
prob = math.comb(N - 18, K) / math.comb(N, K)
print(f"N={N}, K={K}, clean prob={prob:.6f} (expected trials: {1/prob:.1f})")

# Build matrix rows (N x K) and y (N)
mat = []
ys = []
for xs, y in probes:
    row = [1] + list(xs)
    for i in range(7):
        for j in range(i + 1, 7):
            row.append((xs[i] * xs[j]) % P)
    mat.append(row)
    ys.append(y % P)

# Write data file and fast C RANSAC solver
dat_path = os.path.join(SCRATCH, "p16_data.txt")
with open(dat_path, "w") as f:
    f.write(f"{N} {K} {P}\n")
    for r, y in zip(mat, ys):
        f.write(" ".join(map(str, r)) + f" {y}\n")

c_code = r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

static int inv_tbl[257];
static int A_all[200][32];
static int Y_all[200];
static int N, K, P;

static uint64_t rng_state = 0x123456789abcdef1ULL;
static inline uint64_t xorshift64(void) {
    uint64_t x = rng_state;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    return rng_state = x;
}

int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "r");
    if (!f) return 1;
    if (fscanf(f, "%d %d %d", &N, &K, &P) != 3) return 1;
    for (int i = 0; i < N; i++) {
        for (int j = 0; j < K; j++) fscanf(f, "%d", &A_all[i][j]);
        fscanf(f, "%d", &Y_all[i]);
    }
    fclose(f);

    for (int a = 1; a < P; a++) {
        for (int b = 1; b < P; b++) {
            if ((a * b) % P == 1) { inv_tbl[a] = b; break; }
        }
    }

    int perm[200];
    for (int i = 0; i < N; i++) perm[i] = i;

    int M[32][33];
    int sol[32];

    for (long long it = 0; it < 2000000; it++) {
        // Partial Fisher-Yates for K rows
        for (int i = 0; i < K; i++) {
            int j = i + (int)(xorshift64() % (N - i));
            int tmp = perm[i]; perm[i] = perm[j]; perm[j] = tmp;
            int idx = perm[i];
            for (int c = 0; c < K; c++) M[i][c] = A_all[idx][c];
            M[i][K] = Y_all[idx];
        }
        // Gaussian elimination mod P
        int ok = 1;
        for (int col = 0; col < K; col++) {
            int piv = -1;
            for (int r = col; r < K; r++) {
                if (M[r][col] != 0) { piv = r; break; }
            }
            if (piv == -1) { ok = 0; break; }
            if (piv != col) {
                for (int c = col; c <= K; c++) {
                    int t = M[col][c]; M[col][c] = M[piv][c]; M[piv][c] = t;
                }
            }
            int iv = inv_tbl[M[col][col]];
            int *rc = M[col];
            for (int c = col; c <= K; c++) rc[c] = (rc[c] * iv) % P;
            for (int r = col + 1; r < K; r++) {
                int fval = M[r][col];
                if (fval) {
                    int *rr = M[r];
                    for (int c = col; c <= K; c++) {
                        int v = rr[c] - fval * rc[c];
                        v %= P;
                        if (v < 0) v += P;
                        rr[c] = v;
                    }
                }
            }
        }
        if (!ok) continue;
        // Back substitute
        for (int r = K - 1; r >= 0; r--) {
            int v = M[r][K];
            for (int c = r + 1; c < K; c++) {
                v -= M[r][c] * sol[c];
            }
            v %= P;
            if (v < 0) v += P;
            sol[r] = v;
        }
        // Quick check: count nonzero cross terms (indices 8..28) == 8
        int nz_cross = 0;
        for (int c = 8; c < K; c++) if (sol[c] != 0) nz_cross++;
        if (nz_cross != 8) continue;

        // Check errors across all N probes
        int bad = 0;
        for (int i = 0; i < N; i++) {
            int s = 0;
            for (int c = 0; c < K; c++) s += A_all[i][c] * sol[c];
            if (s % P != Y_all[i]) {
                bad++;
                if (bad > 18) break;
            }
        }
        if (bad == 18) {
            printf("FOUND iter=%lld:", it);
            for (int c = 0; c < K; c++) printf(" %d", sol[c]);
            printf("\n");
            return 0;
        }
    }
    fprintf(stderr, "Not found\n");
    return 2;
}
"""
c_path = os.path.join(SCRATCH, "p16_solve.c")
bin_path = os.path.join(SCRATCH, "p16_solve")
with open(c_path, "w") as f:
    f.write(c_code)

subprocess.run(["gcc", "-O3", c_path, "-o", bin_path], check=True)
out = subprocess.check_output([bin_path, dat_path], text=True).strip()
print("C output:", out)
coeffs = [int(x) for x in out.split(":")[1].split()]
assert len(coeffs) == K

# Verify in Python
bad = 0
for r, y in zip(mat, ys):
    val = sum(a * b for a, b in zip(r, coeffs)) % P
    if val != y:
        bad += 1
assert bad == 18
assert sum(1 for c in coeffs[8:] if c != 0) == 8

ans = ",".join(str(c) for c in coeffs)
print("Page 16 answer:", ans)
assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha

p17_str = decrypt_page(notes, 17, ans)
with open(os.path.join(PAGES_DIR, "page_17.json"), "w") as f:
    f.write(p17_str)
print("\n=== PAGE 17 ===")
print(p17_str[:4000])
