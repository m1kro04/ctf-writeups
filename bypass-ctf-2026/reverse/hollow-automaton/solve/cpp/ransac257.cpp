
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
