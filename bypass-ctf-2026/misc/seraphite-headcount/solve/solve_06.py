import itertools
import json
import os
from collections import defaultdict
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_06.json")) as f:
    p6 = json.load(f)

data = p6["evidence"][0]["json"]
items = data["items"]
target_m = data["total_mass"]
target_f = data["total_flux"]
ccounts = data["class_counts"]

by_cls = defaultdict(list)
for it in items:
    by_cls[it["class"]].append(it)

print("Class sizes and counts:", [(c, len(by_cls[c]), ccounts[c]) for c in range(len(ccounts))])

def gen_class_combos(c):
    res = []
    for comb in itertools.combinations(by_cls[c], ccounts[c]):
        m = sum(x["mass"] for x in comb)
        f = sum(x["flux"] for x in comb)
        ids = tuple(x["id"] for x in comb)
        res.append((m, f, ids))
    return res

c_lists = [gen_class_combos(c) for c in range(len(ccounts))]
print("Combo counts per class:", [len(x) for x in c_lists])

# Left: classes 0, 1, 2; Right: classes 3, 4
left_map = defaultdict(list)
for m0, f0, i0 in c_lists[0]:
    for m1, f1, i1 in c_lists[1]:
        m01 = m0 + m1
        f01 = f0 + f1
        for m2, f2, i2 in c_lists[2]:
            left_map[(m01 + m2, f01 + f2)].append(i0 + i1 + i2)

print("Left table size:", len(left_map))
sols = []
for m3, f3, i3 in c_lists[3]:
    for m4, f4, i4 in c_lists[4]:
        need = (target_m - m3 - m4, target_f - f3 - f4)
        if need in left_map:
            for left_ids in left_map[need]:
                sols.append(sorted(left_ids + i3 + i4))

print("Solutions:", len(sols))
assert len(sols) == 1
ans = ",".join(sols[0])
print("Page 6 answer:", ans)
p7_str = decrypt_page(notebook, pages, 7, ans)
with open(os.path.join(PAGES_DIR, "page_07.json"), "w") as f:
    f.write(p7_str)
print("\n=== PAGE 7 ===")
print(p7_str[:4000])
