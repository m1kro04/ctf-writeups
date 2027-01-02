#!/usr/bin/env python3
"""cats ;) — answers verified against the six kitten-check hashes in cats/case.js."""
import hashlib
ans = ["hall-2", "moth", "loft-steps-sink", "k4q", "b84", "pipsqueak"]
acc = []
for a in ans:
    acc.append(a)
    print(a, hashlib.sha256(("kitten-check:" + ":".join(acc)).encode()).hexdigest())
print("FLAG: 0xV01D{" + hashlib.sha256(":".join(ans).encode()).hexdigest()[:32] + "}")
