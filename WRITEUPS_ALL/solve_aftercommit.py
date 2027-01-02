#!/usr/bin/env python3
"""After the Last Commit — replay detached WAL commit by commit."""
import hashlib, os, shutil, sqlite3, struct
DB, WAL = "aftercommit/dispatch.sqlite", "aftercommit/journal.bin"
wal = open(WAL, "rb").read()
ps = struct.unpack(">I", wal[8:12])[0]
frames, off = [], 32
while off + 24 <= len(wal):
    pg, dbsize = struct.unpack(">II", wal[off:off+8]); frames.append(dbsize); off += 24 + ps
def state_at(nframes):
    shutil.copy(DB, "/tmp/ac2.db"); open("/tmp/ac2.db-wal", "wb").write(wal[:32 + nframes*(24+ps)])
    con = sqlite3.connect("file:/tmp/ac2.db?mode=ro", uri=True)
    ev = [r[0] for r in con.execute("select name from events")]
    rows = con.execute("select dispatch_id,status,code from dispatch order by dispatch_id").fetchall()
    con.close()
    for f in ("/tmp/ac2.db", "/tmp/ac2.db-wal"):
        try: os.remove(f)
        except OSError: pass
    return ev, rows
prev = None
for k, sz in enumerate(frames, 1):
    if sz == 0: continue
    ev, rows = state_at(k)
    if "PURGE" in ev:
        _, rows = state_at(prev)
        ans = ":".join(r[2] for r in rows if r[1] == "authorized")
        print("answer:", ans); print("flag: 0xV01D{" + hashlib.sha256(ans.encode()).hexdigest()[:32] + "}"); break
    prev = k
