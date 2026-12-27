#!/usr/bin/env python3
"""
FEDRA Blackout Logs (Bypass CTF 2026, 150 pts) — Full Stage 1 (BLKCAP7),
Stage 2 (BLKT2), and Stage 3 (17-entry PLX4/PLR4 SHAKE256("BA") archive) solver.
"""
import base64
import hashlib
import itertools
import json
import os
import struct
import sys
import traceback
import zlib
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
IMG_PATH = os.path.join(HERE, "..", "challenge", "FEDRA_Blackout_Logs.img")
ANS_PATH = os.path.join(HERE, "answers.json")
EVENT_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

sys.path.insert(0, os.path.join(EVENT_ROOT, "misc", "cordyceps-census", "solve"))
import cc_solvers

sys.path.insert(0, os.path.join(EVENT_ROOT, "steganography", "dead-air-hymn", "solve"))
import dah_solver


def unpack_blkcap7_to_blkt2(img_path=IMG_PATH):
    """Stage 1: Recover 16-bit tag wiring, reconstruct 205 RAID-5 XOR extents, inflate BLKT2."""
    data = open(img_path, "rb").read()
    magic, hdr_len, rec_count = struct.unpack_from("<8sII", data, 0)
    assert magic == b"BLKCAP7\x00" or magic.startswith(b"BLKCAP7"), f"Unexpected magic: {magic!r}"
    hdr = json.loads(data[16 : 16 + hdr_len].decode("utf-8"))

    cal = dict(hdr["calibration"])
    xor_mask = cal[0]
    bit_map = {}
    for b in range(16):
        phys = cal[1 << b] ^ xor_mask
        assert phys != 0 and (phys & (phys - 1)) == 0
        bit_map[b] = phys.bit_length() - 1
    assert len(set(bit_map.values())) == 16
    inv_bit_map = {p: b for b, p in bit_map.items()}

    def phys_to_log(y):
        y ^= xor_mask
        out = 0
        for p in range(16):
            if (y >> p) & 1:
                out |= 1 << inv_bit_map[p]
        return out

    off = 16 + hdr_len
    recs = {}
    for i in range(rec_count):
        chunk = data[off + i * 1040 : off + (i + 1) * 1040]
        rmagic, ptag, gen, kind, res, bsz = struct.unpack_from("<4sHHBBH", chunk, 0)
        assert rmagic == b"BSEC"
        crc_stored = struct.unpack_from("<I", chunk, 12 + 1024)[0]
        if (zlib.crc32(chunk[: 12 + 1024]) & 0xFFFFFFFF) != crc_stored:
            continue
        recs.setdefault((kind, phys_to_log(ptag), gen), []).append((bsz, chunk[12 : 12 + 1024]))

    def get_verified_body(kind, ltag, gen, sha_hex):
        for bsz, bf in recs.get((kind, ltag, gen), []):
            if hashlib.sha256(bf).hexdigest() == sha_hex:
                return bf[:bsz]
        raise KeyError(f"Missing verified record {(kind, ltag, gen, sha_hex)}")

    root_ltag, root_gen, root_sha = hdr["root"][0]
    k5_json = json.loads(get_verified_body(5, root_ltag, root_gen, root_sha).rstrip(b"\x00").decode("utf-8"))
    extents = []
    for k4_ltag, k4_gen, k4_sha in k5_json:
        k4_json = json.loads(get_verified_body(4, k4_ltag, k4_gen, k4_sha).rstrip(b"\x00").decode("utf-8"))
        for k3_ltag, k3_gen, k3_sha in k4_json:
            k3_json = json.loads(get_verified_body(3, k3_ltag, k3_gen, k3_sha).rstrip(b"\x00").decode("utf-8"))
            extents.extend(k3_json)

    extents.sort(key=lambda e: e["extent"])
    assert [e["extent"] for e in extents] == list(range(len(extents)))

    out_buf = bytearray()
    for e in extents:
        gen = e["generation"]
        lanes, missing = [], []
        for idx, ltag in enumerate(e["lanes"]):
            cand = recs.get((1, ltag, gen), [])
            if len(cand) == 1:
                lanes.append(cand[0][1])
            elif len(cand) == 0:
                lanes.append(None)
                missing.append(idx)
            else:
                raise ValueError(f"Multiple candidates for {(ltag, gen)}")
        assert len(missing) == 1
        par = recs[(2, e["parity"], gen)][0][1]
        rec_lane = bytearray(par)
        for ln in lanes:
            if ln is not None:
                for j in range(1024):
                    rec_lane[j] ^= ln[j]
        lanes[missing[0]] = bytes(rec_lane)
        joined = b"".join(lanes)
        assert hashlib.sha256(joined).hexdigest() == e["digest"]
        out_buf.extend(joined)

    archive = zlib.decompress(bytes(out_buf[: hdr["compressed_length"]]))
    assert hashlib.sha256(archive).hexdigest() == hdr["archive_sha256"]
    return archive


def unpack_stage1_and_stage2(img_path=IMG_PATH):
    """Stage 1 + Stage 2: Extract BLKT2 image, recover DISPATCH from CLK2/HIX2/PLF2, assemble PLX4 entries."""
    data = unpack_blkcap7_to_blkt2(img_path)
    N = len(data) // 512

    s0 = data[:512]
    root_hash = s0[6:38]
    clks = defaultdict(list)
    hixs = []
    plfs = defaultdict(list)
    by_seq = {}

    for i in range(N):
        s = data[i * 512 : (i + 1) * 512]
        m = s[:4]
        if m == b"CLK2":
            if (zlib.crc32(s[:13]) & 0xFFFFFFFF) == struct.unpack(">I", s[13:17])[0]:
                _, med, ref, loc = struct.unpack(">4sBII", s[:13])
                clks[med].append((ref, loc))
        elif m == b"HIX2":
            if (zlib.crc32(s[:82]) & 0xFFFFFFFF) == struct.unpack(">I", s[82:86])[0]:
                _, seq, tick, rid, prev, sha = struct.unpack(">4sHI8s32s32s", s[:82])
                hixs.append((seq, tick, rid, prev, sha))
        elif m == b"PLF2":
            if (zlib.crc32(s[:25]) & 0xFFFFFFFF) == struct.unpack(">I", s[25:29])[0]:
                _, med, loc, frag = struct.unpack(">4sBI16s", s[:25])
                plfs[med].append((loc, frag))
        elif m == b"PLX4":
            seq, part, parts, sz = struct.unpack(">HHHH", s[4:12])
            body = s[12 : 12 + sz]
            crc_stored = struct.unpack(">I", s[12 + sz : 12 + sz + 4])[0]
            if (zlib.crc32(s[: 12 + sz]) & 0xFFFFFFFF) == crc_stored:
                by_seq.setdefault(seq, {})[part] = (parts, body)

    by_sha = {h[4]: h for h in hixs}
    chain = []
    cur = root_hash
    while cur in by_sha:
        h = by_sha[cur]
        chain.append(h)
        cur = h[3]
    chain.reverse()

    off0 = Counter(loc - ref for ref, loc in clks[0]).most_common(1)[0][0]
    off1 = Counter(loc - ref for ref, loc in clks[1]).most_common(1)[0][0]
    plf0 = defaultdict(list)
    for loc, frag in plfs[0]:
        plf0[loc - off0].append(frag)
    plf1 = defaultdict(list)
    for loc, frag in plfs[1]:
        plf1[loc - off1].append(frag)

    d_chunks = {}
    for seq, tick, rid, prev, sha in chain:
        hdr_bytes = struct.pack(">HI8s32s", seq, tick, rid, prev)
        cand0 = [f for r, fs in plf0.items() if abs(r - tick) <= 20 for f in fs]
        cand1 = [f for r, fs in plf1.items() if abs(r - tick) <= 20 for f in fs]
        found = None
        for a in cand0:
            for b in cand1:
                payload = bytes(x ^ y for x, y in zip(a + b, prev))
                if hashlib.sha256(hdr_bytes + payload).digest() == sha:
                    found = payload
                    break
            if found is not None:
                break
        assert found is not None
        if found[:1] == b"D":
            d_chunks[found[1]] = found[3 : 3 + found[2]]

    dispatch = zlib.decompress(b"".join(d_chunks[k] for k in sorted(d_chunks))).decode("utf-8")

    entries = {}
    for seq in sorted(by_seq):
        pdict = by_seq[seq]
        total_parts = next(iter(pdict.values()))[0]
        entries[seq] = b"".join(pdict[k][1] for k in range(total_parts))
    return dispatch, entries


def decrypt_plr4(entries, seq, prev_str):
    ct = entries[seq]
    ks = hashlib.shake_256(b"BA" + struct.pack(">I", seq) + prev_str.encode("utf-8")).digest(len(ct))
    pt = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))
    if not pt.startswith(b"PLR4"):
        return pt.decode("utf-8")
    pos = 4
    recs = []
    while pos < len(pt):
        hlen, fcnt = struct.unpack_from(">II", pt, pos)
        pos += 8
        hdr = json.loads(pt[pos : pos + hlen].decode("utf-8"))
        pos += hlen
        obs = []
        raw_files = {}
        for _ in range(fcnt):
            nlen, fsz = struct.unpack_from(">HI", pt, pos)
            pos += 6
            name = pt[pos : pos + nlen].decode("utf-8")
            pos += nlen
            fbytes = pt[pos : pos + fsz]
            pos += fsz
            raw_files[name] = fbytes
            item = {"name": name, "base64": base64.b64encode(fbytes).decode("ascii")}
            if name.endswith(".json"):
                item["json"] = json.loads(fbytes.decode("utf-8"))
            else:
                try:
                    item["text"] = fbytes.decode("utf-8")
                except UnicodeDecodeError:
                    pass
            obs.append(item)
        recs.append((hdr, obs, raw_files))
    return recs


LOCAL_SOLVERS = {}


def solve_carved_record_trail(spec, obs, raw_files):
    j = obs[0]["json"]
    blob = None
    for k in ("image", "blob_base64", "data_base64", "image_base64", "raw_base64", "stream_base64", "blob", "data"):
        if k in j and isinstance(j[k], str):
            try:
                blob = bytes.fromhex(j[k])
            except ValueError:
                blob = base64.b64decode(j[k])
            break
    term_hex = next((j[k] for k in ("terminal_digest", "terminal", "trusted_terminal", "trusted_terminal_digest") if k in j), None)
    term = bytes.fromhex(term_hex)
    marker = b"\x9d\x53\x52"
    pos = 0
    by_dig = {}
    while True:
        idx = blob.find(marker, pos)
        if idx == -1:
            break
        pos = idx + 1
        if idx + 26 > len(blob):
            continue
        seq = struct.unpack_from(">H", blob, idx + 3)[0]
        parent = blob[idx + 9 : idx + 25]
        plen = blob[idx + 25]
        end = idx + 26 + plen + 20
        if end > len(blob):
            continue
        payload = blob[idx + 26 : idx + 26 + plen]
        dig = blob[idx + 26 + plen : idx + 26 + plen + 16]
        crc_stored = struct.unpack_from(">I", blob, idx + 26 + plen + 16)[0]
        if (zlib.crc32(blob[idx + 3 : idx + 26 + plen + 16]) & 0xFFFFFFFF) != crc_stored:
            continue
        if hashlib.sha256(blob[idx + 3 : idx + 26 + plen]).digest()[:16] != dig:
            continue
        by_dig[dig] = (seq, parent, payload)
    chain = []
    cur = term
    while cur != b"\x00" * 16:
        seq, parent, payload = by_dig[cur]
        chain.append((seq, payload))
        cur = parent
    chain.reverse()
    assert [s for s, _ in chain] == list(range(len(chain)))
    return b"".join(p for _, p in chain).decode("ascii")


def solve_fragment_pool(spec, obs, raw_files):
    j = obs[0]["json"]
    term = bytes.fromhex(j["terminal"])
    by_fid = defaultdict(lambda: defaultdict(set))
    for p in j["pages"]:
        raw = bytes.fromhex(p) if isinstance(p, str) else bytes(p)
        if len(raw) < 10:
            continue
        if (zlib.crc32(raw[:-4]) & 0xFFFFFFFF) != struct.unpack_from("<I", raw, len(raw) - 4)[0]:
            continue
        fid, fidx, fcnt = struct.unpack_from("<IBB", raw, 0)
        by_fid[fid][fidx].add((fcnt, raw[6:-4]))

    by_dig = {}
    for fid, parts in by_fid.items():
        for cnt in {c for s in parts.values() for c, _ in s}:
            if not all(k in parts for k in range(cnt)):
                continue
            lists = [[b for c, b in parts[k] if c == cnt] for k in range(cnt)]
            for comb in itertools.product(*lists):
                frame = b"".join(comb)
                if len(frame) != 38:
                    continue
                if (zlib.crc32(frame[:34]) & 0xFFFFFFFF) != struct.unpack_from("<I", frame, 34)[0]:
                    continue
                seq = struct.unpack_from("<H", frame, 0)[0]
                parent, payload, dig = frame[2:14], frame[14:22], frame[22:34]
                if hashlib.blake2s(frame[:22], digest_size=12).digest() != dig:
                    continue
                by_dig[dig] = (seq, parent, payload)

    chain = []
    cur = term
    while cur != b"\x00" * 12:
        seq, parent, payload = by_dig[cur]
        chain.append((seq, payload))
        cur = parent
    chain.reverse()
    assert [s for s, _ in chain] == list(range(len(chain)))
    ans = b"".join(p for _, p in chain).decode("ascii")
    if "answer_sha256" in j:
        assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans


def solve_anonymous_erasure_rows(spec, obs, raw_files):
    j = obs[0]["json"]
    p = j["p"]
    lane_x = {lane: x for lane, x in j["lane_calibration"]}
    stripes = defaultdict(list)
    for st, lane, y in j["packets"]:
        stripes[st].append((lane_x[lane], y))
    out = bytearray()
    for st in sorted(stripes):
        pts = stripes[st]
        A = [[pow(x, k, p) for k in range(6)] for x, _ in pts[:6]]
        b = [y for _, y in pts[:6]]
        coeffs = cc_solvers.solve_mod(A, b, p)
        for x, y in pts[6:]:
            assert sum(coeffs[k] * pow(x, k, p) for k in range(6)) % p == y
        out.extend(bytes(coeffs))
    ans = out.decode("ascii")
    if "answer_sha256" in j:
        assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans


def solve_redundant_delta_log(spec, obs, raw_files):
    j = obs[0]["json"]
    by_seq = defaultdict(list)
    for row in j["rows"]:
        seq, key, prev0, stored, crc = row
        by_seq[seq].append((key, prev0, stored, crc))
    out = bytearray()
    for seq in sorted(by_seq):
        reps = by_seq[seq]
        key, prev0, _, crc = reps[0]
        cands = [[val for val, _ in Counter(r[2][pos] for r in reps).most_common()] for pos in range(8)]
        found = None
        for comb in itertools.product(*cands):
            prev = prev0
            pt = bytearray()
            for b in comb:
                p = b ^ prev ^ key
                pt.append(p)
                prev = p
            if (zlib.crc32(pt) & 0xFFFFFFFF) == (crc & 0xFFFFFFFF):
                found = bytes(pt)
                break
        assert found is not None
        out.extend(found)
    ans = out.decode("ascii")
    if "answer_sha256" in j:
        assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans


def solve_affine_transport(spec, obs, raw_files):
    j = json.loads(raw_files["card.json"].decode("utf-8"))
    ct = raw_files["capture.bin"]
    cal, faults, fb0, target_sha = j["calibration"], j["faults"], j["initial_feedback"], j["archive_sha256"]
    for a in range(1, 256, 2):
        b, good = Counter((y - a * x) & 0xFF for x, y in cal).most_common(1)[0]
        if len(cal) - good == faults:
            a_inv = pow(a, -1, 256)
            prev = fb0
            pt = bytearray()
            for c in ct:
                inp = (a_inv * (c - b)) & 0xFF
                pt.append(inp ^ prev)
                prev = c
            if hashlib.sha256(pt).hexdigest() == target_sha:
                return bytes(pt)[256:304].decode("ascii")
    raise RuntimeError("Affine Transport failed")


LOCAL_SOLVERS["Carved Record Trail"] = solve_carved_record_trail
LOCAL_SOLVERS["Fragment Pool"] = solve_fragment_pool
LOCAL_SOLVERS["Anonymous Erasure Rows"] = solve_anonymous_erasure_rows
LOCAL_SOLVERS["Redundant Delta Log"] = solve_redundant_delta_log
LOCAL_SOLVERS["Affine Transport"] = solve_affine_transport


def solve_record(hdr, obs, raw_files):
    name, spec = hdr["record"], hdr["specification"]
    if name in LOCAL_SOLVERS:
        return LOCAL_SOLVERS[name](spec, obs, raw_files)
    if name in cc_solvers.SOLVERS:
        return cc_solvers.SOLVERS[name](spec, obs)
    if name in dah_solver.SOLVERS:
        return dah_solver.SOLVERS[name]({"record": name, "specification": spec, "observations": obs})
    return None


def main():
    dispatch, entries = unpack_stage1_and_stage2()
    print("Dispatch:", dispatch)
    use_cache = "--no-cache" not in sys.argv
    answers = json.load(open(ANS_PATH)) if (use_cache and os.path.exists(ANS_PATH)) else {}

    prev = dispatch
    for seq in range(1, 18):
        key = str(seq)
        dec = decrypt_plr4(entries, seq, prev)
        if isinstance(dec, str):
            print(f"\n========== SEQ {seq} (TERMINAL) ==========")
            print("FLAG:", dec)
            return

        names = [h["record"] for h, _, _ in dec]
        if key in answers:
            print(f"SEQ {seq:02d} [CACHED OK]: {names}")
            prev = answers[key]
            continue

        print(f"SEQ {seq:02d}: {names}", flush=True)
        rec_answers = []
        for hdr, obs, raw_files in dec:
            ans = solve_record(hdr, obs, raw_files)
            assert ans is not None, f"Unimplemented solver: {hdr['record']}"
            rec_answers.append(ans)

        combined = "\n".join(rec_answers)
        decrypt_plr4(entries, seq + 1, combined)
        answers[key] = combined
        prev = combined


if __name__ == "__main__":
    main()
