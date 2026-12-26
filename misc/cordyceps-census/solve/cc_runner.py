import json
import os
import sys
import traceback

from cc_harness import ANS_PATH, SCRATCH, decrypt_record, load_archive, parse_csv_record
from cc_solvers import SOLVERS

def load_answers():
    if os.path.exists(ANS_PATH):
        with open(ANS_PATH) as f:
            return json.load(f)
    return {}

def save_answers(ans):
    with open(ANS_PATH, "w") as f:
        json.dump(ans, f, indent=2)

def inspect_record(seq, raw):
    rows = parse_csv_record(raw)
    print(f"\n================ RECORD {seq} ({len(rows) - 1} puzzles) ================")
    for r in rows[1:]:
        idx, name, spec, obs_str = r
        known = "KNOWN" if name in SOLVERS else "NEW!!"
        print(f"\n--- Rec {seq} Puzzle {idx}: [{known}] {name} ---")
        if name not in SOLVERS:
            print(spec)
            obs = json.loads(obs_str)
            for item in obs:
                print(f"  FILE: {item['name']} keys={list(item.keys())}")
                if "json" in item:
                    j = item["json"]
                    if isinstance(j, dict):
                        summary = {k: (f"list[{len(v)}]" if isinstance(v, list) else (f"dict[{len(v)}]" if isinstance(v, dict) else v)) for k, v in j.items()}
                        print("    summary:", summary)
                        for k, v in j.items():
                            if isinstance(v, list) and len(v) > 0:
                                print(f"    sample {k}[:2]: {str(v[:2])[:300]}")
                            elif isinstance(v, dict) and len(v) > 0:
                                print(f"    sample {k}: {str(list(v.items())[:3])[:300]}")
                    else:
                        print("    json:", str(j)[:300])

def main():
    arch = load_archive()
    total = arch["ctrl"]["count"]
    answers = load_answers()

    prev = arch["dispatch"]
    for seq in range(1, total + 1):
        raw = decrypt_record(arch, seq, prev)
        if seq == total:
            print(f"\n================ TERMINAL RECORD {seq} ================")
            print(raw.decode("utf-8", errors="replace"))
            return

        if str(seq) in answers:
            prev = answers[str(seq)]
            # Quick verify next decrypts
            try:
                _ = decrypt_record(arch, seq + 1, prev)
                print(f"[CACHED OK] Record {seq}")
                continue
            except Exception:
                print(f"[CACHE INVALID] Re-solving Record {seq}")

        rows = parse_csv_record(raw)
        missing = [r[1] for r in rows[1:] if r[1] not in SOLVERS]
        if missing:
            # Save raw record to scratch for inspection
            rec_path = os.path.join(SCRATCH, f"rec_{seq:02d}.csv")
            with open(rec_path, "wb") as f:
                f.write(raw)
            inspect_record(seq, raw)
            print(f"\nStopped at Record {seq}: missing solvers for {missing}")
            sys.exit(0)

        p_answers = []
        for idx, name, spec, obs_str in rows[1:]:
            obs = json.loads(obs_str)
            try:
                ans = SOLVERS[name](spec, obs)
            except Exception as e:
                print(f"\n[ERROR] Record {seq} Puzzle {idx} ({name}) failed: {e}")
                traceback.print_exc()
                rec_path = os.path.join(SCRATCH, f"rec_{seq:02d}.csv")
                with open(rec_path, "wb") as f:
                    f.write(raw)
                sys.exit(1)
            print(f"  Rec {seq:02d}.{idx} [{name}]: {ans[:90]}{'...' if len(ans)>90 else ''}")
            p_answers.append(ans)

        full_ans = "\n".join(p_answers)
        # Verify by decrypting next record!
        try:
            _ = decrypt_record(arch, seq + 1, full_ans)
        except Exception as e:
            print(f"\n[VERIFY FAILED] Record {seq} did not unlock Record {seq + 1}: {e}")
            rec_path = os.path.join(SCRATCH, f"rec_{seq:02d}.csv")
            with open(rec_path, "wb") as f:
                f.write(raw)
            for idx, (r, a) in enumerate(zip(rows[1:], p_answers)):
                print(f"  Puzzle {idx} ({r[1]}): {a}")
            sys.exit(1)

        answers[str(seq)] = full_ans
        save_answers(answers)
        prev = full_ans
        print(f"[VERIFIED] Record {seq:02d} -> unlocked Record {seq + 1:02d}")

if __name__ == "__main__":
    main()
