
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

#define P 257
#define N 100
#define M 29

int F[N][M], Y[N], INV[P];

int main() {
    for (int i = 1; i < P; i++) {
        int r = 1, a = i, e = P - 2;
        while (e) { if (e & 1) r = (r * a) % P; a = (a * a) % P; e >>= 1; }
        INV[i] = r;
    }
    for (int i = 0; i < N; i++) {
        for (int j = 0; j < M; j++) scanf("%d", &F[i][j]);
        scanf("%d", &Y[i]);
    }
    uint64_t seed = 0x123456789abcdefULL;
    int idx[N];
    for (int i = 0; i < N; i++) idx[i] = i;
    int A[M][M + 1], sol[M];
    for (int trial = 1; trial <= 500000; trial++) {
        // Partial Fisher-Yates for M elements
        for (int i = 0; i < M; i++) {
            seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
            int j = i + (int)(seed % (N - i));
            int tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp;
            for (int c = 0; c < M; c++) A[i][c] = F[idx[i]][c];
            A[i][M] = Y[idx[i]];
        }
        // Gaussian elimination mod 257
        int ok = 1;
        for (int c = 0; c < M; c++) {
            int piv = -1;
            for (int r = c; r < M; r++) if (A[r][c]) { piv = r; break; }
            if (piv == -1) { ok = 0; break; }
            if (piv != c) {
                for (int k = c; k <= M; k++) { int t = A[c][k]; A[c][k] = A[piv][k]; A[piv][k] = t; }
            }
            int inv = INV[A[c][c]];
            for (int k = c; k <= M; k++) A[c][k] = (A[c][k] * inv) % P;
            for (int r = 0; r < M; r++) {
                if (r != c && A[r][c]) {
                    int fac = A[r][c];
                    for (int k = c; k <= M; k++) {
                        int v = A[r][k] - fac * A[c][k];
                        v %= P; if (v < 0) v += P;
                        A[r][k] = v;
                    }
                }
            }
        }
        if (!ok) continue;
        int nz_cross = 0;
        for (int c = 0; c < M; c++) sol[c] = A[c][M];
        for (int c = 8; c < M; c++) if (sol[c]) nz_cross++;
        if (nz_cross != 8) continue;
        // Count matches across all 100 probes
        int matches = 0;
        for (int i = 0; i < N; i++) {
            int s = 0;
            for (int c = 0; c < M; c++) s += F[i][c] * sol[c];
            if ((s % P) == Y[i]) matches++;
        }
        if (matches == 82) {
            for (int c = 0; c < M; c++) printf("%d%c", sol[c], c == M - 1 ? '\n' : ',');
            fprintf(stderr, "Solved in %d trials!\n", trial);
            return 0;
        }
    }
    return 1;
}
