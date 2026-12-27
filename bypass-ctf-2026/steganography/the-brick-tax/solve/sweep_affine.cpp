#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cmath>
#include <algorithm>

static const int N = 353;

static int inv_mod(int a) {
    a %= N;
    if (a < 0) a += N;
    int r = 1, p = N - 2;
    while (p) {
        if (p & 1) r = (r * a) % N;
        a = (a * a) % N;
        p >>= 1;
    }
    return r;
}

int main() {
    int8_t gr[N][N], gb[N][N];
    FILE* f1 = fopen("gr.bin", "rb");
    FILE* f2 = fopen("gb.bin", "rb");
    if (!f1 || !f2) return 1;
    fread(gr, 1, N * N, f1);
    fread(gb, 1, N * N, f2);
    fclose(f1); fclose(f2);

    // Sample 1024 fixed pseudo-random (y, x) pairs for fast initial screening!
    const int S = 1024;
    int sy[S], sx[S];
    int8_t sgr[S];
    uint32_t rng = 123456789;
    int idx = 0;
    while (idx < S) {
        rng = rng * 1664525u + 1013904223u;
        int y = (rng >> 16) % N;
        rng = rng * 1664525u + 1013904223u;
        int x = (rng >> 16) % N;
        if (gr[y][x] >= 0 && gr[y][x] <= 3) {
            sy[idx] = y;
            sx[idx] = x;
            sgr[idx] = gr[y][x];
            idx++;
        }
    }

    int P1y = 68, P1x = 5;
    int P2y = 68, P2x = 347;
    int Qy[2] = {301, 199};
    int Qx[2] = {73, 279};

    double best_chi = 0.0;
    int best_info[7] = {};

    for (int sw = 0; sw < 2; sw++) {
        int q1y = Qy[sw], q1x = Qx[sw];
        int q2y = Qy[1 - sw], q2x = Qx[1 - sw];
        int dx = (P2x - P1x + N) % N;
        int idx_dx = inv_mod(dx);
        int m01 = ((q2y - q1y + N) % N) * idx_dx % N;
        int m11 = ((q2x - q1x + N) % N) * idx_dx % N;

        // Precompute m01 * sx[i] % N and m11 * sx[i] % N
        int p0[S], p1[S];
        for (int i = 0; i < S; i++) {
            p0[i] = (m01 * sx[i]) % N;
            p1[i] = (m11 * sx[i]) % N;
        }

        for (int m00 = 0; m00 < N; m00++) {
            int ty = (q1y - m00 * P1y - m01 * P1x) % N;
            if (ty < 0) ty += N;
            int y_mapped[S];
            for (int i = 0; i < S; i++) {
                int yv = (m00 * sy[i] + p0[i] + ty) % N;
                y_mapped[i] = yv;
            }
            for (int m10 = 0; m10 < N; m10++) {
                int det = (m00 * m11 - m01 * m10) % N;
                if (det == 0) continue;
                int tx = (q1x - m10 * P1y - m11 * P1x) % N;
                if (tx < 0) tx += N;

                int cnt[16] = {};
                for (int i = 0; i < S; i++) {
                    int xv = (m10 * sy[i] + p1[i] + tx) % N;
                    int b = gb[y_mapped[i]][xv];
                    if ((unsigned)b < 4) cnt[(sgr[i] << 2) | b]++;
                }
                // chi-square vs uniform 64 per bin (df=15; threshold > 60 is p < 1e-7)
                int chi_num = 0;
                for (int c = 0; c < 16; c++) {
                    int d = cnt[c] - 64;
                    chi_num += d * d;
                }
                double chi = chi_num / 64.0;
                if (chi > best_chi) {
                    best_chi = chi;
                    best_info[0] = sw; best_info[1] = m00; best_info[2] = m01;
                    best_info[3] = m10; best_info[4] = m11; best_info[5] = ty; best_info[6] = tx;
                }
                if (chi > 65.0) {
                    printf("HIT! chi=%.2f sw=%d M=(%d,%d;%d,%d) t=(%d,%d) det=%d\n",
                           chi, sw, m00, m01, m10, m11, ty, tx, (det + N) % N);
                }
            }
        }
    }
    printf("Best chi=%.2f sw=%d M=(%d,%d;%d,%d) t=(%d,%d)\n",
           best_chi, best_info[0], best_info[1], best_info[2], best_info[3], best_info[4], best_info[5], best_info[6]);
    return 0;
}
