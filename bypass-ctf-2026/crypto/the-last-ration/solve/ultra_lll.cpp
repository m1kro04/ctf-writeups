#include <gmp.h>
#include <mpfr.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <chrono>
#include <algorithm>
#include <vector>

using namespace std;

// Fast inline Double-Double (106-bit mantissa) using IEEE-754 FMA
struct dd {
    double hi, lo;
    dd() : hi(0.0), lo(0.0) {}
    dd(double h) : hi(h), lo(0.0) {}
    dd(double h, double l) : hi(h), lo(l) {}
};

static inline dd two_sum(double a, double b) {
    double s = a + b;
    double v = s - a;
    double e = (a - (s - v)) + (b - v);
    return dd(s, e);
}

static inline dd quick_two_sum(double a, double b) {
    double s = a + b;
    double e = b - (s - a);
    return dd(s, e);
}

static inline dd two_prod(double a, double b) {
    double p = a * b;
    double e = fma(a, b, -p);
    return dd(p, e);
}

static inline dd operator+(const dd& a, const dd& b) {
    dd s = two_sum(a.hi, b.hi);
    dd t = two_sum(a.lo, b.lo);
    s.lo += t.hi;
    s = quick_two_sum(s.hi, s.lo);
    s.lo += t.lo;
    return quick_two_sum(s.hi, s.lo);
}

static inline dd operator-(const dd& a, const dd& b) {
    return a + dd(-b.hi, -b.lo);
}

static inline dd operator*(const dd& a, const dd& b) {
    dd p = two_prod(a.hi, b.hi);
    p.lo += a.hi * b.lo + a.lo * b.hi;
    return quick_two_sum(p.hi, p.lo);
}

static inline dd operator/(const dd& a, const dd& b) {
    double q1 = a.hi / b.hi;
    dd r = a - b * dd(q1);
    double q2 = r.hi / b.hi;
    r = r - b * dd(q2);
    double q3 = r.hi / b.hi;
    dd s = quick_two_sum(q1, q2);
    return s + dd(q3);
}

static inline dd dd_from_mpfr(const mpfr_t x) {
    double h = mpfr_get_d(x, MPFR_RNDN);
    mpfr_t rem;
    mpfr_init2(rem, 128);
    mpfr_sub_d(rem, x, h, MPFR_RNDN);
    double l = mpfr_get_d(rem, MPFR_RNDN);
    mpfr_clear(rem);
    return quick_two_sum(h, l);
}

static inline dd dd_rint(const dd& a) {
    double hi = rint(a.hi);
    double lo = 0.0;
    if (hi == a.hi) {
        lo = rint(a.lo);
        return quick_two_sum(hi, lo);
    } else {
        if (fabs(hi - a.hi) == 0.5 && a.lo < 0.0) hi -= 1.0;
        else if (fabs(hi - a.hi) == 0.5 && a.lo > 0.0) hi += 1.0;
        return dd(hi, 0.0);
    }
}

static const mpfr_prec_t PREC = 320;

struct UltraLLL {
    int n, m;
    int valid_gso;
    mpz_t** B;
    // Double-double GSO for Stage 1 (ultra-fast, 106-bit precision)
    dd** mu;
    dd* r;
    // Exact MPFR buffers ONLY for compute_gso_row / refresh_gso
    mpfr_t** mu_mpfr;
    mpfr_t* r_mpfr;
    mpz_t* g_row;
    mpfr_t* rk_tmp;
    mpfr_t tmp1, tmp2;
    mpz_t q_mpz;

    UltraLLL(int n_, int m_) : n(n_), m(m_), valid_gso(0) {
        B = new mpz_t*[n];
        mu = new dd*[n];
        r = new dd[n];
        mu_mpfr = new mpfr_t*[n];
        r_mpfr = new mpfr_t[n];
        g_row = new mpz_t[n];
        rk_tmp = new mpfr_t[n];
        for (int i = 0; i < n; i++) {
            B[i] = new mpz_t[m];
            for (int c = 0; c < m; c++) mpz_init(B[i][c]);
            mu[i] = (i > 0) ? new dd[i] : nullptr;
            mu_mpfr[i] = (i > 0) ? new mpfr_t[i] : nullptr;
            for (int j = 0; j < i; j++) mpfr_init2(mu_mpfr[i][j], PREC);
            mpfr_init2(r_mpfr[i], PREC);
            mpz_init(g_row[i]);
            mpfr_init2(rk_tmp[i], PREC);
        }
        mpfr_init2(tmp1, PREC);
        mpfr_init2(tmp2, PREC);
        mpz_init(q_mpz);
    }

    void dot_B(mpz_t out, int a, int b) {
        mpz_set_ui(out, 0);
        mpz_t* Ba = B[a];
        mpz_t* Bb = B[b];
        for (int c = 0; c < m; c++) {
            if (mpz_sgn(Ba[c]) != 0 && mpz_sgn(Bb[c]) != 0) {
                mpz_addmul(out, Ba[c], Bb[c]);
            }
        }
    }

    // Exact MPFR GSO computation for rows 0..up_to-1, then populate dd mu & r
    void refresh_gso_mpfr(int up_to) {
        for (int k = 0; k < up_to; k++) {
            for (int j = 0; j <= k; j++) dot_B(g_row[j], k, j);
            mpfr_set_z(r_mpfr[k], g_row[k], MPFR_RNDN);
            for (int j = 0; j < k; j++) {
                mpfr_set_z(rk_tmp[j], g_row[j], MPFR_RNDN);
                mpfr_t* muj = mu_mpfr[j];
                for (int t = 0; t < j; t++) {
                    mpfr_mul(tmp1, muj[t], rk_tmp[t], MPFR_RNDN);
                    mpfr_sub(rk_tmp[j], rk_tmp[j], tmp1, MPFR_RNDN);
                }
                mpfr_div(mu_mpfr[k][j], rk_tmp[j], r_mpfr[j], MPFR_RNDN);
                mpfr_mul(tmp1, mu_mpfr[k][j], rk_tmp[j], MPFR_RNDN);
                mpfr_sub(r_mpfr[k], r_mpfr[k], tmp1, MPFR_RNDN);
            }
            r[k] = dd_from_mpfr(r_mpfr[k]);
            for (int j = 0; j < k; j++) mu[k][j] = dd_from_mpfr(mu_mpfr[k][j]);
        }
        valid_gso = up_to;
    }

    // Compute ONE new row k assuming 0..k-1 have valid dd mu/r; if cancellation detected, refresh MPFR
    void compute_gso_row_mpfr_single(int k) {
        // Need exact mu_mpfr[0..k-1] and r_mpfr[0..k-1]? Actually refreshing 0..k takes only ~20ms max!
        // Even better: use exact MPFR for row k using dd->mpfr? No, dd only has 106 bits!
        // Wait: we only reach a new k 231 times total! Wait: 231 refreshes of size k costs sum k^3/6 ~ n^4/24 (too big!).
        // Instead, just keep B_star in mpfr OR compute single row k using B_star?
        // Actually wait: during Stage 1, why not compute row k via Cholesky in dd FIRST; if r[k] looks small/inaccurate, call refresh_gso_mpfr(k+1)!
        // Let's check! How many times does Cholesky in dd lose > 50 bits? Only when k >= 78 and r[k] <= 2^24 while G[k][k] ~ 2^128!
        // Wait: 231 * 15ms = 3.5 seconds TOTAL if we refresh_gso_mpfr only for k >= 78, wait: at k=231, one refresh takes how long?
        // Let's measure! 231^3/6 = 2e6 MPFR ops * 20ns = 40ms. 150 * 20ms = 3 seconds!
        refresh_gso_mpfr(k + 1);
    }

    inline bool reduce_pair_dd(int k, int j) {
        if (fabs(mu[k][j].hi) <= 0.500001) return false;
        dd qd = dd_rint(mu[k][j]);
        if (qd.hi == 0.0 && qd.lo == 0.0) return false;

        // Convert dd integer to mpz_t (exact up to 106 bits!)
        if (fabs(qd.hi) < 9e18 && qd.lo == 0.0) {
            long long qs = llround(qd.hi);
            if (qs == 0) return false;
            mpz_t* Bk = B[k];
            mpz_t* Bj = B[j];
            if (qs == 1) {
                for (int c = 0; c < m; c++) if (mpz_sgn(Bj[c])) mpz_sub(Bk[c], Bk[c], Bj[c]);
                mu[k][j] = mu[k][j] - dd(1.0);
                dd* muk = mu[k]; dd* muj = mu[j];
                for (int t = 0; t < j; t++) muk[t] = muk[t] - muj[t];
            } else if (qs == -1) {
                for (int c = 0; c < m; c++) if (mpz_sgn(Bj[c])) mpz_add(Bk[c], Bk[c], Bj[c]);
                mu[k][j] = mu[k][j] + dd(1.0);
                dd* muk = mu[k]; dd* muj = mu[j];
                for (int t = 0; t < j; t++) muk[t] = muk[t] + muj[t];
            } else if (qs > 0) {
                unsigned long qu = (unsigned long)qs;
                for (int c = 0; c < m; c++) if (mpz_sgn(Bj[c])) mpz_submul_ui(Bk[c], Bj[c], qu);
                mu[k][j] = mu[k][j] - qd;
                dd* muk = mu[k]; dd* muj = mu[j];
                for (int t = 0; t < j; t++) muk[t] = muk[t] - qd * muj[t];
            } else {
                unsigned long qu = (unsigned long)(-qs);
                for (int c = 0; c < m; c++) if (mpz_sgn(Bj[c])) mpz_addmul_ui(Bk[c], Bj[c], qu);
                mu[k][j] = mu[k][j] - qd;
                dd* muk = mu[k]; dd* muj = mu[j];
                for (int t = 0; t < j; t++) muk[t] = muk[t] - qd * muj[t];
            }
        } else {
            mpfr_set_d(tmp1, qd.hi, MPFR_RNDN);
            mpfr_add_d(tmp1, tmp1, qd.lo, MPFR_RNDN);
            mpfr_get_z(q_mpz, tmp1, MPFR_RNDN);
            if (mpz_sgn(q_mpz) == 0) return false;
            mpz_t* Bk = B[k];
            mpz_t* Bj = B[j];
            for (int c = 0; c < m; c++) if (mpz_sgn(Bj[c])) mpz_submul(Bk[c], q_mpz, Bj[c]);
            mu[k][j] = mu[k][j] - qd;
            dd* muk = mu[k]; dd* muj = mu[j];
            for (int t = 0; t < j; t++) muk[t] = muk[t] - qd * muj[t];
        }
        return true;
    }

    inline void swap_and_update_dd(int k) {
        std::swap(B[k - 1], B[k]);
        dd nu = mu[k][k - 1];
        dd B_new = r[k] + nu * nu * r[k - 1];
        dd new_mu = (nu * r[k - 1]) / B_new;
        mu[k][k - 1] = new_mu;
        r[k] = (r[k] * r[k - 1]) / B_new;
        r[k - 1] = B_new;

        dd* mukm1 = mu[k - 1];
        dd* muk = mu[k];
        for (int j = 0; j < k - 1; j++) std::swap(mukm1[j], muk[j]);

        for (int i = k + 1; i < valid_gso; i++) {
            dd* mui = mu[i];
            dd t = mui[k];
            dd new_ik = mui[k - 1] - nu * t;
            mui[k] = new_ik;
            mui[k - 1] = t + new_mu * new_ik;
        }
    }

    bool found_target() {
        for (int i = 0; i < min(5, valid_gso); i++) {
            if (r[i].hi > 0 && sqrt(r[i].hi) < 2e7) {
                // Check actual exact norm of B[i]
                dot_B(g_row[0], i, i);
                double exact_norm = sqrt(mpz_get_d(g_row[0]));
                if (exact_norm < 2e7 && mpz_cmpabs_ui(B[i][m - 1], 1UL << 18) == 0) {
                    fprintf(stderr, "FOUND TARGET AT ROW %d! exact_norm=%.1f\n", i, exact_norm);
                    return true;
                }
            }
        }
        return false;
    }

    void run_lll_dd(double delta, bool stop_on_target = false) {
        if (valid_gso == 0) refresh_gso_mpfr(1);
        else refresh_gso_mpfr(valid_gso);

        int k = 1;
        long long swaps = 0;
        long long since_refresh = 0;
        auto t0 = chrono::steady_clock::now();
        auto last_log = t0;

        while (k < n) {
            if (k >= valid_gso) {
                compute_gso_row_mpfr_single(k);
                double elapsed = chrono::duration<double>(chrono::steady_clock::now() - t0).count();
                if (valid_gso % 20 == 0 || valid_gso == n) {
                    fprintf(stderr, "[dd delta=%.2f] max_k=%d/%d swaps=%lld b0_norm=%.1f elapsed=%.2fs\n",
                            delta, valid_gso, n, swaps, sqrt(max(0.0, r[0].hi)), elapsed);
                    last_log = chrono::steady_clock::now();
                }
            }

            reduce_pair_dd(k, k - 1);
            dd lhs = r[k] + mu[k][k - 1] * mu[k][k - 1] * r[k - 1];
            dd rhs = dd(delta) * r[k - 1];

            if (lhs.hi < rhs.hi) {
                swap_and_update_dd(k);
                swaps++;
                since_refresh++;
                if (k > 1) k--;
                if (since_refresh >= 200000 || r[k].hi <= 0.0 || r[k - 1].hi <= 0.0) {
                    refresh_gso_mpfr(valid_gso);
                    since_refresh = 0;
                    if (stop_on_target && found_target()) break;
                }
                if ((swaps & 65535) == 0) {
                    auto now = chrono::steady_clock::now();
                    if (chrono::duration<double>(now - last_log).count() >= 3.0) {
                        double elapsed = chrono::duration<double>(now - t0).count();
                        fprintf(stderr, "[dd delta=%.2f] k=%d/%d swaps=%lld b0_norm=%.1f elapsed=%.2fs\n",
                                delta, k, valid_gso, swaps, sqrt(max(0.0, r[0].hi)), elapsed);
                        last_log = now;
                        if (stop_on_target && found_target()) break;
                    }
                }
            } else {
                for (int j = k - 2; j >= 0; j--) reduce_pair_dd(k, j);
                k++;
                if (stop_on_target && (k == n || (swaps > 0 && r[0].hi < 4e14))) {
                    if (found_target()) break;
                }
            }
        }
        refresh_gso_mpfr(valid_gso);
        double elapsed = chrono::duration<double>(chrono::steady_clock::now() - t0).count();
        fprintf(stderr, "Finished DD-LLL(delta=%.2f): swaps=%lld, b0_norm=%.1f, elapsed=%.2fs\n",
                delta, swaps, sqrt(max(0.0, r[0].hi)), elapsed);
    }

    // Ultra-fast int64_t + double LLL for Stage 2 once all entries fit in int64_t!
    bool run_lll_fast64(double delta, bool stop_on_target = true) {
        // Check if all entries fit safely in int64_t (< 2^52)
        for (int i = 0; i < n; i++) {
            for (int c = 0; c < m; c++) {
                if (mpz_sizeinbase(B[i][c], 2) > 52) {
                    fprintf(stderr, "Entries too large for int64 fast stage (%zu bits)\n", mpz_sizeinbase(B[i][c], 2));
                    return false;
                }
            }
        }
        vector<vector<int64_t>> Bi(n, vector<int64_t>(m));
        for (int i = 0; i < n; i++)
            for (int c = 0; c < m; c++)
                Bi[i][c] = mpz_get_si(B[i][c]);

        refresh_gso_mpfr(n);
        vector<vector<double>> mud(n);
        vector<double> rd(n);
        for (int i = 0; i < n; i++) {
            rd[i] = r[i].hi;
            mud[i].resize(i);
            for (int j = 0; j < i; j++) mud[i][j] = mu[i][j].hi;
        }

        auto refresh_d = [&]() {
            for (int i = 0; i < n; i++)
                for (int c = 0; c < m; c++)
                    mpz_set_si(B[i][c], Bi[i][c]);
            refresh_gso_mpfr(n);
            for (int i = 0; i < n; i++) {
                rd[i] = r[i].hi;
                for (int j = 0; j < i; j++) mud[i][j] = mu[i][j].hi;
            }
        };

        auto check_target_i64 = [&]() -> bool {
            for (int i = 0; i < min(5, n); i++) {
                if (llabs(Bi[i][m - 1]) == (1LL << 18)) {
                    __int128 n2 = 0;
                    for (int c = 0; c < m; c++) n2 += (__int128)Bi[i][c] * Bi[i][c];
                    double norm = sqrt((double)n2);
                    if (norm < 2e7) {
                        fprintf(stderr, "FOUND TARGET IN FAST64 AT ROW %d! exact_norm=%.1f\n", i, norm);
                        return true;
                    }
                }
            }
            return false;
        };

        int k = 1;
        long long swaps = 0;
        long long since_refresh = 0;
        auto t0 = chrono::steady_clock::now();
        auto last_log = t0;
        bool overflow = false;

        while (k < n) {
            // Reduce k against k-1
            if (fabs(mud[k][k - 1]) > 0.5) {
                double qf = rint(mud[k][k - 1]);
                if (fabs(qf) > 1e12) { overflow = true; break; }
                int64_t q = (int64_t)qf;
                if (q != 0) {
                    int64_t* bk = Bi[k].data();
                    const int64_t* bj = Bi[k - 1].data();
                    for (int c = 0; c < m; c++) bk[c] -= q * bj[c];
                    mud[k][k - 1] -= qf;
                    double* muk = mud[k].data();
                    const double* muj = mud[k - 1].data();
                    for (int t = 0; t < k - 1; t++) muk[t] -= qf * muj[t];
                }
            }

            double nu = mud[k][k - 1];
            double B_new = rd[k] + nu * nu * rd[k - 1];
            if (B_new < delta * rd[k - 1]) {
                Bi[k - 1].swap(Bi[k]);
                double new_mu = nu * rd[k - 1] / B_new;
                mud[k][k - 1] = new_mu;
                rd[k] = rd[k] * rd[k - 1] / B_new;
                rd[k - 1] = B_new;
                double* mukm1 = mud[k - 1].data();
                double* muk = mud[k].data();
                for (int j = 0; j < k - 1; j++) std::swap(mukm1[j], muk[j]);
                for (int i = k + 1; i < n; i++) {
                    double* mui = mud[i].data();
                    double t = mui[k];
                    double new_ik = mui[k - 1] - nu * t;
                    mui[k] = new_ik;
                    mui[k - 1] = t + new_mu * new_ik;
                }
                swaps++;
                since_refresh++;
                if (k > 1) k--;
                if (since_refresh >= 50000 || rd[k] <= 0.0 || rd[k - 1] <= 0.0) {
                    refresh_d();
                    since_refresh = 0;
                    if (stop_on_target && check_target_i64()) break;
                }
                if ((swaps & 65535) == 0) {
                    auto now = chrono::steady_clock::now();
                    if (chrono::duration<double>(now - last_log).count() >= 2.0) {
                        double elapsed = chrono::duration<double>(now - t0).count();
                        fprintf(stderr, "[fast64 delta=%.2f] k=%d/%d swaps=%lld b0_norm=%.1f elapsed=%.2fs\n",
                                delta, k, n, swaps, sqrt(max(0.0, rd[0])), elapsed);
                        last_log = now;
                        if (stop_on_target && check_target_i64()) break;
                    }
                }
            } else {
                for (int j = k - 2; j >= 0; j--) {
                    if (fabs(mud[k][j]) > 0.5) {
                        double qf = rint(mud[k][j]);
                        if (fabs(qf) > 1e12) { overflow = true; break; }
                        int64_t q = (int64_t)qf;
                        if (q != 0) {
                            int64_t* bk = Bi[k].data();
                            const int64_t* bj = Bi[j].data();
                            for (int c = 0; c < m; c++) bk[c] -= q * bj[c];
                            mud[k][j] -= qf;
                            double* muk = mud[k].data();
                            const double* muj = mud[j].data();
                            for (int t = 0; t < j; t++) muk[t] -= qf * muj[t];
                        }
                    }
                }
                if (overflow) break;
                k++;
                if (stop_on_target && rd[0] < 4e14) {
                    if (check_target_i64()) break;
                }
            }
        }
        // Copy back to B
        for (int i = 0; i < n; i++)
            for (int c = 0; c < m; c++)
                mpz_set_si(B[i][c], Bi[i][c]);

        double elapsed = chrono::duration<double>(chrono::steady_clock::now() - t0).count();
        fprintf(stderr, "Finished FAST64-LLL(delta=%.2f): swaps=%lld, b0_norm=%.1f, elapsed=%.2fs (overflow=%d)\n",
                delta, swaps, sqrt(max(0.0, rd[0])), elapsed, (int)overflow);
        return !overflow;
    }
};

int main(int argc, char** argv) {
    if (argc < 3) {
        fprintf(stderr, "Usage: %s input_matrix output_matrix\n", argv[0]);
        return 1;
    }
    FILE* fin = fopen(argv[1], "r");
    if (!fin) { perror("fopen input"); return 1; }
    int n, m;
    if (fscanf(fin, "%d %d", &n, &m) != 2) return 1;
    UltraLLL solver(n, m);
    for (int i = 0; i < n; i++) {
        for (int c = 0; c < m; c++) {
            if (mpz_inp_str(solver.B[i][c], fin, 10) == 0) {
                fprintf(stderr, "Parse error at %d %d\n", i, c);
                return 1;
            }
        }
    }
    fclose(fin);

    fprintf(stderr, "Loaded %dx%d matrix.\n", n, m);
    solver.run_lll_dd(0.75, true);
    if (!solver.found_target()) {
        bool ok = solver.run_lll_fast64(0.99, true);
        if (!ok) {
            solver.run_lll_dd(0.99, true);
        }
    }

    FILE* fout = fopen(argv[2], "w");
    if (!fout) { perror("fopen output"); return 1; }
    fprintf(fout, "%d %d\n", n, m);
    for (int i = 0; i < n; i++) {
        for (int c = 0; c < m; c++) {
            if (c) fputc(' ', fout);
            mpz_out_str(fout, 10, solver.B[i][c]);
        }
        fputc('\n', fout);
    }
    fclose(fout);
    return 0;
}
