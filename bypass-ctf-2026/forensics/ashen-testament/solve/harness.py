import hashlib
import json
import os
import struct
import zlib

IMG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Ashen_Testament.img")
SCRATCH_DIR = os.path.dirname(os.path.abspath(__file__))
ANSWERS_PATH = os.path.join(SCRATCH_DIR, "answers.json")

_STREAMS_CACHE = None

def crc_ok(s, off):
    return struct.unpack(">I", s[off:off+4])[0] == (zlib.crc32(s[:off]) & 0xffffffff)

def load_streams():
    global _STREAMS_CACHE
    if _STREAMS_CACHE is not None:
        return _STREAMS_CACHE
    with open(IMG_PATH, "rb") as f:
        data = f.read()
    streams = {}
    for i in range(1341, len(data) // 512):
        s = data[i*512:(i+1)*512]
        if s[:4] != b"PLX4":
            continue
        seq, part, parts, sz = struct.unpack(">HHHH", s[4:12])
        if 12 + sz + 4 <= 512 and crc_ok(s, 12 + sz):
            streams.setdefault(seq, {})[part] = s[12:12+sz]
    _STREAMS_CACHE = {
        seq: b"".join(parts[p] for p in range(len(parts)))
        for seq, parts in streams.items()
    }
    return _STREAMS_CACHE

def load_answers():
    if os.path.exists(ANSWERS_PATH):
        with open(ANSWERS_PATH, "r") as f:
            return json.load(f)
    ans = {"0": "DISPATCH-84FB9CCE9CC18DAB6F7C19E1EE1869C4F111ABEA6723CC54"}
    save_answers(ans)
    return ans

def save_answers(ans):
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    with open(ANSWERS_PATH, "w") as f:
        json.dump(ans, f, indent=2)

def decrypt_stage_raw(seq, prev_str):
    raw = load_streams()[seq]
    ks = hashlib.shake_256(b"AT" + struct.pack(">I", seq) + prev_str.encode("utf-8")).digest(len(raw))
    dec_z = bytes(a ^ b for a, b in zip(raw, ks))
    return zlib.decompress(dec_z)

def parse_plr4(buf):
    assert buf[:4] == b"PLR4", f"Bad magic: {buf[:4]!r}"
    pos = 4
    records = []
    while pos < len(buf):
        hdr_len, file_cnt = struct.unpack(">II", buf[pos:pos+8])
        pos += 8
        hdr = json.loads(buf[pos:pos+hdr_len].decode("utf-8"))
        pos += hdr_len
        files = {}
        for _ in range(file_cnt):
            nlen = struct.unpack(">H", buf[pos:pos+2])[0]
            pos += 2
            fsz = struct.unpack(">I", buf[pos:pos+4])[0]
            pos += 4
            fname = buf[pos:pos+nlen].decode("utf-8")
            pos += nlen
            fdata = buf[pos:pos+fsz]
            pos += fsz
            files[fname] = fdata
        records.append({
            "record": hdr["record"],
            "specification": hdr["specification"],
            "header": hdr,
            "files": files,
        })
    return records

def load_stage(seq):
    ans = load_answers()
    prev = ans[str(seq - 1)]
    buf = decrypt_stage_raw(seq, prev)
    if seq == 55:
        return buf.decode("utf-8")
    return parse_plr4(buf)

def verify_and_save(seq, answers_list):
    joined = "\n".join(answers_list)
    nxt = seq + 1
    try:
        buf = decrypt_stage_raw(nxt, joined)
    except Exception as e:
        print(f"[FAIL] Stage {seq} -> {nxt} failed decryption/inflate: {e}")
        return None
    if nxt < 55:
        if buf[:4] != b"PLR4":
            print(f"[FAIL] Stage {seq} -> {nxt} inflated but bad magic: {buf[:16]!r}")
            return None
        recs = parse_plr4(buf)
    else:
        recs = buf.decode("utf-8")
    ans = load_answers()
    ans[str(seq)] = joined
    save_answers(ans)
    print(f"[OK] Stage {seq} VERIFIED! Unlocked Stage {nxt}.")
    return recs

def inspect_stage(seq, dump_small=True):
    recs = load_stage(seq)
    if seq == 55:
        print(f"=== STAGE 55 (FLAG) ===\n{recs}")
        return recs
    print(f"================ STAGE {seq} ({len(recs)} records) ================")
    for i, r in enumerate(recs):
        print(f"\n--- Stage {seq} Record {i}: {r['record']} ---")
        print(r["specification"])
        fnames = sorted(r["files"].keys())
        print(f"Files ({len(fnames)}): {fnames[:15]}{' ...' if len(fnames)>15 else ''}")
        if dump_small:
            for fn in fnames:
                fd = r["files"][fn]
                if len(fd) <= 2000 and any(fn.endswith(ext) for ext in (".json", ".txt", ".csv", ".md", ".yaml", ".yml", ".ini", ".cfg", ".xml", ".sql")):
                    print(f"  [{fn} ({len(fd)}B)]: {fd.decode('utf-8', errors='replace')}")
    return recs
