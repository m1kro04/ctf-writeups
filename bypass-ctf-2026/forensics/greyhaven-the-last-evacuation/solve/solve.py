#!/usr/bin/env python3
import csv
import email
import glob
import hashlib
import itertools
import json
import os
import sqlite3
import struct
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "greyhaven")

def parse_utc(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")

def parse_local(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")

# --- Load 01 ---
with open(os.path.join(BASE, "Evidence_01_Incident_and_Dispatch/dispatch_register.csv"), newline="") as f:
    dispatches = list(csv.DictReader(f))

# --- Load 02 ---
with open(os.path.join(BASE, "Evidence_02_Access_Control/badge_directory.csv"), newline="") as f:
    badges = {r["badge"]: r for r in csv.DictReader(f)}
with open(os.path.join(BASE, "Evidence_02_Access_Control/reader_events.csv"), newline="") as f:
    reader_events = list(csv.DictReader(f))

# --- Load 03 ---
with open(os.path.join(BASE, "Evidence_03_Workstation_Journal/clock_calibration.csv"), newline="") as f:
    clocks = {r["workstation"]: r for r in csv.DictReader(f)}
with open(os.path.join(BASE, "Evidence_03_Workstation_Journal/workstation_events.jsonl")) as f:
    ws_events = [json.loads(line) for line in f if line.strip()]

# --- Load 04 ---
mails = []
for path in sorted(glob.glob(os.path.join(BASE, "Evidence_04_Relay_Mail/mail/*.eml"))):
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f)
    mid = (msg["Message-ID"] or "").strip()
    bare_mid = mid.strip("<>")
    body = msg.get_payload(decode=True).decode("utf-8", errors="replace")
    mails.append({
        "file": os.path.basename(path),
        "run_id": (msg["X-Relay-Run"] or "").strip(),
        "status": (msg["X-Relay-Status"] or "").strip(),
        "message_id": mid,
        "bare_mid": bare_mid,
        "date": msg["Date"],
        "subject": msg["Subject"],
        "body": body.strip(),
    })

# --- Load 05 ---
conn5 = sqlite3.connect(os.path.join(BASE, "Evidence_05_Browser_Profile/RelayBrowser.sqlite"))
conn5.row_factory = sqlite3.Row
browser_rows = [dict(r) for r in conn5.execute("""
    SELECT v.visit_id, v.source_message, v.url, v.visit_utc, v.http_status,
           d.download_guid, d.state, d.station, d.filename, d.end_utc
    FROM visits v
    LEFT JOIN downloads d ON v.visit_id = d.visit_id
""")]
conn5.close()

# --- Load 06 ---
scans = []
for path in sorted(glob.glob(os.path.join(BASE, "Evidence_06_Scanner_Imaging/scans/*.png"))):
    with open(path, "rb") as f:
        data = f.read()
    pos = 8
    texts = {}
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos+4])[0]
        ctype = data[pos+4:pos+8]
        cdata = data[pos+8:pos+8+length]
        if ctype == b"tEXt":
            k, v = cdata.split(b"\x00", 1)
            texts[k.decode()] = v.decode()
        pos += 12 + length
    texts["file"] = os.path.basename(path)
    scans.append(texts)

# --- Load 07 ---
pcap_records = []
with open(os.path.join(BASE, "Evidence_07_Relay_Telemetry/relay_link.pcap"), "rb") as f:
    pcap = f.read()
pos = 24
idx = 0
while pos < len(pcap):
    ts_sec, ts_usec, incl_len, orig_len = struct.unpack("<IIII", pcap[pos:pos+16])
    pkt = pcap[pos+16:pos+16+incl_len]
    pos += 16 + incl_len
    idx += 1
    ihl = (pkt[14] & 0x0f) * 4
    src_ip = ".".join(str(b) for b in pkt[14+12:14+16])
    dst_ip = ".".join(str(b) for b in pkt[14+16:14+20])
    udp_off = 14 + ihl
    sport, dport, ulen, _ = struct.unpack(">HHHH", pkt[udp_off:udp_off+8])
    payload = pkt[udp_off+8:udp_off+ulen]
    rec = json.loads(payload.decode("utf-8"))
    rec["_pkt_idx"] = idx
    rec["_src_ip"] = src_ip
    rec["_dst_ip"] = dst_ip
    rec["_sport"] = sport
    rec["_dport"] = dport
    rec["_ts"] = datetime.utcfromtimestamp(ts_sec).strftime("%Y-%m-%dT%H:%M:%SZ")
    pcap_records.append(rec)

# --- Load 08 (FAT12) ---
with open(os.path.join(BASE, "Evidence_08_Field_Recorder/field_recorder.img"), "rb") as f:
    img = f.read()
bps, spc, res, nfats, root_ent, tot, media, spf = struct.unpack("<HBHBHHBH", img[11:24])
fat = img[res*bps : (res+spf)*bps]
root_off = (res + nfats * spf) * bps
root_secs = (root_ent * 32 + bps - 1) // bps
data_off = root_off + root_secs * bps

def next_clus(c):
    off = (c * 3) // 2
    val = struct.unpack("<H", fat[off:off+2])[0]
    return (val & 0x0FFF) if (c % 2 == 0) else ((val >> 4) & 0x0FFF)

def read_fat_file(start_c, sz):
    out = bytearray()
    c = start_c
    while 2 <= c < 0xFF8:
        off = data_off + (c - 2) * spc * bps
        out.extend(img[off : off + spc * bps])
        c = next_clus(c)
    return bytes(out[:sz])

recorder_files = []
deleted_count = 0
root_bytes = img[root_off : root_off + root_secs * bps]
for i in range(0, len(root_bytes), 32):
    ent = root_bytes[i:i+32]
    if ent[0] == 0x00:
        break
    if ent[0] == 0xE5:
        deleted_count += 1
        continue
    attr = ent[11]
    if attr == 0x0F or (attr & 0x08) or (attr & 0x10):
        continue
    name8 = ent[0:8].decode("ascii", errors="replace").strip()
    ext3 = ent[8:11].decode("ascii", errors="replace").strip()
    fname = f"{name8}.{ext3}" if ext3 else name8
    wrt_time, wrt_date, start_c, sz = struct.unpack("<HHHI", ent[22:32])
    yr = 1980 + ((wrt_date >> 9) & 0x7F)
    mo = (wrt_date >> 5) & 0x0F
    dy = wrt_date & 0x1F
    hr = (wrt_time >> 11) & 0x1F
    mn = (wrt_time >> 5) & 0x3F
    sc = (wrt_time & 0x1F) * 2
    fat_ts = f"{yr:04d}-{mo:02d}-{dy:02d}T{hr:02d}:{mn:02d}:{sc:02d}Z"
    raw = read_fat_file(start_c, sz)
    rec = json.loads(raw.decode("utf-8"))
    rec["_fname"] = fname
    rec["_fat_ts"] = fat_ts
    recorder_files.append(rec)

print(f"FAT12 loaded: {len(recorder_files)} active files, {deleted_count} deleted entries")

# --- Load 09 ---
conn9 = sqlite3.connect(os.path.join(BASE, "Evidence_09_Archive_Audit/archive_audit.sqlite"))
conn9.row_factory = sqlite3.Row
archive_txs = [dict(r) for r in conn9.execute("SELECT * FROM transactions")]
conn9.close()

# --- Load 10 ---
frag_catalog = defaultdict(lambda: defaultdict(list))
with open(os.path.join(BASE, "Evidence_10_Recovery_Fragments/recovery_catalog.csv"), newline="") as f:
    for r in csv.DictReader(f):
        frag_catalog[(r["bundle_id"], int(r["revision"]))][int(r["fragment_index"])].append(r)

# --- Load 11 ---
conn11 = sqlite3.connect(os.path.join(BASE, "Evidence_11_Backup_Catalogue/immutable_catalog.sqlite"))
conn11.row_factory = sqlite3.Row
snapshots = [dict(r) for r in conn11.execute("SELECT * FROM snapshots")]
conn11.close()

# --- Load 12 ---
zf12 = zipfile.ZipFile(os.path.join(BASE, "Evidence_12_Sealed_Records/sealed_registers.zip"))

# --- Load 13 ---
with open(os.path.join(BASE, "Evidence_13_Closure_Attestations/closure_review.csv"), newline="") as f:
    closures = list(csv.DictReader(f))

# Helper to trace a dispatch completely
def trace_dispatch(d, verbose=True):
    did = d["dispatch_id"]
    if verbose:
        print("\n" + "="*80)
        print(f"DISPATCH: {did} | issued={d['issued_utc']} gate={d['gate']} class={d['packet_class']} seal={d['seal']} state={d['state']} desk={d['desk']}")
    
    # 02 Access Control
    revs = [r for r in reader_events if r["dispatch_id"] == did]
    valid_sessions = []
    for r in revs:
        b = badges.get(r["badge"])
        ev_t = parse_utc(r["event_utc"])
        b_ok = bool(b and b["state"] == "ACTIVE" and parse_utc(b["valid_from_utc"]) <= ev_t <= parse_utc(b["valid_until_utc"]))
        ok = (r["decision"] == "GRANTED" and r["presence"] == "VERIFIED" and b_ok and r["seal"] == d["seal"])
        if verbose:
            print(f"  [02] session={r['session_id']} ws={r['workstation']} badge={r['badge']} dec={r['decision']} pres={r['presence']} b_ok={b_ok} t={r['event_utc']} -> {'VALID' if ok else 'reject'}")
        if ok:
            valid_sessions.append(r)
    if not valid_sessions:
        if verbose: print("  -> STOP at 02: no valid session")
        return []

    results = []
    for s in valid_sessions:
        sid = s["session_id"]
        ws = s["workstation"]
        login_t = parse_utc(s["event_utc"])
        clk = clocks[ws]
        off = int(clk["offset_seconds"])
        
        # 03 Workstation Journal
        wevs = [w for w in ws_events if w["dispatch_id"] == did and w["session_id"] == sid and w["workstation"] == ws]
        valid_runs = []
        for w in wevs:
            utc_t = parse_local(w["local_timestamp"]) - timedelta(seconds=off)
            dt = (utc_t - login_t).total_seconds()
            ok = (w["event_type"] == "EXPORT_COMMIT" and 0 <= dt <= 120)
            if verbose:
                print(f"  [03] run={w['run_id']} type={w['event_type']} local={w['local_timestamp']} off={off}({clk['quality']}) utc={utc_t.strftime('%Y-%m-%dT%H:%M:%SZ')} dt={dt:+.0f}s -> {'VALID' if ok else 'reject'}")
            if ok:
                valid_runs.append((w, utc_t))
        if not valid_runs:
            if verbose: print("  -> STOP at 03: no valid commit run")
            continue

        for w, commit_utc in valid_runs:
            run_id = w["run_id"]
            # 04 Mail
            ms = [m for m in mails if m["run_id"] == run_id]
            accepted_mails = []
            for m in ms:
                ok = (m["status"] == "ACCEPTED")
                if verbose:
                    print(f"  [04] mail={m['file']} status={m['status']} mid={m['bare_mid']} date={m['date']} -> {'VALID' if ok else 'reject'}")
                if ok:
                    accepted_mails.append(m)
            if not accepted_mails:
                if verbose: print("  -> STOP at 04: no ACCEPTED mail")
                continue

            for m in accepted_mails:
                # 05 Browser
                brows = [b for b in browser_rows if b["source_message"] == m["bare_mid"]]
                valid_dls = []
                for b in brows:
                    ok = (b["http_status"] == 200 and b["state"] == "COMPLETE")
                    if verbose:
                        print(f"  [05] visit={b['visit_id']} http={b['http_status']} dl={b['download_guid']} state={b['state']} station={b['station']} file={b['filename']} -> {'VALID' if ok else 'reject'}")
                    if ok:
                        valid_dls.append(b)
                if not valid_dls:
                    if verbose: print("  -> STOP at 05: no COMPLETE HTTP 200 download")
                    continue

                for b in valid_dls:
                    # 06 Scanner
                    sc_matches = [sc for sc in scans if sc.get("DownloadGUID") == b["download_guid"] and sc.get("Station") == b["station"]]
                    valid_scans = []
                    for sc in sc_matches:
                        ok = (sc.get("CaptureState") == "FINAL")
                        if verbose:
                            print(f"  [06] scan={sc['file']} state={sc.get('CaptureState')} cap={sc.get('CaptureID')} st={sc.get('Station')} acq={sc.get('AcquiredUTC')} -> {'VALID' if ok else 'reject'}")
                        if ok:
                            valid_scans.append(sc)
                    if not valid_scans:
                        if verbose: print("  -> STOP at 06: no FINAL scan")
                        continue

                    for sc in valid_scans:
                        cap_id = sc["CaptureID"]
                        station = sc["Station"]
                        # 07 PCAP
                        pkts = [p for p in pcap_records if p.get("capture_id") == cap_id and p.get("station") == station]
                        acks = []
                        for p in pkts:
                            ok = (p["event"] == "ACK" and p["_src_ip"] == "192.0.2.30" and p["_dst_ip"] == "192.0.2.10")
                            if verbose:
                                print(f"  [07] pkt#{p['_pkt_idx']} {p['_src_ip']}->{p['_dst_ip']} ev={p['event']} ack={p['ack_id']} vol={p['volume']} tag={p['record_tag']} ts={p['_ts']} -> {'VALID' if ok else 'reject'}")
                            if ok:
                                acks.append(p)
                        if not acks:
                            if verbose: print("  -> STOP at 07: no ACK packet")
                            continue

                        for ack in acks:
                            ack_id = ack["ack_id"]
                            vol = ack["volume"]
                            tag = ack["record_tag"]
                            # 08 Field Recorder
                            recs = [rf for rf in recorder_files if rf["volume"] == vol and rf["record_tag"] == tag and rf["capture_id"] == cap_id]
                            if verbose:
                                for rf in recs:
                                    print(f"  [08] file={rf['_fname']} fat_ts={rf['_fat_ts']} rec={rf['record_id']} jr={rf['journal_ref']} rec_utc={rf['recorded_utc']} state={rf['state']}")
                            if not recs:
                                if verbose: print("  -> STOP at 08: no recorder entry")
                                continue

                            for rf in recs:
                                # 09 Archive Audit
                                txs = [t for t in archive_txs if t["journal_ref"] == rf["journal_ref"] and t["record_id"] == rf["record_id"]]
                                committed_txs = []
                                for t in txs:
                                    ok = (t["state"] == "COMMITTED")
                                    if verbose:
                                        print(f"  [09] tx={t['transaction_id']} state={t['state']} bnd={t['bundle_id']} rev={t['revision']} sha={t['document_sha256']} utc={t['utc']} -> {'VALID' if ok else 'reject'}")
                                    if ok:
                                        committed_txs.append(t)
                                if not committed_txs:
                                    if verbose: print("  -> STOP at 09: no COMMITTED archive transaction")
                                    continue

                                for tx in committed_txs:
                                    # 10 Recovery Fragments
                                    key = (tx["bundle_id"], tx["revision"])
                                    idx_map = frag_catalog.get(key, {})
                                    indices = sorted(idx_map.keys())
                                    if verbose:
                                        print(f"  [10] bundle={key} indices={indices} counts={[len(idx_map[i]) for i in indices]}")
                                    if not indices:
                                        if verbose: print("  -> STOP at 10: no fragments")
                                        continue
                                    lists = []
                                    for idx_num in indices:
                                        cands = []
                                        for row in idx_map[idx_num]:
                                            fpath = os.path.join(BASE, "Evidence_10_Recovery_Fragments/fragments", row["filename"])
                                            with open(fpath, "rb") as ff:
                                                cands.append((row["filename"], ff.read()))
                                        lists.append(cands)
                                    reconstructed = []
                                    for combo in itertools.product(*lists):
                                        blob = b"".join(x[1] for x in combo)
                                        h = hashlib.sha256(blob).hexdigest()
                                        if h == tx["document_sha256"]:
                                            reconstructed.append(([x[0] for x in combo], blob))
                                    if not reconstructed:
                                        if verbose: print("  -> STOP at 10: no fragment combo matches SHA-256")
                                        continue

                                    for fnames, blob in reconstructed:
                                        text = blob.decode("utf-8", errors="replace")
                                        if verbose:
                                            print(f"  [10] MATCHED files={fnames}")
                                            print("  [10] Reconstructed doc:\n" + "\n".join("       " + ln for ln in text.splitlines()))
                                        # parse archive_key and revision
                                        ak = None
                                        doc_rev = None
                                        try:
                                            doc_obj = json.loads(text)
                                            ak = doc_obj.get("archive_key")
                                            doc_rev = doc_obj.get("revision")
                                        except Exception:
                                            for ln in text.splitlines():
                                                if "archive_key" in ln.lower() or "AK-" in ln:
                                                    parts = ln.split(":")
                                                    if len(parts) >= 2 and "AK-" in parts[1]:
                                                        ak = parts[1].strip()
                                                if ln.lower().startswith("revision"):
                                                    doc_rev = int(ln.split(":")[1].strip())
                                        if doc_rev is None:
                                            doc_rev = tx["revision"]

                                        # 11 Backup Catalogue
                                        snaps = [sn for sn in snapshots if sn["archive_key"] == ak and sn["revision"] == doc_rev]
                                        blackout = parse_utc("2034-09-17T20:00:00Z")
                                        elig = []
                                        for sn in sorted(snaps, key=lambda x: x["created_utc"]):
                                            t_sn = parse_utc(sn["created_utc"])
                                            ok = (sn["state"] == "VERIFIED" and t_sn <= blackout)
                                            if verbose:
                                                print(f"  [11] snap={sn['snapshot_id']} state={sn['state']} created={sn['created_utc']} member={sn['member_name']} sha={sn['member_sha256'][:16]}... -> {'ELIGIBLE' if ok else 'reject'}")
                                            if ok:
                                                elig.append(sn)
                                        if not elig:
                                            if verbose: print("  -> STOP at 11: no eligible snapshot")
                                            continue
                                        chosen_snap = elig[-1]
                                        if verbose:
                                            print(f"  [11] CHOSEN LATEST VERIFIED<=blackout: {chosen_snap['snapshot_id']} -> {chosen_snap['member_name']}")

                                        # 12 Sealed Records
                                        mbytes = zf12.read(chosen_snap["member_name"])
                                        msha = hashlib.sha256(mbytes).hexdigest()
                                        sha_match = (msha == chosen_snap["member_sha256"])
                                        mjson = json.loads(mbytes.decode("utf-8"))
                                        if verbose:
                                            print(f"  [12] zip_member={chosen_snap['member_name']} sha_match={sha_match} content={mjson}")
                                        if not sha_match:
                                            if verbose: print("  -> STOP at 12: sha256 mismatch")
                                            continue

                                        # 13 Closure Attestations
                                        man_id = mjson["manifest_id"]
                                        crews = [c for c in closures if c["manifest_id"] == man_id and c["member_sha256"] == msha]
                                        by_cid = defaultdict(list)
                                        for c in crews:
                                            by_cid[c["closure_id"]].append(c)
                                            if verbose:
                                                print(f"  [13] closure={c['closure_id']} role={c['reviewer_role']} dec={c['decision']} utc={c['record_utc']}")
                                        if not crews and verbose:
                                            # also check if manifest_id exists with different sha
                                            alt = [c for c in closures if c["manifest_id"] == man_id]
                                            print(f"  [13] NO exact hash closure rows! (rows with same manifest_id: {alt})")
                                        for cl_id, rows in by_cid.items():
                                            roles_acc = {r["reviewer_role"] for r in rows if r["decision"] == "ACCEPTED"}
                                            roles_non = {r["reviewer_role"] for r in rows if r["decision"] != "ACCEPTED"}
                                            if "MEDICAL_REVIEW" in roles_acc and "GATE_REVIEW" in roles_acc and not roles_non:
                                                if verbose:
                                                    print(f"  >>> COMPLETE ACCEPTED CHAIN! <<<")
                                                    print(f"      FLAG: BYPASS_CTF{{{run_id}_{ack_id}_{ak}_{cl_id}}}")
                                                results.append((did, run_id, ack_id, ak, cl_id, d, mjson))
    return results

print("### TRACING ALL 5 DISPATCHES IN TIME WINDOW 19:28:55-19:29:20 ###")
t_start = parse_utc("2034-09-17T19:28:55Z")
t_end = parse_utc("2034-09-17T19:29:20Z")
window_dispatches = [d for d in dispatches if t_start <= parse_utc(d["issued_utc"]) <= t_end]
for d in window_dispatches:
    trace_dispatch(d, verbose=True)

print("\n" + "#"*80)
print("### SCANNING ALL 49 DISPATCHES FOR ANY COMPLETE ACCEPTED CHAINS ###")
all_chains = []
for d in dispatches:
    res = trace_dispatch(d, verbose=False)
    for item in res:
        all_chains.append(item)
print(f"Total complete chains across ALL 49 dispatches: {len(all_chains)}")
for did, run_id, ack_id, ak, cl_id, d, mjson in all_chains:
    in_scope = (d["gate"] == "WEST" and d["packet_class"] == "EVACUATION" and d["seal"].endswith("7C2F") and d["state"] == "ISSUED" and t_start <= parse_utc(d["issued_utc"]) <= t_end)
    print(f"  dispatch={did} in_scope={in_scope} gate={d['gate']} class={d['packet_class']} seal={d['seal']} issued={d['issued_utc']} state={d['state']} -> BYPASS_CTF{{{run_id}_{ack_id}_{ak}_{cl_id}}}")
