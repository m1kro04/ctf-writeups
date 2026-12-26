import sqlite3, json, zlib, hashlib, hmac, base64, struct, os
from collections import defaultdict

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Quarantine_Ward_Six.sqlite")
SCRATCH_DIR = os.path.dirname(os.path.abspath(__file__))

def load_notes():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    notes = json.loads(cur.execute("SELECT body FROM sealed_notes").fetchone()[0])
    conn.close()
    return notes

def decrypt_page(page, prev_answer, salt_bytes):
    n = page["number"]
    ct = base64.b64decode(page["body"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt_bytes).digest()
    ks = bytearray()
    counter = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, struct.pack(">HI", n, counter), hashlib.sha256).digest())
        counter += 1
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    pt = zlib.decompress(pt_comp)
    h = hashlib.sha256(pt).hexdigest()
    expected_h = page["sha256"]
    assert h == expected_h, f"sha256 mismatch: {h} != {expected_h}"
    return pt.decode("utf-8")

def inspect_page(pt, next_num):
    print(f"\n================ PAGE {next_num} (len={len(pt)}) ================")
    try:
        p = json.loads(pt)
    except Exception:
        print("RAW TEXT:")
        print(pt)
        return
    if not isinstance(p, dict) or "description" not in p:
        print("JSON:", json.dumps(p, indent=2)[:3000])
        return
    print("Note:", p.get("note"))
    print("Description:\n" + p["description"])
    print("\nEvidence items:")
    for ev in p.get("evidence", []):
        name = ev["name"]
        keys = [k for k in ev.keys() if k != "name"]
        print(f"  - {name}: keys={keys}")
        if "json" in ev:
            j = ev["json"]
            if isinstance(j, dict):
                print("    dict keys:", {k: (type(v).__name__, len(v) if hasattr(v, "__len__") else v) for k, v in j.items()})
                for k, v in j.items():
                    if isinstance(v, list) and v:
                        print(f"    sample {k}[0]:", repr(v[0])[:250])
                    elif isinstance(v, dict):
                        it = list(v.items())[:2]
                        print(f"    sample {k}:", repr(it)[:250])
            elif isinstance(j, list):
                print(f"    list len={len(j)}, sample[0]:", repr(j[0])[:250] if j else None)
        if "text" in ev:
            lines = ev["text"].splitlines()
            print(f"    text lines={len(lines)}, first 5:")
            for ln in lines[:5]:
                print("      ", repr(ln)[:200])
        if "base64" in ev:
            print(f"    base64 len={len(ev['base64'])}")
        for k in keys:
            if k not in ("json", "text", "base64"):
                print(f"    {k}:", repr(ev[k])[:250])

def unlock_next(solved_note_num, answer):
    notes = load_notes()
    salt_bytes = bytes.fromhex(notes["salt"])
    next_num = solved_note_num + 1
    page = notes["pages"][next_num - 1]
    assert page["number"] == next_num
    pt = decrypt_page(page, answer, salt_bytes)
    out_path = os.path.join(SCRATCH_DIR, f"page_{next_num:02d}.txt")
    with open(out_path, "w") as f:
        f.write(pt)
    # Save answer log
    ans_path = os.path.join(SCRATCH_DIR, "answers.jsonl")
    with open(ans_path, "a") as f:
        f.write(json.dumps({"note": solved_note_num, "answer": answer}) + "\n")
    print(f"UNLOCKED PAGE {next_num} -> {out_path}")
    inspect_page(pt, next_num)
    return pt
