import base64
import hashlib
import json
import os
import sqlite3
import struct
import sys
import traceback
import zlib

SCRATCH_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH_ROOT)

from cc_solvers import SOLVERS

BAA_DIR = os.path.join(SCRATCH_ROOT, "baa")
EV_DB = os.path.join(BAA_DIR, "evidence.sqlite")
ANS_PATH = os.path.join(BAA_DIR, "answers.json")

def load_evidence():
    conn = sqlite3.connect(EV_DB)
    cur = conn.cursor()
    cfg = json.loads(cur.execute("SELECT value FROM configuration WHERE key='archive-record'").fetchone()[0])

    # Recover dispatch from journal
    jrows = cur.execute("SELECT seq, revision, parent, digest, payload, crc, state FROM journal").fetchall()
    by_dig = {}
    for seq, rev, par, dig, pl, crc, st in jrows:
        if (zlib.crc32(pl) & 0xFFFFFFFF) != (crc & 0xFFFFFFFF):
            continue
        h = hashlib.sha256(struct.pack(">HH", seq, rev) + bytes.fromhex(par) + pl).hexdigest()[:32]
        if h != dig:
            continue
        by_dig[dig] = (seq, rev, par, pl)

    chain = []
    cur_d = cfg["terminal"]
    ZERO = "00" * 16
    while cur_d != ZERO:
        seq, rev, par, pl = by_dig[cur_d]
        chain.append((seq, pl))
        cur_d = par
    chain.reverse()
    assert [s for s, _ in chain] == list(range(len(chain)))
    dispatch = b"".join(pl for _, pl in chain).decode("utf-8")

    # Recover archive ciphertexts
    arows = cur.execute("SELECT sequence, part, total, payload, crc FROM archive").fetchall()
    by_seq = {}
    for seq, part, tot, pl, crc in arows:
        if (zlib.crc32(pl) & 0xFFFFFFFF) != (crc & 0xFFFFFFFF):
            continue
        by_seq.setdefault(seq, {})[part] = (tot, pl)

    records = []
    for seq in range(1, cfg["count"] + 1):
        pm = by_seq[seq]
        tot = pm[0][0]
        assert len(pm) == tot
        records.append(b"".join(pm[p][1] for p in range(tot)))
    return cfg, dispatch, records

def decrypt_rec(cfg, seq, prev_utf8, ct):
    h = hashlib.shake_256()
    h.update(cfg["domain"].encode("ascii"))
    h.update(struct.pack(">I", seq))
    h.update(prev_utf8.encode("utf-8"))
    ks = h.digest(len(ct))
    return zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))

def parse_plr4(raw):
    assert raw[:4] == b"PLR4", f"Bad magic: {raw[:16]!r}"
    pos = 4
    puzzles = []
    while pos < len(raw):
        hlen, fcnt = struct.unpack_from(">II", raw, pos)
        pos += 8
        hdr = json.loads(raw[pos : pos + hlen].decode("utf-8"))
        pos += hlen
        obs = []
        for _ in range(fcnt):
            (nlen, fsz) = struct.unpack_from(">HI", raw, pos)
            pos += 6
            fname = raw[pos : pos + nlen].decode("utf-8")
            pos += nlen
            fbytes = raw[pos : pos + fsz]
            pos += fsz
            if fname.endswith(".json"):
                obs.append({"name": fname, "json": json.loads(fbytes.decode("utf-8"))})
            else:
                obs.append({"name": fname, "base64": base64.b64encode(fbytes).decode("ascii")})
        puzzles.append((hdr, obs))
    assert pos == len(raw)
    return puzzles

def main():
    cfg, dispatch, records = load_evidence()
    print(f"Dispatch: {dispatch!r}, records={len(records)}")

    answers = json.load(open(ANS_PATH)) if os.path.exists(ANS_PATH) else {}
    prev = dispatch
    total = cfg["count"]

    for seq in range(1, total + 1):
        raw = decrypt_rec(cfg, seq, prev, records[seq - 1])
        if seq == total:
            print(f"\n================ TERMINAL RECORD {seq} ================")
            print(raw.decode("utf-8", errors="replace"))
            return

        if str(seq) in answers:
            prev = answers[str(seq)]
            try:
                _ = decrypt_rec(cfg, seq + 1, prev, records[seq])
                print(f"[CACHED OK] Record {seq}")
                continue
            except Exception:
                print(f"[CACHE INVALID] Re-solving Record {seq}")

        puzzles = parse_plr4(raw)
        # Inspect header keys on first encounter
        missing = []
        parsed_p = []
        for idx, (hdr, obs) in enumerate(puzzles):
            name = hdr.get("name") or hdr.get("title") or hdr.get("record")
            spec = hdr.get("specification") or hdr.get("spec") or hdr.get("prompt") or ""
            if name is None:
                print(f"UNKNOWN HDR KEYS in Rec {seq}.{idx}:", hdr)
                sys.exit(1)
            parsed_p.append((idx, name, spec, obs, hdr))
            if name not in SOLVERS:
                missing.append(name)

        if missing:
            print(f"\n================ RECORD {seq} ({len(parsed_p)} puzzles) ================")
            for idx, name, spec, obs, hdr in parsed_p:
                tag = "KNOWN" if name in SOLVERS else "NEW!!"
                print(f"\n--- Rec {seq}.{idx} [{tag}] {name} ---")
                if name not in SOLVERS:
                    print("HDR:", {k: v for k, v in hdr.items() if k not in ("specification", "spec", "prompt")})
                    print(spec)
                    for it in obs:
                        print(f"  FILE: {it['name']} keys={list(it.keys())}")
                        if "json" in it:
                            j = it["json"]
                            if isinstance(j, dict):
                                summ = {k: (f"list[{len(v)}]" if isinstance(v, list) else (f"dict[{len(v)}]" if isinstance(v, dict) else v)) for k, v in j.items()}
                                print("    summary:", summ)
                                for k, v in j.items():
                                    if isinstance(v, list) and v:
                                        print(f"    sample {k}[:2]: {str(v[:2])[:300]}")
                                    elif isinstance(v, dict) and v:
                                        print(f"    sample {k}: {str(list(v.items())[:3])[:300]}")
                            else:
                                print("    json:", str(j)[:300])
            print(f"\nStopped at Record {seq}: missing solvers for {missing}")
            sys.exit(0)

        p_ans = []
        for idx, name, spec, obs, hdr in parsed_p:
            try:
                ans = SOLVERS[name](spec, obs)
            except Exception as e:
                print(f"\n[ERROR] Rec {seq}.{idx} ({name}) failed: {e}")
                traceback.print_exc()
                sys.exit(1)
            print(f"  Rec {seq:02d}.{idx} [{name}]: {ans[:90]}{'...' if len(ans)>90 else ''}")
            p_ans.append(ans)

        full_ans = "\n".join(p_ans)
        try:
            _ = decrypt_rec(cfg, seq + 1, full_ans, records[seq])
        except Exception as e:
            print(f"\n[VERIFY FAILED] Record {seq} did not unlock Record {seq+1}: {e}")
            for idx, (_, name, _, _, _), a in zip(range(len(parsed_p)), parsed_p, p_ans):
                print(f"  Puzzle {idx} ({name}): {a}")
            sys.exit(1)

        answers[str(seq)] = full_ans
        with open(ANS_PATH, "w") as f:
            json.dump(answers, f, indent=2)
        prev = full_ans
        print(f"[VERIFIED] Record {seq:02d} -> unlocked Record {seq + 1:02d}")

if __name__ == "__main__":
    main()
