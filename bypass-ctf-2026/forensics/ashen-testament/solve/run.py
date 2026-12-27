import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness
import solvers

def main():
    ans = harness.load_answers()
    # Find next stage to solve
    cur = max(int(k) for k in ans.keys()) + 1
    while cur <= 55:
        if cur == 55:
            flag = harness.load_stage(55)
            print("========================================")
            print("FINAL FLAG:", flag)
            print("========================================")
            return
        recs = harness.load_stage(cur)
        unknown = [r["record"] for r in recs if r["record"] not in solvers.SOLVERS]
        if unknown:
            print(f"\n>>> STOPPED at Stage {cur}. Unknown records: {unknown}")
            harness.inspect_stage(cur)
            return
        print(f"\n>>> Auto-solving Stage {cur}: {[r['record'] for r in recs]}")
        stage_answers = []
        for i, r in enumerate(recs):
            fn = solvers.SOLVERS[r["record"]]
            a = fn(r)
            print(f"  Record {i} ({r['record']}): {a[:100]}{'...' if len(a)>100 else ''}")
            stage_answers.append(a)
        res = harness.verify_and_save(cur, stage_answers)
        if res is None:
            print(f"!!! Verification failed at Stage {cur}! Stopping.")
            harness.inspect_stage(cur)
            return
        cur += 1

if __name__ == "__main__":
    main()
