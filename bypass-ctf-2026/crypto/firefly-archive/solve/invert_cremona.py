import os
import sys, json, itertools, random, hashlib, hmac
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "firefly_archive"))
from jet_spec import K, P, key_for
from challenge import (
    ZERO, ONE, line_through, normalize, intersect, cross, determinant,
    transform_jet, transform_quadratic_jet
)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance.json")) as f:
    inst = json.load(f)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jets.json")) as f:
    jdata = json.load(f)

def deser(lst):
    return [tuple(K(a, b) for a, b in j) for j in lst]

jets_v = deser(jdata['vellum'])
jets_g = deser(jdata['glass'])

# Sanity check: find 7 lines in vellum
pts_v = [j[:2] for j in jets_v]
def find_lines(pts):
    by_line = {}
    for a, b in itertools.combinations(pts, 2):
        by_line.setdefault(line_through(a, b), set()).update((a, b))
    return [l for l, s in by_line.items() if len(s) >= 6]

lines_v = find_lines(pts_v)
print('Vellum lines count:', len(lines_v))
assert len(lines_v) == 7

# Partition glass points into 3 rational and 9 conjugate pairs
pts_g = [j[:2] for j in jets_g]
rat_g = [pt for pt in pts_g if pt[0].b == 0 and pt[1].b == 0]
nonrat_g = [pt for pt in pts_g if pt not in rat_g]
pairs_g = []
seen = set()
for pt in nonrat_g:
    if pt in seen: continue
    conj = (pt[0].conjugate(), pt[1].conjugate())
    assert conj in nonrat_g and conj != pt
    pairs_g.append((pt, conj))
    seen.add(pt); seen.add(conj)
print(f'Glass: {len(rat_g)} rational, {len(pairs_g)} conjugate pairs')
assert len(rat_g) == 3 and len(pairs_g) == 9

# Conic row for point (x, y): [x^2, x*y, y^2, x, y, 1]
def conic_row(pt):
    x, y = pt
    return [x*x, x*y, y*y, x, y, ONE]

def eval_conic(c, pt):
    x, y = pt
    return c[0]*x*x + c[1]*x*y + c[2]*y*y + c[3]*x + c[4]*y + c[5]

def nullspace_1_K(rows):
    # rows: m x 6 over K, returns 1D nullspace vector or None if rank == 6
    m = len(rows); n = 6
    M = [r[:] for r in rows]
    piv_cols = []
    r_idx = 0
    for col in range(n):
        piv = next((r for r in range(r_idx, m) if M[r][col]), None)
        if piv is None: continue
        M[r_idx], M[piv] = M[piv], M[r_idx]
        inv = M[r_idx][col].inverse()
        M[r_idx] = [v * inv for v in M[r_idx]]
        for r in range(m):
            if r != r_idx and M[r][col]:
                f = M[r][col]
                M[r] = [M[r][cc] - f * M[r_idx][cc] for cc in range(n)]
        piv_cols.append(col)
        r_idx += 1
    if len(piv_cols) == 6: return None
    assert len(piv_cols) == 5
    free = next(c for c in range(6) if c not in piv_cols)
    vec = [ZERO] * 6
    vec[free] = ONE
    for idx, pc in enumerate(piv_cols):
        vec[pc] = -M[idx][free]
    return vec

# 1. Find rational conic C0 passing through 3 conjugate pairs
C0 = None
C0_pairs = None
for comb in itertools.combinations(range(9), 3):
    six = []
    for idx in comb:
        six.extend(pairs_g[idx])
    c = nullspace_1_K([conic_row(pt) for pt in six])
    if c is not None:
        on_c = [pt for pt in pts_g if not eval_conic(c, pt)]
        print('Found C0! Points on C0:', len(on_c), 'comb:', comb)
        C0 = c
        C0_pairs = set(comb)
        break
assert C0 is not None
# Scale C0 to be rational (it's conjugate-invariant, so pick first nonzero entry)
scale0 = next(v for v in C0 if v).inverse()
C0 = [v * scale0 for v in C0]
assert all(v.b == 0 for v in C0), 'C0 not rational!'
print('C0 is rational over F_p!')

on_C0 = [pt for pt in pts_g if not eval_conic(C0, pt)]
off_C0_pairs = [pairs_g[i] for i in range(9) if i not in C0_pairs]
assert len(on_C0) == 6 and len(off_C0_pairs) == 6

# 2. Find one non-rational conic C1 through rat_g[0], one point of on_C0, and 4 off-C0 points
r0 = rat_g[0]
C1 = None
u1 = None
# Pick one representative from each of the 3 pairs on C0
C0_reps = [pairs_g[i][0] for i in sorted(C0_pairs)]
for u in C0_reps:
    for pcomb in itertools.combinations(range(6), 3):
        for bits in itertools.product((0, 1), repeat=3):
            five = [r0, u] + [off_C0_pairs[pcomb[k]][bits[k]] for k in range(3)]
            c = nullspace_1_K([conic_row(pt) for pt in five])
            if c is None: continue
            on_c = [pt for pt in pts_g if not eval_conic(c, pt)]
            if len(on_c) >= 6:
                print('Found C1! Points on C1:', len(on_c))
                C1 = c
                u1 = u
                break
        if C1 is not None: break
    if C1 is not None: break
assert C1 is not None

# 3. Find the 3 base points q1, q2, q3 = (C0 cap C1) \ {u1}
# C0(X, Y, Z) = A0 Y^2 + B0(X,Z) Y + C0_(X,Z)
# C1(X, Y, Z) = A1 Y^2 + B1(X,Z) Y + C1_(X,Z)
# Set Z = 1 (check affine first):
# Poly ops over K
def p_add(a, b):
    n = max(len(a), len(b))
    res = [ (a[i] if i < len(a) else ZERO) + (b[i] if i < len(b) else ZERO) for i in range(n) ]
    while len(res) > 1 and not res[-1]: res.pop()
    return res
def p_sub(a, b):
    return p_add(a, [-v for v in b])
def p_mul(a, b):
    res = [ZERO] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        if not ai: continue
        for j, bj in enumerate(b):
            if bj: res[i + j] = res[i + j] + ai * bj
    while len(res) > 1 and not res[-1]: res.pop()
    return res
def p_div(a, b):
    a = list(a); b = list(b)
    while len(a) > 1 and not a[-1]: a.pop()
    while len(b) > 1 and not b[-1]: b.pop()
    inv_l = b[-1].inverse()
    q = [ZERO] * max(1, len(a) - len(b) + 1)
    while len(a) >= len(b) and not (len(a) == 1 and not a[0]):
        sh = len(a) - len(b)
        c = a[-1] * inv_l
        q[sh] = c
        for i in range(len(b)):
            a[sh + i] = a[sh + i] - c * b[i]
        while len(a) > 1 and not a[-1]: a.pop()
    return q, a
def p_mod(a, b):
    return p_div(a, b)[1]
def p_pow(base, exp, mod):
    res = [ONE]
    b = p_mod(base, mod)
    while exp > 0:
        if exp & 1: res = p_mod(p_mul(res, b), mod)
        b = p_mod(p_mul(b, b), mod)
        exp >>= 1
    return res
def p_gcd(a, b):
    while not (len(b) == 1 and not b[0]):
        a, b = b, p_mod(a, b)
    inv_l = a[-1].inverse()
    return [c * inv_l for c in a]

# Resultant in Y of a2*Y^2 + a1*Y + a0 and b2*Y^2 + b1*Y + b0:
# det [[a2, a1, a0, 0], [0, a2, a1, a0], [b2, b1, b0, 0], [0, b2, b1, b0]]
# = (a2*b0 - a0*b2)^2 - (a2*b1 - a1*b2)*(a1*b0 - a0*b1)
def conic_res_y(cA, cB):
    # c = [c_xx, c_xy, c_yy, c_x, c_y, c_1]
    a2 = [cA[2]]
    a1 = [cA[4], cA[1]] # c_y + c_xy * x
    a0 = [cA[5], cA[3], cA[0]] # c_1 + c_x * x + c_xx * x^2
    b2 = [cB[2]]
    b1 = [cB[4], cB[1]]
    b0 = [cB[5], cB[3], cB[0]]
    t1 = p_sub(p_mul(a2, b0), p_mul(a0, b2))
    t2 = p_sub(p_mul(a2, b1), p_mul(a1, b2))
    t3 = p_sub(p_mul(a1, b0), p_mul(a0, b1))
    return p_sub(p_mul(t1, t1), p_mul(t2, t3))

res4 = conic_res_y(C0, C1)
print('Resultant deg:', len(res4) - 1)
# Divide by (x - u1[0])
cub, rem = p_div(res4, [-u1[0], ONE])
assert rem == [ZERO], 'u1 not root of resultant!'
# Normalize cub to monic; its coefficients MUST be in F_p!
inv_l = cub[-1].inverse()
cub = [c * inv_l for c in cub]
assert all(c.b == 0 for c in cub), 'Base point cubic not over F_p!'
print('Base point cubic over F_p:', [c.a for c in cub])

# Find 3 roots of cub over F_p via Cantor-Zassenhaus
def roots_Fp(f):
    deg = len(f) - 1
    if deg == 0: return []
    if deg == 1: return [(-f[0]) / f[1]]
    while True:
        a = K(random.randrange(P))
        h = p_pow([a, ONE], (P - 1) // 2, f)
        h[0] = h[0] - ONE
        g = p_gcd(f, h)
        if 0 < len(g) - 1 < deg:
            q, r = p_div(f, g)
            return roots_Fp(g) + roots_Fp(q)

random.seed(1)
qxs = roots_Fp(cub)
print('Base point xs:', [x.a for x in qxs])
assert len(qxs) == 3

# For each qx, solve for common root qy of C0(qx, y) = 0 and C1(qx, y) = 0
qs = []
for qx in qxs:
    p0 = [C0[5] + C0[3]*qx + C0[0]*qx*qx, C0[4] + C0[1]*qx, C0[2]]
    p1 = [C1[5] + C1[3]*qx + C1[0]*qx*qx, C1[4] + C1[1]*qx, C1[2]]
    g = p_gcd(p0, p1)
    assert len(g) == 2
    qy = (-g[0]) / g[1]
    assert qy.b == 0
    assert not eval_conic(C0, (qx, qy)) and not eval_conic(C1, (qx, qy))
    qs.append((qx, qy, ONE))
print('Recovered 3 rational base points q1, q2, q3!')

# 4. Build L0 with columns q1, q2, q3, invert L0
def inv3(M):
    # M is 3x3 over K
    A = [M[i][:] + [ONE if i == j else ZERO for j in range(3)] for i in range(3)]
    for col in range(3):
        piv = next(r for r in range(col, 3) if A[r][col])
        A[col], A[piv] = A[piv], A[col]
        inv = A[col][col].inverse()
        A[col] = [v * inv for v in A[col]]
        for r in range(3):
            if r != col and A[r][col]:
                f = A[r][col]
                A[r] = [A[r][c] - f * A[col][c] for c in range(6)]
    return [row[3:] for row in A]

L0 = [[qs[c][r] for c in range(3)] for r in range(3)]
L0_inv = inv3(L0)
cremona = [[ZERO, ZERO, ZERO, ZERO, ONE, ZERO],
           [ZERO, ZERO, ZERO, ONE, ZERO, ZERO],
           [ZERO, ONE, ZERO, ZERO, ZERO, ZERO]]

# Transform all 21 glass jets by cremona o L0_inv
jets_glin = [transform_quadratic_jet(transform_jet(j, L0_inv), cremona) for j in jets_g]
pts_glin = [j[:2] for j in jets_glin]
lines_glin = find_lines(pts_glin)
print('Lines in glass_lin:', len(lines_glin))
assert len(lines_glin) == 7

# 5. Match the 7 lines of vellum to the 7 lines of glass_lin!
def classify_lines(lines):
    rat = [l for l in lines if all(c.b == 0 for c in l)]
    assert len(rat) == 1
    rest = [l for l in lines if l != rat[0]]
    pairs = []
    seen = set()
    for l in rest:
        if l in seen: continue
        lc = normalize(tuple(c.conjugate() for c in l))
        assert lc in rest and lc != l
        pairs.append((l, lc))
        seen.add(l); seen.add(lc)
    assert len(pairs) == 3
    return rat[0], pairs

lv0, lv_pairs = classify_lines(lines_v)
lg0, lg_pairs = classify_lines(lines_glin)

# Build homography M mapping 4 points (a0, a1, a2, a3) -> (b0, b1, b2, b3)
def proj_map_4pts(src, dst):
    # src[i] = (x, y, 1) -> map standard basis to src via S, standard basis to dst via D, then M = D @ S^{-1}
    def std_to(pts):
        # Solve c0*p0 + c1*p1 + c2*p2 = p3
        A = [[pts[c][r] for c in range(3)] + [pts[3][r]] for r in range(3)]
        for col in range(3):
            piv = next(r for r in range(col, 3) if A[r][col])
            A[col], A[piv] = A[piv], A[col]
            inv = A[col][col].inverse()
            A[col] = [v * inv for v in A[col]]
            for r in range(3):
                if r != col and A[r][col]:
                    f = A[r][col]
                    A[r] = [A[r][c] - f * A[col][c] for c in range(4)]
        cs = [A[i][3] for i in range(3)]
        return [[cs[c] * pts[c][r] for c in range(3)] for r in range(3)]
    S = std_to(src)
    D = std_to(dst)
    Sinv = inv3(S)
    return [[sum((D[i][k] * Sinv[k][j] for k in range(3)), ZERO) for j in range(3)] for i in range(3)]

# Index jets by point
v_map = {j[:2]: j for j in jets_v}
glin_map = {j[:2]: j for j in jets_glin}

# 48 possible conjugate-preserving bijections between the 7 lines
# Pick 4 points in general position from vellum lines:
# p0 = L1 cap L1_bar (rat), p1 = L2 cap L2_bar (rat), p2 = L3 cap L3_bar (rat), p3 = L0 cap L1 (non-rat)
# Wait: are p0, p1, p2, p3 in general position? Let's check! No 3 are collinear because p0,p1,p2 are intersections of distinct pairs, and p3 lies on L0 and L1 (so only p0 and p3 lie on L1!). Wait: could p1,p2,p3 be collinear? We can check dets, or just use the dual homography on 4 lines (L0, L1, L1_bar, L2) which are guaranteed in general position!
# Wait: L0, L1, L2, L3 are 4 lines, no 3 concurrent (since all 21 intersections are distinct!!).
# So 4 lines (lv0, lv_pairs[0][0], lv_pairs[1][0], lv_pairs[2][0]) are GUARANTEED in general position!!
# A point homography M transforms line l -> (M^{-1})^T l, so if N maps line coords lv_i -> lg_i, then M = (N^{-1})^T!
src_4lines = [lv0, lv_pairs[0][0], lv_pairs[1][0], lv_pairs[2][0]]

found_records = None
for perm in itertools.permutations(range(3)):
    for flips in itertools.product((0, 1), repeat=3):
        dst_4lines = [lg0, lg_pairs[perm[0]][flips[0]], lg_pairs[perm[1]][flips[1]], lg_pairs[perm[2]][flips[2]]]
        # N maps src_4lines -> dst_4lines (dual homography)
        N = proj_map_4pts(src_4lines, dst_4lines)
        Ninv = inv3(N)
        # M = Ninv^T maps points of vellum -> points of glass_lin
        M = [[Ninv[j][i] for j in range(3)] for i in range(3)]
        # Normalize M to be rational (if valid)
        sc = next(M[i][j] for i in range(3) for j in range(3) if M[i][j]).inverse()
        M = [[M[i][j] * sc for j in range(3)] for i in range(3)]
        if not all(M[i][j].b == 0 for i in range(3) for j in range(3)):
            continue
        # Test mapping all 21 jets of vellum -> glass_lin
        Minv = inv3(M)
        ok = True
        recs = []
        for jv in jets_v:
            # Map jv forward by M to find matching point & check slope
            jf = transform_jet(jv, M)
            pt_f = jf[:2]
            if pt_f not in glin_map:
                ok = False; break
            jg_lin = glin_map[pt_f]
            if jg_lin[2] != jf[2]: # slope must match!
                ok = False; break
            # Map jg_lin BACK by Minv to get b in chart A!
            jb_in_A = transform_jet(jg_lin, Minv)
            assert jb_in_A[:3] == jv[:3]
            recs.append((jv[0], jv[1], jb_in_A[3] - jv[3]))
        if ok:
            print('FOUND EXACT HOMOGRAPHY M! perm=', perm, 'flips=', flips)
            found_records = recs
            break
    if found_records: break

assert found_records is not None
key = key_for(found_records)
ct = bytes.fromhex(inst['seal']['ciphertext'])
mac = hmac.digest(key, b'jet-switch/v1/mac/' + ct, 'sha256').hex()
print('Computed MAC:', mac)
print('Expected MAC:', inst['seal']['mac'])
assert mac == inst['seal']['mac'], 'MAC mismatch!'
pad = hashlib.shake_256(b'jet-switch/v1/pad/' + key).digest(len(ct))
flag = bytes(a ^ b for a, b in zip(ct, pad))
print('FLAG:', flag.decode('utf-8'))
