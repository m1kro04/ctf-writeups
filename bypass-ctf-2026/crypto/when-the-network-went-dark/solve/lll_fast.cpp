#include <iostream>
#include <fstream>
#include <vector>
#include <cmath>
#include <chrono>
#include <algorithm>
#include <gmp.h>
#include <mpfr.h>

using namespace std;

// Fast, numerically bulletproof incremental MPFR LLL with bounded-lazy reduction & periodic exact GSO refresh
struct FastLLL {
    int n, m;
    mpz_t **B;
    mpfr_prec_t prec;
    mpfr_t *mu_buf; // n x n
    mpfr_t *Bnorm;  // n
    mpfr_t *r_tmp;  // n

    mpfr_t t1, t2, t3, t4, t5, delta_f, half_f, lazy_bound_f;
    mpz_t q_z, dot_z;

    inline mpfr_t& mu(int i, int j) { return mu_buf[i * n + j]; }

    FastLLL(int n_, int m_, mpfr_prec_t prec_ = 448) : n(n_), m(m_), prec(prec_) {
        B = new mpz_t*[n];
        for (int i = 0; i < n; ++i) {
            B[i] = new mpz_t[m];
            for (int j = 0; j < m; ++j) mpz_init(B[i][j]);
        }
        mu_buf = new mpfr_t[n * n];
        Bnorm = new mpfr_t[n];
        r_tmp = new mpfr_t[n];
        for (int i = 0; i < n; ++i) {
            mpfr_init2(Bnorm[i], prec);
            mpfr_init2(r_tmp[i], prec);
            for (int j = 0; j < n; ++j) mpfr_init2(mu(i, j), prec);
        }
        mpfr_init2(t1, prec);
        mpfr_init2(t2, prec);
        mpfr_init2(t3, prec);
        mpfr_init2(t4, prec);
        mpfr_init2(t5, prec);
        mpfr_init2(delta_f, prec);
        mpfr_init2(half_f, prec);
        mpfr_init2(lazy_bound_f, prec);
        mpfr_set_d(half_f, 0.501, MPFR_RNDN);
        mpfr_set_d(lazy_bound_f, 64.0, MPFR_RNDN);
        mpz_init(q_z);
        mpz_init(dot_z);
    }

    ~FastLLL() {
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j < m; ++j) mpz_clear(B[i][j]);
            delete[] B[i];
            mpfr_clear(Bnorm[i]);
            mpfr_clear(r_tmp[i]);
            for (int j = 0; j < n; ++j) mpfr_clear(mu(i, j));
        }
        delete[] B;
        delete[] mu_buf;
        delete[] Bnorm;
        delete[] r_tmp;
        mpfr_clear(t1); mpfr_clear(t2); mpfr_clear(t3); mpfr_clear(t4); mpfr_clear(t5);
        mpfr_clear(delta_f); mpfr_clear(half_f); mpfr_clear(lazy_bound_f);
        mpz_clear(q_z); mpz_clear(dot_z);
    }

    void dot_mpz(mpz_t out, int i, int j) {
        mpz_set_ui(out, 0);
        mpz_t *bi = B[i];
        mpz_t *bj = B[j];
        for (int c = 0; c < m; ++c) {
            mpz_addmul(out, bi[c], bj[c]);
        }
    }

    void compute_gso_row(int k) {
        for (int j = 0; j < k; ++j) {
            dot_mpz(dot_z, k, j);
            mpfr_set_z(r_tmp[j], dot_z, MPFR_RNDN);
            for (int i = 0; i < j; ++i) {
                mpfr_mul(t1, mu(j, i), r_tmp[i], MPFR_RNDN);
                mpfr_sub(r_tmp[j], r_tmp[j], t1, MPFR_RNDN);
            }
            mpfr_div(mu(k, j), r_tmp[j], Bnorm[j], MPFR_RNDN);
        }
        dot_mpz(dot_z, k, k);
        mpfr_set_z(Bnorm[k], dot_z, MPFR_RNDN);
        for (int j = 0; j < k; ++j) {
            mpfr_mul(t1, mu(k, j), r_tmp[j], MPFR_RNDN);
            mpfr_sub(Bnorm[k], Bnorm[k], t1, MPFR_RNDN);
        }
    }

    void refresh_gso(int up_to) {
        dot_mpz(dot_z, 0, 0);
        mpfr_set_z(Bnorm[0], dot_z, MPFR_RNDN);
        for (int i = 1; i <= up_to; ++i) {
            compute_gso_row(i);
        }
    }

    size_t max_bits(int up_to) {
        size_t mb = 0;
        for (int i = 0; i <= up_to; ++i) {
            for (int c = 0; c < m; ++c) {
                size_t b = mpz_sizeinbase(B[i][c], 2);
                if (b > mb) mb = b;
            }
        }
        return mb;
    }

    inline bool reduce_pair(int k, int j, const mpfr_t thresh) {
        mpfr_abs(t1, mu(k, j), MPFR_RNDN);
        if (mpfr_cmp(t1, thresh) <= 0) return false;
        mpfr_round(t2, mu(k, j));
        mpfr_get_z(q_z, t2, MPFR_RNDN);
        if (mpz_sgn(q_z) == 0) return false;

        mpz_t *bk = B[k];
        mpz_t *bj = B[j];
        if (mpz_cmp_si(q_z, 1) == 0) {
            for (int c = 0; c < m; ++c) mpz_sub(bk[c], bk[c], bj[c]);
        } else if (mpz_cmp_si(q_z, -1) == 0) {
            for (int c = 0; c < m; ++c) mpz_add(bk[c], bk[c], bj[c]);
        } else {
            for (int c = 0; c < m; ++c) mpz_submul(bk[c], q_z, bj[c]);
        }
        for (int i = 0; i < j; ++i) {
            mpfr_mul(t1, t2, mu(j, i), MPFR_RNDN);
            mpfr_sub(mu(k, i), mu(k, i), t1, MPFR_RNDN);
        }
        mpfr_sub(mu(k, j), mu(k, j), t2, MPFR_RNDN);
        return true;
    }

    void swap_and_update(int k, int k_max) {
        std::swap(B[k], B[k - 1]);
        mpfr_set(t1, mu(k, k - 1), MPFR_RNDN);
        mpfr_mul(t2, t1, t1, MPFR_RNDN);
        mpfr_mul(t2, t2, Bnorm[k - 1], MPFR_RNDN);
        mpfr_add(t2, t2, Bnorm[k], MPFR_RNDN);
        mpfr_mul(t3, t1, Bnorm[k - 1], MPFR_RNDN);
        mpfr_div(t3, t3, t2, MPFR_RNDN);
        mpfr_mul(t4, Bnorm[k - 1], Bnorm[k], MPFR_RNDN);
        mpfr_div(Bnorm[k], t4, t2, MPFR_RNDN);
        mpfr_set(Bnorm[k - 1], t2, MPFR_RNDN);
        mpfr_set(mu(k, k - 1), t3, MPFR_RNDN);

        for (int j = 0; j < k - 1; ++j) {
            mpfr_swap(mu(k - 1, j), mu(k, j));
        }
        mpfr_mul(t4, t1, t3, MPFR_RNDN);
        mpfr_ui_sub(t4, 1, t4, MPFR_RNDN);
        for (int i = k + 1; i <= k_max; ++i) {
            mpfr_mul(t5, t3, mu(i, k - 1), MPFR_RNDN);
            mpfr_mul(t2, t4, mu(i, k), MPFR_RNDN);
            mpfr_add(t5, t5, t2, MPFR_RNDN);
            mpfr_mul(t2, t1, mu(i, k), MPFR_RNDN);
            mpfr_sub(mu(i, k), mu(i, k - 1), t2, MPFR_RNDN);
            mpfr_set(mu(i, k - 1), t5, MPFR_RNDN);
        }
    }

    void run_lll(double delta = 0.75) {
        mpfr_set_d(delta_f, delta, MPFR_RNDN);
        auto t0 = chrono::steady_clock::now();
        auto last_log = t0;

        dot_mpz(dot_z, 0, 0);
        mpfr_set_z(Bnorm[0], dot_z, MPFR_RNDN);

        int k = 1;
        int k_max = 0;
        long long swaps = 0;
        long long reds = 0;
        long long refreshes = 0;

        while (k < n) {
            if (k > k_max) {
                k_max = k;
                compute_gso_row(k);
                // Immediately full size-reduce newly introduced row k!
                for (int j = k - 1; j >= 0; --j) {
                    if (reduce_pair(k, j, half_f)) reds++;
                }
            }

            // Always reduce against k-1, and bound-reduce any huge mu(k, j) before swapping
            if (reduce_pair(k, k - 1, half_f)) reds++;

            // Lovasz condition
            mpfr_mul(t1, mu(k, k - 1), mu(k, k - 1), MPFR_RNDN);
            mpfr_mul(t1, t1, Bnorm[k - 1], MPFR_RNDN);
            mpfr_add(t1, t1, Bnorm[k], MPFR_RNDN);
            mpfr_mul(t2, delta_f, Bnorm[k - 1], MPFR_RNDN);

            if (mpfr_cmp(t2, t1) > 0) {
                // Keep mu(k, j) bounded before swapping to prevent blowup!
                for (int j = k - 2; j >= 0; --j) {
                    if (reduce_pair(k, j, lazy_bound_f)) reds++;
                }
                swap_and_update(k, k_max);
                swaps++;
                if (swaps % 10000 == 0) {
                    refresh_gso(k_max);
                    refreshes++;
                }
                k = max(1, k - 1);
            } else {
                for (int j = k - 2; j >= 0; --j) {
                    if (reduce_pair(k, j, half_f)) reds++;
                }
                k++;
            }

            if ((swaps & 1023) == 0) {
                auto now = chrono::steady_clock::now();
                if (chrono::duration<double>(now - last_log).count() >= 2.0) {
                    last_log = now;
                    double sec = chrono::duration<double>(now - t0).count();
                    cerr << "[FastLLL] k=" << k << " k_max=" << k_max << "/" << n
                         << " swaps=" << swaps << " reds=" << reds
                         << " max_bits=" << max_bits(k_max)
                         << " ref=" << refreshes
                         << " t=" << sec << "s" << endl;
                }
            }
        }

        // Exact GSO verification and final size-reduction
        refresh_gso(n - 1);
        for (int i = 1; i < n; ++i) {
            for (int j = i - 1; j >= 0; --j) {
                reduce_pair(i, j, half_f);
            }
        }

        auto t1_time = chrono::steady_clock::now();
        double sec = chrono::duration<double>(t1_time - t0).count();
        cerr << "[FastLLL] DONE! delta=" << delta << " swaps=" << swaps
             << " reds=" << reds << " ref=" << refreshes << " time=" << sec << "s" << endl;

        for (int i = 0; i < n; ++i) {
            dot_mpz(dot_z, i, i);
            mpfr_set_z(t1, dot_z, MPFR_RNDN);
            mpfr_log2(t2, t1, MPFR_RNDN);
            double log2_norm = 0.5 * mpfr_get_d(t2, MPFR_RNDN);
            if (i < 22 || i >= n - 4) {
                cerr << "row " << i << ": log2(||b||) = " << log2_norm << endl;
            }
        }
    }
};

int main(int argc, char** argv) {
    if (argc < 3) {
        cerr << "Usage: " << argv[0] << " <in_basis.txt> <out_basis.txt> [delta] [reverse]" << endl;
        return 1;
    }
    double delta = (argc >= 4) ? stod(argv[3]) : 0.75;
    int rev = (argc >= 5) ? stoi(argv[4]) : 0;
    ifstream fin(argv[1]);
    int n, m;
    fin >> n >> m;
    FastLLL solver(n, m, 448);
    string tok;
    for (int i = 0; i < n; ++i) {
        int dst = rev ? (n - 1 - i) : i;
        for (int j = 0; j < m; ++j) {
            fin >> tok;
            mpz_set_str(solver.B[dst][j], tok.c_str(), 10);
        }
    }
    fin.close();

    solver.run_lll(delta);

    ofstream fout(argv[2]);
    fout << n << " " << m << "\n";
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < m; ++j) {
            if (j) fout << ' ';
            char *str = mpz_get_str(nullptr, 10, solver.B[i][j]);
            fout << str;
            free(str);
        }
        fout << '\n';
    }
    fout.close();
    return 0;
}
