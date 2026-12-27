import os
import json, math, time, hashlib
from concurrent.futures import ProcessPoolExecutor
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "beacon.json")) as f:
    d = json.load(f)
p, g, A = d['p'], d['g'], d['A']
ct = bytes.fromhex(d['flag_ciphertext'])
factors = [
    2, 904898101, 3786465197, 2455863073, 3914599631,
    5689296659, 4609161301, 8354868023, 8579525827, 7174665863,
    10288003463, 8712499427, 14484115433, 15109127641,
    12819100267, 17070904247, 15815676271
]

def solve_prime(q):
    exp = (p - 1) // q
    gq = pow(g, exp, p)
    Aq = pow(A, exp, p)
    if gq == 1:
        assert Aq == 1
        return (q, None)
    if q == 2:
        return (2, 0 if Aq == 1 else 1)
    m = math.isqrt(q) + 1
    table = {}
    cur = 1
    for j in range(m):
        table[cur] = j
        cur = (cur * gq) % p
    inv_gm = pow(cur, -1, p)
    gamma = Aq
    for i in range(m):
        if gamma in table:
            x = i * m + table[gamma]
            assert pow(gq, x, p) == Aq
            return (q, x)
        gamma = (gamma * inv_gm) % p
    raise RuntimeError(f'Not found for {q}')

def try_decrypt(cand_a, label):
    # Prepare candidate byte encodings of a
    a_dec = str(cand_a).encode()
    a_hex = f'{cand_a:x}'.encode()
    a_be_min = cand_a.to_bytes((cand_a.bit_length() + 7) // 8, 'big')
    a_le_min = cand_a.to_bytes((cand_a.bit_length() + 7) // 8, 'little')
    a_be_p = cand_a.to_bytes((p.bit_length() + 7) // 8, 'big')
    a_le_p = cand_a.to_bytes((p.bit_length() + 7) // 8, 'little')
    encodings = [
        ('dec', a_dec), ('hex', a_hex),
        ('be_min', a_be_min), ('le_min', a_le_min),
        ('be_p', a_be_p), ('le_p', a_le_p),
    ]
    hashes = []
    for name, raw in encodings:
        hashes.append((f'sha256({name})', hashlib.sha256(raw).digest()))
        hashes.append((f'sha512({name})', hashlib.sha512(raw).digest()))
        hashes.append((f'md5({name})', hashlib.md5(raw).digest()))
        hashes.append((f'shake256({name})', hashlib.shake_256(raw).digest(len(ct))))
        hashes.append((f'raw({name})', raw))

    def check(pt, desc):
        if b'BYPASS_CTF{' in pt or b'CTF{' in pt or all(32 <= b < 127 for b in pt):
            print(f'HIT [{label} / {desc}]: {pt!r}')

    for hname, h in hashes:
        # 1. XOR repeating / shake
        if len(h) >= 16:
            pt = bytes(ct[i] ^ h[i % len(h)] for i in range(len(ct)))
            check(pt, f'xor({hname})')
        # 2. SHA256 CTR / chaining
        if len(h) == 32:
            # AES-256 ECB, CBC (iv = ct[:16]), CTR
            try:
                pt = AES.new(h, AES.MODE_ECB).decrypt(ct)
                check(pt, f'AES256-ECB({hname})')
            except Exception: pass
            try:
                pt = AES.new(h, AES.MODE_CBC, ct[:16]).decrypt(ct[16:])
                check(pt, f'AES256-CBC-iv0({hname})')
            except Exception: pass
            try:
                pt = AES.new(h, AES.MODE_CBC, b'\x00'*16).decrypt(ct)
                check(pt, f'AES256-CBC-zero({hname})')
            except Exception: pass
            # AES-128 with h[:16]
            try:
                pt = AES.new(h[:16], AES.MODE_ECB).decrypt(ct)
                check(pt, f'AES128-ECB({hname}[:16])')
            except Exception: pass
            try:
                pt = AES.new(h[:16], AES.MODE_CBC, ct[:16]).decrypt(ct[16:])
                check(pt, f'AES128-CBC-iv0({hname}[:16])')
            except Exception: pass
            try:
                pt = AES.new(h[:16], AES.MODE_CBC, h[16:]).decrypt(ct)
                check(pt, f'AES128-CBC-h16({hname})')
            except Exception: pass
            # SHA256 chain keystream: h0 = h, h1 = sha256(h0)...
            ks = h + hashlib.sha256(h).digest()
            check(bytes(a ^ b for a, b in zip(ct, ks)), f'sha256-chain({hname})')
        elif len(h) == 16:
            try:
                pt = AES.new(h, AES.MODE_ECB).decrypt(ct)
                check(pt, f'AES128-ECB({hname})')
            except Exception: pass
            try:
                pt = AES.new(h, AES.MODE_CBC, ct[:16]).decrypt(ct[16:])
                check(pt, f'AES128-CBC-iv0({hname})')
            except Exception: pass
            try:
                pt = AES.new(h, AES.MODE_CBC, b'\x00'*16).decrypt(ct)
                check(pt, f'AES128-CBC-zero({hname})')
            except Exception: pass

if __name__ == '__main__':
    t0 = time.time()
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(solve_prime, factors))
    print(f'Solved all in {time.time() - t0:.2f}s')
    M = 1
    for q, x in res:
        print(f'  q={q}: x={x}')
        if x is not None:
            M *= q
    a = 0
    for q, x in res:
        if x is None: continue
        Mi = M // q
        a = (a + x * Mi * pow(Mi, -1, q)) % M
    print('Order M == p-1?', M == p - 1, 'M == (p-1)//2?', M == (p - 1) // 2)
    print('a =', a)
    print('a bits:', a.bit_length())
    assert pow(g, a, p) == A
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "beacon_a.json"), 'w') as f:
        json.dump({'a': a, 'M': M, 'p': p, 'res': res}, f)
    try_decrypt(a, 'a')
    if M == (p - 1) // 2:
        try_decrypt(a + M, 'a+M')
