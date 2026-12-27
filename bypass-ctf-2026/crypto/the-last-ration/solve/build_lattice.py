import os
import hashlib
import hmac
import json
import math
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "the_last_ration"))
import salt_lake

P = salt_lake.TAG_FIELD

def inv(x):
    return pow(x % P, P - 2, P)

def fit_mobius(x1, x2, x3, y1, y2, y3):
    mx00 = (x2 - x3) % P
    mx01 = (-x1 * mx00) % P
    mx10 = (x2 - x1) % P
    mx11 = (-x3 * mx10) % P

    my00 = (y2 - y3) % P
    my01 = (-y1 * my00) % P
    my10 = (y2 - y1) % P
    my11 = (-y3 * my10) % P

    a = (my11 * mx00 - my01 * mx10) % P
    b = (my11 * mx01 - my01 * mx11) % P
    c = (-my10 * mx00 + my00 * mx10) % P
    dd = (-my10 * mx01 + my00 * mx11) % P
    return (a, b, c, dd)

def apply_mobius(m, x):
    a, b, c, dd = m
    den = (c * x + dd) % P
    if den == 0:
        return None
    return ((a * x + b) * inv(den)) % P

def find_map(P0, P1):
    set1 = set(P1)
    n = len(P0)
    inv_diff1 = [[0]*n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                inv_diff1[i][j] = inv(P1[i] - P1[j])
    rng = random.Random(42)
    for attempt in range(50):
        x1, x2, x3, x4 = rng.sample(P0, 4)
        r = ((x4 - x1) * (x3 - x2) * inv((x4 - x2) * (x3 - x1))) % P
        for i in range(n):
            y1 = P1[i]
            for j in range(n):
                if i == j:
                    continue
                y2 = P1[j]
                t_vals = {}
                for k in range(n):
                    if k == i or k == j:
                        continue
                    tk = ((P1[k] - y1) * inv_diff1[k][j]) % P
                    t_vals[tk] = P1[k]
                for tk, y3 in t_vals.items():
                    if (r * tk) % P in t_vals:
                        m = fit_mobius(x1, x2, x3, y1, y2, y3)
                        hits = sum(1 for x in P0 if apply_mobius(m, x) in set1)
                        if hits >= 60:
                            return m
    raise RuntimeError("Map not found")

def build_lattice(data, out_path):
    T = [disp["tickets"] for disp in data["dispatchers"]]
    m01 = find_map(T[0], T[1])
    m02 = find_map(T[0], T[2])
    set1 = set(T[1])
    set2 = set(T[2])
    core_0 = sorted(x for x in T[0] if apply_mobius(m01, x) in set1 and apply_mobius(m02, x) in set2)
    assert len(core_0) == 64

    pos = [{val: idx for idx, val in enumerate(T[i])} for i in range(3)]
    core_idx = [[], [], []]
    for x0 in core_0:
        x1 = apply_mobius(m01, x0)
        x2 = apply_mobius(m02, x0)
        core_idx[0].append(pos[0][x0])
        core_idx[1].append(pos[1][x1])
        core_idx[2].append(pos[2][x2])

    local_idx = []
    for i in range(3):
        cset = set(core_idx[i])
        lidx = [idx for idx in range(len(T[i])) if idx not in cset]
        assert len(lidx) == 8
        local_idx.append(lidx)

    # Variables:
    # 0..127: x_{2m} = w_{m,0} - 128, x_{2m+1} = w_{m,1} - 128 (in [-128, 127])
    # 128..151: z_{8i+l} = u^{(i)}_l - 32768 (in [-32768, 32767])
    # Equations k = 0..77 (26 per dispatcher):
    # sum_j A[k][j] * v[j] - e'[k] == Y[k] (mod q_k)
    # where e'[k] = e[k] - 2^(cut_k - 1) in [-2^(cut_k-1), 2^(cut_k-1)-1]
    N_VAR = 152
    N_EQ = 78
    DIM = N_EQ + N_VAR + 1  # 231

    W_core = 1 << 12   # 4096 -> 128 * 4096 = 2^19
    W_local = 1 << 4   # 16   -> 32768 * 16 = 2^19
    W_t = 1 << 18      # 2^18 ~ 2^19 / sqrt(3)

    W_var = [W_core] * 128 + [W_local] * 24
    W_err = []
    Q_list = []
    A = []
    Y = []

    for i in range(3):
        disp = data["dispatchers"][i]
        q = disp["field"]
        for rec in disp["receipts"]:
            cut, salt, coeffs, top = rec
            row_a = [0] * N_VAR
            const_shift = 0
            for m in range(64):
                c = coeffs[core_idx[i][m]]
                if i == 0:
                    row_a[2 * m] = c % q
                    row_a[2 * m + 1] = (256 * c) % q
                    const_shift = (const_shift + 32896 * c) % q
                elif i == 1:
                    row_a[2 * m] = (256 * c) % q
                    row_a[2 * m + 1] = c % q
                    const_shift = (const_shift + 32896 * c) % q
                else:
                    row_a[2 * m] = c % q
                    row_a[2 * m + 1] = (-256 * c) % q
                    const_shift = (const_shift + 32640 * c) % q
            for l in range(8):
                c = coeffs[local_idx[i][l]]
                row_a[128 + 8 * i + l] = c % q
                const_shift = (const_shift + 32768 * c) % q

            yk = ((top << cut) + (1 << (cut - 1)) - salt - const_shift) % q
            W_err.append(1 << (20 - cut))
            Q_list.append(q)
            A.append(row_a)
            Y.append(yk)

    def center_mod(val, q):
        val %= q
        if val > q // 2:
            val -= q
        return val

    # Columns: 0..77 (errors), 78..229 (vars), 230 (Kannan)
    # Rows:
    #   0..77: q_k rows (diagonal W_err[k] * q_k in col k)
    #   78..229: var j rows (W_err[k] * center_mod(A[k][j], q_k) in col k, W_var[j] in col 78+j)
    #   230: Kannan row (W_err[k] * center_mod(-Y[k], q_k) in col k, W_t in col 230)
    B = [[0] * DIM for _ in range(DIM)]
    for k in range(N_EQ):
        B[k][k] = W_err[k] * Q_list[k]
    for j in range(N_VAR):
        for k in range(N_EQ):
            B[N_EQ + j][k] = W_err[k] * center_mod(A[k][j], Q_list[k])
        B[N_EQ + j][N_EQ + j] = W_var[j]
    for k in range(N_EQ):
        B[N_EQ + N_VAR][k] = W_err[k] * center_mod(-Y[k], Q_list[k])
    B[N_EQ + N_VAR][N_EQ + N_VAR] = W_t

    log2_det = sum(math.log2(B[i][i]) for i in range(DIM))
    gh = math.sqrt(DIM / (2 * math.pi * math.e)) * (2 ** (log2_det / DIM))
    exp_target = math.sqrt((230 / 3.0) * (2**19)**2 + W_t**2)
    print(f"DIM={DIM}, log2(det)={log2_det:.2f}, det^(1/D)=2^{log2_det/DIM:.3f}, GH={gh:.1f}, exp_target={exp_target:.1f}, ratio={gh/exp_target:.1f}")

    with open(out_path, "w") as f:
        f.write(f"{DIM} {DIM}\n")
        for row in B:
            f.write(" ".join(map(str, row)) + "\n")

    return {
        "core_0": core_0,
        "core_idx": core_idx,
        "local_idx": local_idx,
        "W_var": W_var,
        "W_err": W_err,
        "W_t": W_t,
        "Q_list": Q_list,
        "A": A,
        "Y": Y,
        "B": B,
    }

def verify_synthetic():
    # Generate a synthetic instance and record ground truth!
    rng = salt_lake.rng
    labels = rng.sample(range(salt_lake.TAG_FIELD), salt_lake.SHARED + len(salt_lake.FIELDS) * salt_lake.LOCAL)
    core = labels[:salt_lake.SHARED]
    values = {x: salt_lake.secrets.token_bytes(2) for x in labels}
    decoders = []
    for i, q in enumerate(salt_lake.FIELDS):
        tickets = core + labels[salt_lake.SHARED + i * salt_lake.LOCAL : salt_lake.SHARED + (i + 1) * salt_lake.LOCAL]
        aliases = salt_lake.projective(tickets)
        rng.shuffle(tickets)
        balances = [salt_lake.interpret(values[x], i) for x in tickets]
        receipts = []
        for _ in range(salt_lake.RECEIPTS):
            coefficients = [rng.randrange(q) for _ in tickets]
            salt = rng.randrange(q)
            cut = rng.randrange(16, 21)
            reading = (salt + sum(a * b for a, b in zip(coefficients, balances))) % q
            receipts.append([cut, salt, coefficients, reading >> cut])
        decoders.append({
            "field": q,
            "tickets": [aliases[x] for x in tickets],
            "receipts": receipts,
        })
        if i == 0:
            original_order = sorted(core, key=aliases.__getitem__)
            alias0_to_label = {aliases[x]: x for x in tickets}
            orig_values_core = [values[x] for x in original_order]
        if i == 0:
            alias0_bal = {aliases[x]: salt_lake.interpret(values[x], 0) for x in tickets}
        elif i == 1:
            alias1_bal = {aliases[x]: salt_lake.interpret(values[x], 1) for x in tickets}
        else:
            alias2_bal = {aliases[x]: salt_lake.interpret(values[x], 2) for x in tickets}

    flag = b"BYPASS{synthetic_test_flag_salt_lake}"
    key = salt_lake.digest(orig_values_core)
    data = {"dispatchers": decoders, "transmission": salt_lake.seal(flag, key)}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "synth.json"), "w") as f:
        json.dump(data, f)

    info = build_lattice(data, os.path.join(os.path.dirname(os.path.abspath(__file__)), "synth_B.txt"))
    # Build ground truth v vector
    v = [0] * 152
    for m, x0 in enumerate(info["core_0"]):
        lbl = alias0_to_label[x0]
        word = values[lbl]
        assert word == orig_values_core[m]
        v[2 * m] = word[0] - 128
        v[2 * m + 1] = word[1] - 128
    bals = [alias0_bal, alias1_bal, alias2_bal]
    for i in range(3):
        for l in range(8):
            tk = data["dispatchers"][i]["tickets"][info["local_idx"][i][l]]
            v[128 + 8 * i + l] = bals[i][tk] - 32768

    # Check every equation!
    B = info["B"]
    N_EQ, N_VAR = 78, 152
    DIM = 231
    # Compute target vector as combination of rows of B
    # First compute coeff vector c of length 231
    c_rows = [0] * DIM
    for j in range(N_VAR):
        c_rows[N_EQ + j] = v[j]
    c_rows[N_EQ + N_VAR] = 1
    # Now compute partial sum in cols 0..77, divide by B[k][k] to get -u_k
    vec = [0] * DIM
    for r in range(N_EQ, DIM):
        if c_rows[r]:
            for col in range(DIM):
                vec[col] += c_rows[r] * B[r][col]
    for k in range(N_EQ):
        q = info["Q_list"][k]
        w = info["W_err"][k]
        assert vec[k] % w == 0
        rem = (vec[k] // w) % q
        if rem > q // 2:
            rem -= q
        uk = (vec[k] // w - rem) // q
        c_rows[k] = -uk
        vec[k] -= uk * B[k][k]
        # Verify rem is in [-2^(cut-1), 2^(cut-1)-1]
        cut = 20 - int(round(math.log2(w)))
        assert -(1 << (cut - 1)) <= rem < (1 << (cut - 1)), f"Failed eq {k}: rem={rem}, cut={cut}"

    norm = math.sqrt(sum(x * x for x in vec))
    print(f"SYNTHETIC VERIFICATION PASSED! Exact target norm = {norm:.1f} (in lattice = True)")

if __name__ == "__main__":
    print("=== Verifying synthetic instance ===")
    verify_synthetic()
    print("=== Building challenge lattice ===")
    real_data = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "quarantine_receipts.json")))
    build_lattice(real_data, os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_B.txt"))
