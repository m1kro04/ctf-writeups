#include <iostream>
#include <fstream>
#include <vector>
#include <cmath>
#include <chrono>
#include <algorithm>
#include <gmpxx.h>
#include <mpfr.h>

using namespace std;

// Fast exact-Gram + high-precision MPFR Cholesky LLL (Nguyen-Stehle L^2 style)
struct LLLSolver {
    int n, m; // n rows (vectors), m cols (dimension)
    vector<vector<mpz_class>> B;
    vector<vector<mpz_class>> G; // exact Gram matrix G[i][j] = <B[i], B[j]>

    mpfr_prec_t prec;
    mpfr_t *mu_buf, *r_buf, *s;

    inline mpfr_t& mu(int i, int j) { return mu_buf[i * n + j]; }
    inline mpfr_t& r(int i, int j) { return r_buf[i * n + j]; }

    mpfr_t tmp1, tmp2, tmp3, delta_mpfr, half_mpfr;

    LLLSolver(int n_, int m_, mpfr_prec_t prec_ = 448) : n(n_), m(m_), prec(prec_) {
        B.assign(n, vector<mpz_class>(m));
        G.assign(n, vector<mpz_class>(n));
        mu_buf = new mpfr_t[n * n];
        r_buf = new mpfr_t[n * n];
        s = new mpfr_t[n];
        for (int i = 0; i < n; ++i) {
            mpfr_init2(s[i], prec);
            for (int j = 0; j < n; ++j) {
                mpfr_init2(mu(i, j), prec);
                mpfr_init2(r(i, j), prec);
            }
        }
        mpfr_init2(tmp1, prec);
        mpfr_init2(tmp2, prec);
        mpfr_init2(tmp3, prec);
        mpfr_init2(delta_mpfr, prec);
        mpfr_init2(half_mpfr, prec);
        mpfr_set_d(delta_mpfr, 0.99, MPFR_RNDN);
        mpfr_set_d(half_mpfr, 0.501, MPFR_RNDN);
    }

    ~LLLSolver() {
        for (int i = 0; i < n; ++i) {
            mpfr_clear(s[i]);
            for (int j = 0; j < n; ++j) {
                mpfr_clear(mu(i, j));
                mpfr_clear(r(i, j));
            }
        }
        delete[] mu_buf;
        delete[] r_buf;
        delete[] s;
        mpfr_clear(tmp1);
        mpfr_clear(tmp2);
        mpfr_clear(tmp3);
        mpfr_clear(delta_mpfr);
        mpfr_clear(half_mpfr);
    }

    void compute_gram() {
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j <= i; ++j) {
                mpz_class dot = 0;
                for (int c = 0; c < m; ++c) {
                    dot += B[i][c] * B[j][c];
                }
                G[i][j] = dot;
                G[j][i] = dot;
            }
        }
    }

    // Recompute Cholesky row k (r(k, 0..k) and mu(k, 0..k-1)) from exact G[k][0..k]
    // Assumes rows 0..k-1 of r and mu are already valid.
    void update_gso_row(int k) {
        for (int j = 0; j < k; ++j) {
            mpfr_set_z(r(k, j), G[k][j].get_mpz_t(), MPFR_RNDN);
            for (int i = 0; i < j; ++i) {
                mpfr_mul(tmp1, mu(j, i), r(k, i), MPFR_RNDN);
                mpfr_sub(r(k, j), r(k, j), tmp1, MPFR_RNDN);
            }
            mpfr_div(mu(k, j), r(k, j), r(j, j), MPFR_RNDN);
        }
        mpfr_set_z(s[0], G[k][k].get_mpz_t(), MPFR_RNDN);
        for (int j = 0; j < k; ++j) {
            mpfr_mul(tmp1, mu(k, j), r(k, j), MPFR_RNDN);
            mpfr_sub(s[j + 1], s[j], tmp1, MPFR_RNDN);
        }
        mpfr_set(r(k, k), s[k], MPFR_RNDN);
    }

    // B[k] -= q * B[j], update exact G
    void submul_row(int k, int j, const mpz_class& q) {
        if (q == 0) return;
        for (int c = 0; c < m; ++c) {
            B[k][c] -= q * B[j][c];
        }
        mpz_class gkj = G[k][j];
        mpz_class gjj = G[j][j];
        for (int i = 0; i < n; ++i) {
            if (i != k) {
                G[k][i] -= q * G[j][i];
                G[i][k] = G[k][i];
            }
        }
        G[k][k] = G[k][k] - 2 * q * gkj + q * q * gjj;
    }

    void swap_rows(int k) {
        swap(B[k], B[k - 1]);
        swap(G[k], G[k - 1]);
        for (int i = 0; i < n; ++i) {
            swap(G[i][k], G[i][k - 1]);
        }
    }

    void run_lll(double delta = 0.99) {
        mpfr_set_d(delta_mpfr, delta, MPFR_RNDN);
        auto t0 = chrono::steady_clock::now();
        compute_gram();
        mpfr_set_z(r(0, 0), G[0][0].get_mpz_t(), MPFR_RNDN);

        int k = 1;
        int k_max = 0;
        long long swaps = 0;
        long long red_ops = 0;

        mpz_t q_mpz;
        mpz_init(q_mpz);
        mpz_class q;

        while (k < n) {
            if (k > k_max) {
                k_max = k;
                if (k_max % 12 == 0 || k_max == n - 1) {
                    auto now = chrono::steady_clock::now();
                    double sec = chrono::duration<double>(now - t0).count();
                    cerr << "[LLL] reached k_max=" << k_max << "/" << n
                         << " swaps=" << swaps << " reds=" << red_ops
                         << " time=" << sec << "s" << endl;
                }
            }

            // Babai size reduction of row k with iterative Cholesky refresh
            bool reduced_any = true;
            int guard = 0;
            while (reduced_any && guard < 20) {
                guard++;
                update_gso_row(k);
                reduced_any = false;
                for (int j = k - 1; j >= 0; --j) {
                    mpfr_abs(tmp1, mu(k, j), MPFR_RNDN);
                    if (mpfr_cmp(tmp1, half_mpfr) > 0) {
                        mpfr_round(tmp2, mu(k, j));
                        mpfr_get_z(q_mpz, tmp2, MPFR_RNDN);
                        q = mpz_class(q_mpz);
                        if (q != 0) {
                            submul_row(k, j, q);
                            red_ops++;
                            reduced_any = true;
                            for (int i = 0; i < j; ++i) {
                                mpfr_mul(tmp1, tmp2, mu(j, i), MPFR_RNDN);
                                mpfr_sub(mu(k, i), mu(k, i), tmp1, MPFR_RNDN);
                            }
                            mpfr_sub(mu(k, j), mu(k, j), tmp2, MPFR_RNDN);
                        }
                    }
                }
            }
            update_gso_row(k);

            // Lovasz condition: delta * r(k-1, k-1) <= s[k-1]
            mpfr_mul(tmp1, delta_mpfr, r(k - 1, k - 1), MPFR_RNDN);
            if (mpfr_cmp(tmp1, s[k - 1]) > 0) {
                swap_rows(k);
                swaps++;
                if (k == 1) {
                    mpfr_set_z(r(0, 0), G[0][0].get_mpz_t(), MPFR_RNDN);
                } else {
                    k--;
                }
            } else {
                k++;
            }
        }
        mpz_clear(q_mpz);

        auto t1 = chrono::steady_clock::now();
        double sec = chrono::duration<double>(t1 - t0).count();
        cerr << "[LLL] DONE! swaps=" << swaps << " reds=" << red_ops << " time=" << sec << "s" << endl;

        // Print log2 norms of all rows
        for (int i = 0; i < n; ++i) {
            mpfr_set_z(tmp1, G[i][i].get_mpz_t(), MPFR_RNDN);
            mpfr_log2(tmp2, tmp1, MPFR_RNDN);
            double log2_norm = 0.5 * mpfr_get_d(tmp2, MPFR_RNDN);
            if (i < 25 || i >= n - 5) {
                cerr << "row " << i << ": log2(||b||) = " << log2_norm << endl;
            }
        }
    }
};

int main(int argc, char** argv) {
    if (argc < 3) {
        cerr << "Usage: " << argv[0] << " <in_basis.txt> <out_basis.txt> [delta]" << endl;
        return 1;
    }
    double delta = (argc >= 4) ? stod(argv[3]) : 0.99;
    ifstream fin(argv[1]);
    int n, m;
    fin >> n >> m;
    LLLSolver solver(n, m, 448);
    string tok;
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < m; ++j) {
            fin >> tok;
            solver.B[i][j].set_str(tok, 10);
        }
    }
    fin.close();

    solver.run_lll(delta);

    ofstream fout(argv[2]);
    fout << n << " " << m << "\n";
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < m; ++j) {
            if (j) fout << ' ';
            fout << solver.B[i][j].get_str(10);
        }
        fout << '\n';
    }
    fout.close();
    return 0;
}
