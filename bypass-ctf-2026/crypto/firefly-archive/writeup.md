# Firefly Archive

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/firefly-archive.zip`](challenge/firefly-archive.zip) (`8.6 KiB`) |
| **Solvers** | [`solve/extract_jets.py`](solve/extract_jets.py), [`solve/invert_cremona.py`](solve/invert_cremona.py) |
| **Flag** | `BYPASS_CTF{second_order_descent_7497eb5d25611640406119fd7a02f154}` |

---

## Challenge Description

> Deep inside an abandoned FEDRA research facility, the Fireflies discovered two encrypted archives documenting the same Cordyceps mutation. Something changed between the recordings. Hidden within their disagreement lies the last surviving secret.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag
`BYPASS_CTF{second_order_descent_7497eb5d25611640406119fd7a02f154}`

### Solution Overview
Extracting [`challenge/firefly-archive.zip`](challenge/firefly-archive.zip) reveals `challenge.py`, `jet_spec.py`, and `instance.json`:

1. **Recovering all 21 2-jets from `vellum` and `glass` (Hankel / Catalecticant decomposition)**:
   - Dividing each recorded coefficient by the trinomial factor $\binom{25}{a}\binom{25-a}{b} \bmod p$ ($p = 2^{31}-1$) recovers the exact moments $M(a,b)$ ($a+b \le 25$) of a length-63 curvilinear scheme supported on 21 points in $K = \mathbb{F}_p[i]$, each carrying a 2-jet $Y = y_j + s_j(X - x_j) + c_j(X - x_j)^2 \bmod (X - x_j)^3$.
   - Constructing the $91 \times 91$ Hankel matrix $H$ on monomials of degree $\le 12$ gives exact rank 63; inverting a $63 \times 63$ pivot block $H_B$ against the shifted matrices $H_X, H_Y$ yields commuting multiplication matrices $M_X, M_Y$.
   - The characteristic polynomial $\chi_{M_X}(T) = \prod_{j=1}^{21} (T - x_j)^3$ factors over $K$ to give all 21 $x_j$ (3 rational, 9 conjugate pairs). Projecting a cyclic Krylov vector with $\chi(M_X)/(M_X - x_j I)^3$ produces a generator $u_0$ of each 3D Jordan block, and writing $M_Y u_0 = y_j u_0 + s_j(M_X - x_j I)u_0 + c_j(M_X - x_j I)^2 u_0$ directly recovers all 21 exact 2-jets $(x_j, y_j, s_j, c_j)$ for both `vellum` and `glass`.

2. **Inverting the $\mathbb{F}_p$-rational Cremona chart change $\Phi = L \circ \sigma \circ R$**:
   - The 21 points of `vellum` are the pairwise intersections of 7 lines (1 $\mathbb{F}_p$-rational line $L_0$ and 3 conjugate pairs). Under the quadratic Cremona map $\Phi$, each line maps to a conic in `glass` passing through 6 of the 21 points plus the 3 $\mathbb{F}_p$-rational base points $q_1, q_2, q_3$ of $\Phi^{-1}$.
   - Searching conjugate-pair triples in `glass` isolates the rational conic $C_0 = \Phi(L_0)$ and a second 6-point conic $C_1 = \Phi(L_1)$. Taking $\operatorname{Res}_Y(C_0, C_1) / (X - x_{u_1})$ yields a cubic over $\mathbb{F}_p$ whose roots give the exact base points $q_1, q_2, q_3 \in \mathbb{P}^2(\mathbb{F}_p)$.
   - Applying $\sigma \circ L_0^{-1}$ (where $L_0 = [q_1, q_2, q_3]$) straightens all 7 conics in `glass` back into 7 lines, reducing the remaining map to a single rational homography $M \in \mathrm{PGL}_3(\mathbb{F}_p)$.
   - Testing the 48 conjugate-preserving line matchings uniquely determines $M$ by matching all 21 points and first-order slopes `slope` between `vellum` and straightened `glass`.

3. **Unsealing the flag**:
   - Pulling each `glass` jet back to Chart A via $M^{-1} \circ \sigma \circ L_0^{-1}$ yields the 21 curvature differences $c_B - c_A$. Computing `key_for(records)` matches the HMAC `8ed4563691494f1254840ada8053a8c1d1be89de9cdc0c4580ce944988605c98` and XORing with the SHAKE-256 pad recovers `BYPASS_CTF{second_order_descent_7497eb5d25611640406119fd7a02f154}`.

---

## Reproduction

```bash
unzip -o challenge/firefly-archive.zip -d solve/ && python3 solve/extract_jets.py && python3 solve/invert_cremona.py
```
