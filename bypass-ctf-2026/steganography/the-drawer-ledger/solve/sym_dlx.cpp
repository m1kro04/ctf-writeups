#include <bits/stdc++.h>
using namespace std;

// Stage 1: For a given grid (G[256], M[256]) and each symbol v in 0..15,
// enumerate ALL valid 16-cell placements covering each row (0..15), col (0..15), group (0..15).
// Stage 2: Exact cover over 256 cells + 16 symbols using those placements!

struct Mask256 {
    uint64_t w[4];
    bool intersects(const Mask256& o) const {
        return (w[0]&o.w[0]) | (w[1]&o.w[1]) | (w[2]&o.w[2]) | (w[3]&o.w[3]);
    }
    void set(int bit) { w[bit >> 6] |= (1ULL << (bit & 63)); }
};

struct SmallDLX {
    static const int NCOLS = 48;
    static const int MAXN = 2000;
    int L[MAXN], R[MAXN], U[MAXN], D[MAXN], colOf[MAXN], rowOf[MAXN], colSize[NCOLS + 1];
    int nodeCnt;
    vector<int> rowCell;
    vector<int> cur;
    vector<Mask256> placements;

    void init() {
        rowCell.clear(); cur.clear(); placements.clear();
        for (int i = 0; i <= NCOLS; i++) {
            L[i] = i - 1; R[i] = i + 1; U[i] = D[i] = i; colOf[i] = i; colSize[i] = 0;
        }
        L[0] = NCOLS; R[NCOLS] = 0;
        nodeCnt = NCOLS + 1;
    }

    void add_cell(int r, int c, int g) {
        int rid = (int)rowCell.size();
        rowCell.push_back(r * 16 + c);
        int cols[3] = { r, 16 + c, 32 + g };
        int first = nodeCnt;
        for (int k = 0; k < 3; k++) {
            int col = cols[k] + 1;
            int nd = nodeCnt++;
            colOf[nd] = col; rowOf[nd] = rid; colSize[col]++;
            U[nd] = U[col]; D[nd] = col; D[U[col]] = nd; U[col] = nd;
            L[nd] = nd - 1; R[nd] = nd + 1;
        }
        L[first] = nodeCnt - 1; R[nodeCnt - 1] = first;
    }

    inline void cover(int c) {
        R[L[c]] = R[c]; L[R[c]] = L[c];
        for (int i = D[c]; i != c; i = D[i])
            for (int j = R[i]; j != i; j = R[j]) {
                U[D[j]] = U[j]; D[U[j]] = D[j]; colSize[colOf[j]]--;
            }
    }
    inline void uncover(int c) {
        for (int i = U[c]; i != c; i = U[i])
            for (int j = L[i]; j != i; j = L[j]) {
                colSize[colOf[j]]++; U[D[j]] = j; D[U[j]] = j;
            }
        R[L[c]] = c; L[R[c]] = c;
    }

    void search() {
        if (R[0] == 0) {
            Mask256 m{{0,0,0,0}};
            for (int rid : cur) m.set(rowCell[rid]);
            placements.push_back(m);
            return;
        }
        int best_c = -1, best_s = 1e9;
        for (int c = R[0]; c != 0; c = R[c]) {
            if (colSize[c] < best_s) {
                best_s = colSize[c]; best_c = c;
                if (best_s <= 1) break;
            }
        }
        if (best_s == 0) return;
        cover(best_c);
        for (int r = D[best_c]; r != best_c; r = D[r]) {
            cur.push_back(rowOf[r]);
            for (int j = R[r]; j != r; j = R[j]) cover(colOf[j]);
            search();
            for (int j = L[r]; j != r; j = L[j]) uncover(colOf[j]);
            cur.pop_back();
        }
        uncover(best_c);
    }
};

// Stage 2: Exact cover over 272 columns (16 symbols + 256 cells) using DLX!
struct BigDLX {
    static const int NCOLS = 272;
    vector<int> L, R, U, D, colOf, rowOf, colSize;
    struct PInfo { int sym; Mask256 mask; };
    vector<PInfo> pinfos;
    vector<int> sol;
    vector<vector<int>> all_sols;
    long long nodes_visited;

    void init(int max_nodes) {
        L.assign(max_nodes, 0); R.assign(max_nodes, 0);
        U.assign(max_nodes, 0); D.assign(max_nodes, 0);
        colOf.assign(max_nodes, 0); rowOf.assign(max_nodes, 0);
        colSize.assign(NCOLS + 1, 0);
        pinfos.clear(); sol.clear(); all_sols.clear();
        nodes_visited = 0;
        for (int i = 0; i <= NCOLS; i++) {
            L[i] = i - 1; R[i] = i + 1; U[i] = D[i] = i; colOf[i] = i;
        }
        L[0] = NCOLS; R[NCOLS] = 0;
        nodeCnt = NCOLS + 1;
    }
    int nodeCnt;

    void add_placement(int sym, const Mask256& m) {
        int rid = (int)pinfos.size();
        pinfos.push_back({sym, m});
        int cols[17];
        cols[0] = sym;
        int idx = 1;
        for (int w = 0; w < 4; w++) {
            uint64_t x = m.w[w];
            while (x) {
                int b = __builtin_ctzll(x);
                cols[idx++] = 16 + (w << 6) + b;
                x &= x - 1;
            }
        }
        int first = nodeCnt;
        for (int k = 0; k < 17; k++) {
            int col = cols[k] + 1;
            int nd = nodeCnt++;
            colOf[nd] = col; rowOf[nd] = rid; colSize[col]++;
            U[nd] = U[col]; D[nd] = col; D[U[col]] = nd; U[col] = nd;
            L[nd] = nd - 1; R[nd] = nd + 1;
        }
        L[first] = nodeCnt - 1; R[nodeCnt - 1] = first;
    }

    inline void cover(int c) {
        R[L[c]] = R[c]; L[R[c]] = L[c];
        for (int i = D[c]; i != c; i = D[i])
            for (int j = R[i]; j != i; j = R[j]) {
                U[D[j]] = U[j]; D[U[j]] = D[j]; colSize[colOf[j]]--;
            }
    }
    inline void uncover(int c) {
        for (int i = U[c]; i != c; i = U[i])
            for (int j = L[i]; j != i; j = L[j]) {
                colSize[colOf[j]]++; U[D[j]] = j; D[U[j]] = j;
            }
        R[L[c]] = c; L[R[c]] = c;
    }

    void search(int max_sols = 2) {
        if ((int)all_sols.size() >= max_sols) return;
        nodes_visited++;
        if (R[0] == 0) {
            vector<int> grid(256, -1);
            for (int rid : sol) {
                int sym = pinfos[rid].sym;
                Mask256 m = pinfos[rid].mask;
                for (int w = 0; w < 4; w++) {
                    uint64_t x = m.w[w];
                    while (x) {
                        int b = __builtin_ctzll(x);
                        grid[(w << 6) + b] = sym;
                        x &= x - 1;
                    }
                }
            }
            all_sols.push_back(grid);
            return;
        }
        int best_c = -1, best_s = 1e9;
        for (int c = R[0]; c != 0; c = R[c]) {
            if (colSize[c] < best_s) {
                best_s = colSize[c]; best_c = c;
                if (best_s <= 1) break;
            }
        }
        if (best_s == 0) return;
        cover(best_c);
        for (int r = D[best_c]; r != best_c; r = D[r]) {
            sol.push_back(rowOf[r]);
            for (int j = R[r]; j != r; j = R[j]) cover(colOf[j]);
            search(max_sols);
            for (int j = L[r]; j != r; j = L[j]) uncover(colOf[j]);
            sol.pop_back();
            if ((int)all_sols.size() >= max_sols) break;
        }
        uncover(best_c);
    }
};

int main(int argc, char** argv) {
    ifstream fin(argv[1], ios::binary);
    vector<unsigned char> buf((istreambuf_iterator<char>(fin)), {});
    int jlen = (buf[4] << 8) | buf[5];
    int off = 6 + jlen;

    int G[3][256], M[3][256], RL[256];
    for (int k = 0; k < 256; k++) {
        int p = off + k * 9;
        int gp = (buf[p] << 8) | buf[p + 1];
        G[0][k] = (gp >> 8) & 15;
        G[1][k] = (gp >> 4) & 15;
        G[2][k] = gp & 15;
        M[0][k] = (buf[p + 2] << 8) | buf[p + 3];
        M[1][k] = (buf[p + 4] << 8) | buf[p + 5];
        M[2][k] = (buf[p + 6] << 8) | buf[p + 7];
        RL[k] = buf[p + 8];
    }

    // Tighten masks using mod-13 relation
    for (int k = 0; k < 256; k++) {
        int rl = RL[k];
        int va = 0, vb = 0, vc = 0;
        for (int a = 0; a < 16; a++) if ((M[0][k] >> a) & 1)
            for (int b = 0; b < 16; b++) if ((M[1][k] >> b) & 1)
                for (int c = 0; c < 16; c++) if ((M[2][k] >> c) & 1)
                    if ((3*a+5*b+7*c+a*b+b*c+c*a) % 13 == rl) {
                        va |= 1<<a; vb |= 1<<b; vc |= 1<<c;
                    }
        M[0][k] = va; M[1][k] = vb; M[2][k] = vc;
    }

    vector<vector<int>> grids(3);
    SmallDLX sdlx;
    BigDLX bdlx;

    for (int gi = 0; gi < 3; gi++) {
        vector<vector<Mask256>> all_p(16);
        int tot_p = 0;
        for (int v = 0; v < 16; v++) {
            sdlx.init();
            for (int k = 0; k < 256; k++) {
                if ((M[gi][k] >> v) & 1) {
                    sdlx.add_cell(k / 16, k % 16, G[gi][k]);
                }
            }
            sdlx.search();
            all_p[v] = sdlx.placements;
            tot_p += (int)all_p[v].size();
        }
        cerr << "Grid " << char('A' + gi) << ": total placements=" << tot_p << " (per sym:";
        for (int v = 0; v < 16; v++) cerr << " " << all_p[v].size();
        cerr << ")\n";

        bdlx.init(tot_p * 17 + 1000);
        for (int v = 0; v < 16; v++) {
            for (const auto& m : all_p[v]) bdlx.add_placement(v, m);
        }
        bdlx.search(2);
        cerr << "Grid " << char('A' + gi) << ": sols=" << bdlx.all_sols.size()
             << " stage2_nodes=" << bdlx.nodes_visited << "\n";
        if (bdlx.all_sols.empty()) return 1;
        grids[gi] = bdlx.all_sols[0];
    }

    // Print JSON [A, B, C]
    cout << "[";
    for (int gi = 0; gi < 3; gi++) {
        if (gi) cout << ",";
        cout << "[";
        for (int r = 0; r < 16; r++) {
            if (r) cout << ",";
            cout << "[";
            for (int c = 0; c < 16; c++) {
                if (c) cout << ",";
                cout << grids[gi][r*16 + c];
            }
            cout << "]";
        }
        cout << "]";
    }
    cout << "]\n";
    return 0;
}
