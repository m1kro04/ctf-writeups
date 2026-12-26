import json, sys, hashlib, base64, struct, zlib, itertools
from collections import defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(41)

# --- Record 0: Rotated Bit Bus ---
def solve_rec0(data):
    j = data[0]["json"]
    probes = j["probes"]
    # y_bit[slot] = x_bit[perm[slot]] ^ mask_bit[slot]
    perm = []
    mask = []
    for slot in range(32):
        best = None
        for src in range(32):
            for mb in (0, 1):
                errs = sum(1 for x, y in probes if (((x >> src) & 1) ^ mb) != ((y >> slot) & 1))
                if best is None or errs < best[0]:
                    best = (errs, src, mb)
        perm.append(best[1])
        mask.append(best[2])
    assert sorted(perm) == list(range(32))
    # Verify total probes with 1 error == 9
    bad = 0
    for x, y in probes:
        pred = 0
        for slot in range(32):
            if (((x >> perm[slot]) & 1) ^ mask[slot]):
                pred |= (1 << slot)
        diff = (pred ^ y).bit_count()
        if diff > 0:
            assert diff == 1
            bad += 1
    assert bad == 9

    raw = bytearray()
    for y in j["target"]:
        x = 0
        for slot in range(32):
            bit = ((y >> slot) & 1) ^ mask[slot]
            if bit:
                x |= (1 << perm[slot])
        raw.extend(x.to_bytes(4, "little"))
    ans = raw.rstrip(b"\x00").decode("ascii")
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Stripe Morgue ---
def lagrange_coeffs_mod_p(xs, ys, p):
    # Interpolate polynomial of degree < len(xs) passing through (xs[i], ys[i]) mod p
    n = len(xs)
    # Build Vandermonde + Gauss mod p (for multiple columns simultaneously!)
    # ys is list of length n, each element is list of C column values
    C = len(ys[0])
    M = []
    for i in range(n):
        row = []
        xp = 1
        for k in range(n):
            row.append(xp)
            xp = (xp * xs[i]) % p
        row.extend(ys[i])
        M.append(row)
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] != 0:
                piv = r
                break
        assert piv is not None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + C)]
    # Return n rows (constant first), each of length C
    return [M[r][n:] for r in range(n)]

def eval_poly_cols(rows, x, p):
    C = len(rows[0])
    res = [0] * C
    for row in reversed(rows):
        for c in range(C):
            res[c] = (res[c] * x + row[c]) % p
    return res

def solve_rec1(data):
    card = [f["json"] for f in data if f["name"] == "rack-card.json"][0]
    p = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    ncols = card["value_columns"]
    corrupt_k = card["corrupt_per_group"]

    groups = defaultdict(list)
    for f in data:
        if f["name"].startswith("shards/"):
            sid = f["name"].split("/")[-1].replace(".bin", "")
            raw = base64.b64decode(f["base64"])
            tag = raw[:tag_len].decode("ascii")
            x = raw[tag_len]
            vals = list(struct.unpack(f">{ncols}H", raw[tag_len + 1:]))
            groups[tag].append((sid, x, vals))

    print(f"Rec1 groups={len(groups)}, sizes={sorted(set(len(v) for v in groups.values()))}")

    chunks = {}
    bad_sids = []
    for tag, shards in sorted(groups.items()):
        m = len(shards)
        found = None
        for bad_pair in itertools.combinations(range(m), corrupt_k):
            bad_set = set(bad_pair)
            good = [shards[i] for i in range(m) if i not in bad_set]
            # Interpolate from first deg+1 good shards
            rows = lagrange_coeffs_mod_p([s[1] for s in good[:deg + 1]], [s[2] for s in good[:deg + 1]], p)
            # Check remaining good shards match ALL columns
            ok = True
            for sid, x, vals in good[deg + 1:]:
                if eval_poly_cols(rows, x, p) != vals:
                    ok = False
                    break
            if not ok:
                continue
            # Check bad shards differ in EVERY column
            for bi in bad_pair:
                sid, x, vals = shards[bi]
                pred = eval_poly_cols(rows, x, p)
                if any(a == b for a, b in zip(pred, vals)):
                    ok = False
                    break
            if not ok:
                continue
            # Check all coeff bytes in 0..255
            flat = [v for row in rows for v in row]
            if any(v > 255 for v in flat):
                continue
            frame = bytes(flat)
            cidx = frame[0]
            clen = frame[1]
            if 2 + clen + 4 <= len(frame):
                body = frame[:2 + clen]
                crc_s = struct.unpack(">I", frame[2 + clen : 6 + clen])[0]
                if (zlib.crc32(body) & 0xffffffff) == crc_s and all(b == 0 for b in frame[6 + clen:]):
                    found = (cidx, frame[2 : 2 + clen].decode("ascii"), [shards[bi][0] for bi in bad_pair])
                    break
        assert found is not None, f"Failed group {tag}"
        cidx, txt, bsids = found
        chunks[cidx] = txt
        bad_sids.extend(bsids)

    assert sorted(chunks.keys()) == list(range(len(groups)))
    full_txt = "".join(chunks[i] for i in range(len(groups)))
    bad_sids.sort()
    ans = f"{full_txt}|{','.join(bad_sids)}"
    print("Rec1 chunks:", len(chunks), "bad_sids:", len(bad_sids), "head:", ans[:100])
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(41, [a0, a1])
