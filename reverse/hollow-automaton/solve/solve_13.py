import json, sys, zlib, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(13)

def gf2_solve(rows_bits, rhs_bits, nvars):
    # rows_bits: list of int bitmasks of length nvars; rhs_bits: list of 0/1
    # Returns (particular_solution_int, nullspace_basis_list_of_ints)
    M = [(r | (b << nvars)) for r, b in zip(rows_bits, rhs_bits)]
    piv_row = 0
    piv_cols = []
    for col in range(nvars):
        piv = None
        for r in range(piv_row, len(M)):
            if (M[r] >> col) & 1:
                piv = r
                break
        if piv is None:
            continue
        M[piv_row], M[piv] = M[piv], M[piv_row]
        pv = M[piv_row]
        for r in range(len(M)):
            if r != piv_row and ((M[r] >> col) & 1):
                M[r] ^= pv
        piv_cols.append(col)
        piv_row += 1
    for r in range(piv_row, len(M)):
        assert (M[r] >> nvars) == 0, "Inconsistent GF(2) system!"
    piv_set = set(piv_cols)
    free_cols = [c for c in range(nvars) if c not in piv_set]
    sol = 0
    for idx, col in enumerate(piv_cols):
        if (M[idx] >> nvars) & 1:
            sol |= (1 << col)
    basis = []
    for fc in free_cols:
        vec = 1 << fc
        for idx, col in enumerate(piv_cols):
            if (M[idx] >> fc) & 1:
                vec |= (1 << col)
        basis.append(vec)
    return sol, basis

# --- Record 0: Unwritten Parities ---
def solve_rec0(data):
    j = data[0]["json"]
    W = j["width"]
    N = W * W
    known = {int(k): v for k, v in j["known"].items()}
    unknowns = [i for i in range(N) if i not in known]
    unk_idx = {cell: idx for idx, cell in enumerate(unknowns)}
    rows = []
    rhs = []
    for eq in j["parities"]:
        mask = 0
        val = eq["parity"]
        for c in eq["cells"]:
            if c in known:
                val ^= known[c]
            else:
                mask |= (1 << unk_idx[c])
        rows.append(mask)
        rhs.append(val)
    sol, basis = gf2_solve(rows, rhs, len(unknowns))
    print(f"Rec0 unknowns={len(unknowns)}, nullity={len(basis)}")
    target_crc = j["checksum"]
    matches = []
    for comb in range(1 << len(basis)):
        v = sol
        for bi, bvec in enumerate(basis):
            if (comb >> bi) & 1:
                v ^= bvec
        grid = [0] * N
        for c, val in known.items():
            grid[c] = val
        for idx, c in enumerate(unknowns):
            grid[c] = (v >> idx) & 1
        s = "".join(map(str, grid))
        if (zlib.crc32(s.encode("ascii")) & 0xffffffff) == target_crc:
            matches.append(s)
    assert len(matches) == 1
    print("Rec0 ans:", matches[0][:60], "...")
    return matches[0]

# --- Record 1: Triangular Function ---
def solve_rec1(data):
    j = data[0]["json"]
    W = j["width"]
    probes = j["probes"]
    funcs = [] # for each bit i: (const, lin_mask, quad_pairs)
    for i in range(W):
        pairs = [(p, q) for p in range(i) for q in range(p + 1, i)]
        nvars = 1 + i + len(pairs)
        rows = []
        rhs = []
        for x, y in probes:
            m = 1 # constant term
            for k in range(i):
                if (x >> k) & 1:
                    m |= (1 << (1 + k))
            for pi, (p, q) in enumerate(pairs):
                if ((x >> p) & 1) and ((x >> q) & 1):
                    m |= (1 << (1 + i + pi))
            rows.append(m)
            rhs.append(((x ^ y) >> i) & 1)
        sol, basis = gf2_solve(rows, rhs, nvars)
        assert len(basis) == 0, f"Bit {i} nullity {len(basis)}"
        const = sol & 1
        lin = (sol >> 1) & ((1 << i) - 1)
        qps = [pairs[pi] for pi in range(len(pairs)) if (sol >> (1 + i + pi)) & 1]
        if i >= 2:
            assert len(qps) == 1, f"Bit {i} qps={qps}"
        funcs.append((const, lin, qps))

    # Invert on target
    raw = bytearray()
    for y in j["target"]:
        x = 0
        for i in range(W):
            const, lin, qps = funcs[i]
            fval = const ^ (bin(x & lin).count("1") & 1)
            for p, q in qps:
                fval ^= (((x >> p) & 1) & ((x >> q) & 1))
            xi = ((y >> i) & 1) ^ fval
            x |= (xi << i)
        raw.extend(x.to_bytes(3, "little"))
    ans = raw.rstrip(b"\x00").decode("ascii")
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(13, [a0, a1])
