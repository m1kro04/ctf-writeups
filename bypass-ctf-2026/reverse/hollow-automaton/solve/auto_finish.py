import os, sys, json
SCRATCH = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch"
sys.path.insert(0, SCRATCH)
import cvm

# Map title -> (solve_file, fn_name, extra_kwargs)
TITLE_MAP = {}
for stage_num in range(1, 48):
    sdir = os.path.join(SCRATCH, "stages", f"stage_{stage_num:02d}")
    sfile = f"solve_{stage_num:02d}.py"
    for r in (0, 1):
        sp = os.path.join(sdir, f"rec_{r}_spec.txt")
        if os.path.exists(sp):
            title = open(sp).readline().strip()
            kwargs = {}
            if stage_num == 43 and r == 1:
                kwargs = {"rot_mode": "bit"}
            TITLE_MAP[title] = (sfile, f"solve_rec{r}", kwargs)

print(f"Indexed {len(TITLE_MAP)} puzzle solvers!")

CACHE = {}
def get_solver(sfile, fn_name):
    key = (sfile, fn_name)
    if key not in CACHE:
        src = open(os.path.join(SCRATCH, sfile)).read()
        idx = src.rfind("\na0 = ")
        if idx == -1:
            idx = src.rfind("\ncvm.submit")
        ns = {}
        exec(src[:idx], ns)
        CACHE[key] = ns[fn_name]
    return CACHE[key]

cur = 49
while cur <= 54:
    recs = cvm.get_stage(cur)
    answers = []
    for ri, (spec, data) in enumerate(recs):
        title = spec.splitlines()[0].strip()
        print(f"\n>>> Solving Stage {cur} Rec {ri}: {title}")
        if title not in TITLE_MAP:
            print(f"UNKNOWN PUZZLE TYPE: {title}")
            sys.exit(1)
        sfile, fn_name, kwargs = TITLE_MAP[title]
        fn = get_solver(sfile, fn_name)
        ans = fn(data, **kwargs)
        answers.append(ans)
    ok = cvm.submit(cur, answers)
    if not ok:
        print(f"STOPPED at Stage {cur} due to submit failure!")
        sys.exit(1)
    cur += 1
