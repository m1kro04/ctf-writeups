import os
import numpy as np, subprocess, json, hashlib, hmac, struct, random
from sympy import ZZ
from sympy.polys.matrices import DomainMatrix

M = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "M_full.npy"))
inp = '\n'.join(' '.join(str(int(x)) for x in row) for row in M) + '\n'
res = subprocess.run([os.path.join(os.path.dirname(os.path.abspath(__file__)), "ladder_dp")], input=inp, text=True, capture_output=True, check=True)
material_str = res.stdout.strip()
visited = json.loads(material_str)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spec.json")) as f:
    spec = json.load(f)

def dec_env(mat_str, sealed):
    ct = bytes.fromhex(sealed['ciphertext'])
    key = hashlib.sha256(mat_str.encode('ascii')).digest()
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        stream.extend(hmac.new(key, struct.pack('>I', ctr), hashlib.sha256).digest())
        ctr += 1
    pt = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    if hashlib.sha256(pt).hexdigest() == sealed['sha256']:
        return pt
    return None

stage2 = json.loads(dec_env(material_str, spec['sealed']).decode('utf-8'))
obs = stage2['observed']
sealed2 = stage2['sealed']
p = (1 << 61) - 1
step = 1 << 37
half_step = 1 << 36

def build_T(cell_mode):
    T = []
    for i in range(1, 37):
        cell = visited[i] if cell_mode == '3' else visited[i][:2]
        row = []
        for j in range(6):
            s = json.dumps([i, cell, j], separators=(',', ':'))
            h = hashlib.sha256(s.encode('ascii')).digest()
            val = struct.unpack('>Q', h[:8])[0]
            t_ij = 1 + (val % (p - 1))
            row.append(t_ij)
        T.append(row)
    return T

def check_z(z, T):
    if not all(0 <= v < p for v in z):
        return False
    bad = 0
    for i in range(36):
        r = sum(T[i][j] * z[j] for j in range(6)) % p
        if (r >> 37) != obs[i]:
            bad += 1
            if bad > 2:
                return False
    return bad == 2

S = 1 << 24  # scale errors by 2^24 -> error*S <= 2^60, z <= 2^61
W_emb = 1 << 60

rng = random.Random(2026)
for cell_mode in ('3', '2'):
    print(f'=== Testing cell_mode={cell_mode} ===')
    T = build_T(cell_mode)
    # Center c_i = obs[i] * 2^37 + 2^36
    C = [q * step + half_step for q in obs]
    m = 22
    found = False
    for trial in range(40):
        idxs = sorted(rng.sample(range(36), m))
        # Basis rows (m + 7) x (m + 7):
        # cols 0..m-1: scaled errors S * e'_i
        # cols m..m+5: z_j
        # col m+6: embedding W_emb
        rows = []
        for a, i in enumerate(idxs):
            row = [0] * (m + 7)
            row[a] = S * p
            rows.append(row)
        for j in range(6):
            row = [0] * (m + 7)
            for a, i in enumerate(idxs):
                row[a] = S * T[i][j]
            row[m + j] = 1
            rows.append(row)
        trow = [0] * (m + 7)
        for a, i in enumerate(idxs):
            trow[a] = -S * C[i]
        trow[m + 6] = W_emb
        rows.append(trow)

        dm = DomainMatrix([[ZZ(v) for v in r] for r in rows], (m + 7, m + 7), ZZ)
        red = dm.lll().to_Matrix()
        for r_i in range(m + 7):
            emb = int(red[r_i, m + 6])
            if abs(emb) == W_emb:
                sign = 1 if emb == W_emb else -1
                z = [(sign * int(red[r_i, m + j])) % p for j in range(6)]
                if check_z(z, T):
                    print(f'FOUND z on trial {trial}!! z = {z}')
                    z_str = json.dumps(z, separators=(',', ':'))
                    pt2 = dec_env(z_str, sealed2)
                    print('STAGE 2 DECRYPTED:', pt2)
                    found = True
                    break
        if found:
            break
    if found:
        break
