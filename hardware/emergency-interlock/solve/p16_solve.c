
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
