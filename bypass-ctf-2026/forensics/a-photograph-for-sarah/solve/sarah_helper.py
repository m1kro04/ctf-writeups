import base64
import hashlib
import hmac
import json
import os
import struct
import zlib
from PIL import Image

BMP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "A_Photograph_for_Sarah.bmp")
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sarah")
PAGES_DIR = os.path.join(OUT_DIR, "pages")
os.makedirs(PAGES_DIR, exist_ok=True)

def load_meta():
    with open(BMP_PATH, "rb") as f:
        raw = f.read()
    bfType, bfSize, r1, r2, bfOffBits = struct.unpack("<2sIHHI", raw[:14])
    biSize, biWidth, biHeight, biPlanes, biBitCount, biComp, biSizeImage = struct.unpack("<IiiHHII", raw[14:38])
    row_stride = ((biWidth * biBitCount + 31) // 32) * 4
    expected_end = bfOffBits + row_stride * abs(biHeight)
    trail = raw[expected_end:]
    assert trail[:6] == b"PHOT4\x00"
    jlen, = struct.unpack("<I", trail[6:10])
    meta = json.loads(trail[10:10+jlen].decode("utf-8"))
    nb = meta["notebook"]
    pages = {p["number"]: p for p in nb["pages"]}
    return meta, nb, pages

def decrypt_page(nb, pages, page_num, prev_answer):
    salt_bytes = bytes.fromhex(nb["salt"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt_bytes).digest()
    page = pages[page_num]
    ct = base64.b64decode(page["body"])
    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        msg = struct.pack(">HI", page_num, counter)
        stream.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
    comp = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    pt = zlib.decompress(comp)
    h = hashlib.sha256(pt).hexdigest()
    assert h == page["sha256"], f"SHA256 mismatch for page {page_num}: {h} != {page['sha256']}"
    return pt.decode("utf-8")

def solve_mod(A, b, mod):
    n = len(b)
    M = [list(A[i]) + [b[i] % mod] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % mod != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, mod)
        for j in range(col, n + 1):
            M[col][j] = (M[col][j] * inv) % mod
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                for j in range(col, n + 1):
                    M[r][j] = (M[r][j] - f * M[col][j]) % mod
    return [M[i][n] for i in range(n)]

def decode_bmp(meta):
    im = Image.open(BMP_PATH)
    px = im.load()
    W, H = im.size
    assert (W, H) == (312, 19)

    all_bytes = bytearray()
    for pinfo in meta["panels"]:
        p = pinfo["panel"]
        x_ref0 = 39 * p
        x_neg0 = 39 * p + 20
        cal = pinfo["calibration"]

        # 1. Solve affine geometry mod 19
        geom = None
        for i in range(len(cal)):
            for j in range(i + 1, len(cal)):
                for k in range(j + 1, len(cal)):
                    tri = [cal[i], cal[j], cal[k]]
                    A3 = [[c[0], c[1], 1] for c in tri]
                    sx = solve_mod(A3, [c[2] for c in tri], 19)
                    sy = solve_mod(A3, [c[3] for c in tri], 19)
                    if sx is not None and sy is not None:
                        # verify all cal
                        ok = all(
                            (sx[0]*c[0] + sx[1]*c[1] + sx[2]) % 19 == c[2] and
                            (sy[0]*c[0] + sy[1]*c[1] + sy[2]) % 19 == c[3]
                            for c in cal
                        )
                        if ok:
                            geom = (sx, sy)
                            break
                if geom: break
            if geom: break
        assert geom is not None, f"Panel {p}: geometry failed"
        sx, sy = geom

        # 2. Solve exposure mod 251 from unchanged cal pixels
        vals = []
        for x, y, X, Y in cal:
            rv = px[x_ref0 + x, y][0]
            nv = px[x_neg0 + X, Y][0]
            vals.append((rv, nv))
        scale = offset = None
        for i in range(len(vals)):
            for j in range(i + 1, len(vals)):
                r1, n1 = vals[i]
                r2, n2 = vals[j]
                if (r1 - r2) % 251 != 0:
                    s = ((n1 - n2) * pow((r1 - r2) % 251, -1, 251)) % 251
                    o = (n1 - s * r1) % 251
                    if s != 0 and all((s * r + o) % 251 == n for r, n in vals):
                        scale, offset = s, o
                        break
            if scale is not None:
                break
        assert scale is not None, f"Panel {p}: exposure failed"
        inv_s = pow(scale, -1, 251)

        # 3. Readout bits
        bits = []
        for x, y in pinfo["readout"]:
            X = (sx[0]*x + sx[1]*y + sx[2]) % 19
            Y = (sy[0]*x + sy[1]*y + sy[2]) % 19
            rv = px[x_ref0 + x, y][0]
            nv = px[x_neg0 + X, Y][0]
            mod_v = ((nv - offset) * inv_s) % 251
            diff = (mod_v - rv) % 251
            if diff == 1:
                bits.append(1)
            elif diff == 250:
                bits.append(0)
            else:
                raise AssertionError(f"Panel {p} ({x},{y}): diff={diff} (rv={rv}, mod_v={mod_v})")
        assert len(bits) % 8 == 0
        pbytes = bytearray()
        for i in range(0, len(bits), 8):
            b = 0
            for j in range(8):
                b = (b << 1) | bits[i + j]
            pbytes.append(b)
        print(f"Panel {p}: scale={scale}, offset={offset}, bytes={pbytes.hex()}")
        all_bytes.extend(pbytes)

    return all_bytes.hex()

if __name__ == "__main__":
    meta, nb, pages = load_meta()
    token = decode_bmp(meta)
    print("Native token:", token)
    p1_str = decrypt_page(nb, pages, 1, token)
    with open(os.path.join(PAGES_DIR, "page_01.json"), "w") as f:
        f.write(p1_str)
    p1 = json.loads(p1_str)
    print("\n=== PAGE 1 ===")
    print("Description:", p1["description"])
    for e in p1["evidence"]:
        print("Evidence:", e["name"], list(e.keys()), (len(e["base64"]) if "base64" in e else str(e.get("json"))[:500]))
