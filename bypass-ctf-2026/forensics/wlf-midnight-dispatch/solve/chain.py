import struct, json, zlib, hashlib, itertools, os
from collections import defaultdict

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wlf_md")
ARCHIVE = os.path.join(SCRATCH, 'archive.bin')

def load_all():
    with open(ARCHIVE, 'rb') as f:
        f.read(24)
        by_key = defaultdict(list)
        while True:
            hdr = f.read(16)
            if len(hdr) < 16:
                break
            ts_sec, ts_usec, incl_len, orig_len = struct.unpack('<IIII', hdr)
            data = f.read(incl_len)
            ip = data[14:]
            ihl = (ip[0] & 0x0f) * 4
            tot_len, ip_id, frag_off = struct.unpack('>HHH', ip[2:8])
            proto = ip[9]
            src = '.'.join(map(str, ip[12:16]))
            dst = '.'.join(map(str, ip[16:20]))
            off = (frag_off & 0x1fff) * 8
            by_key[(src, dst, proto, ip_id)].append((off, ip[ihl:tot_len]))

    dgrams = {}
    for k, frags in sorted(by_key.items(), key=lambda x: x[0][3]):
        buf = bytearray()
        for off, pay in sorted(frags):
            if off + len(pay) > len(buf):
                buf.extend(b'\x00' * (off + len(pay) - len(buf)))
            buf[off:off+len(pay)] = pay
        sport, dport, ulen, ucksum = struct.unpack('>HHHH', buf[:8])
        dgrams[k[3]] = bytes(buf[8:ulen])

    ldc3 = json.loads(dgrams[1][4:].decode())
    ldp3_parts = defaultdict(list)
    lda3_parts = defaultdict(dict)
    for ip_id, p in sorted(dgrams.items()):
        if p.startswith(b'LDP3') or p.startswith(b'LDA3'):
            magic = p[:4]
            seq, part, total, blen = struct.unpack('>HHHH', p[4:12])
            body = p[12:12+blen]
            crc = struct.unpack('>I', p[12+blen:16+blen])[0]
            if (zlib.crc32(p[:12+blen]) & 0xffffffff) != crc:
                continue
            if magic == b'LDP3':
                ldp3_parts[part].append(body)
            else:
                lda3_parts[seq][part] = body

    anchor = None
    for combo in itertools.product(*(ldp3_parts[i] for i in range(6))):
        blob = b''.join(combo)
        if hashlib.sha256(blob).hexdigest() == ldc3['anchor_sha256']:
            anchor = zlib.decompress(blob).decode('utf-8')
            break

    cts = {}
    for seq in range(1, 19):
        cts[seq] = b''.join(lda3_parts[seq][i] for i in range(len(lda3_parts[seq])))
    return ldc3, anchor, cts

def unlock(cts, seq, prev_str, save=True):
    ct = cts[seq]
    key = hashlib.shake_256(b'SR' + struct.pack('>I', seq) + prev_str.encode('utf-8')).digest(len(ct))
    z = bytes(a ^ b for a, b in zip(ct, key))
    raw = zlib.decompress(z)
    if seq == 18:
        flag = raw.decode('utf-8')
        print(f'=== STAGE 18 TERMINAL FLAG ===\n{flag}')
        return flag
    assert raw[:4] == b'LNP3', f'Bad magic: {raw[:4]}'
    pos = 4
    recs = []
    while pos < len(raw):
        rlen = struct.unpack('<I', raw[pos:pos+4])[0]
        pos += 4
        recs.append(json.loads(raw[pos:pos+rlen].decode('utf-8')))
        pos += rlen
    if save:
        with open(os.path.join(SCRATCH, f'stage_{seq:02d}.json'), 'w') as f:
            json.dump(recs, f, indent=2)
    return recs

def show_stage(seq, recs):
    print(f'\n================ STAGE {seq} ({len(recs)} records) ================')
    for i, r in enumerate(recs):
        print(f'--- [{i}] {r["record"]} ---')
        print(r['specification'])
        obs_info = []
        for o in r.get('observations', []):
            k = [x for x in o.keys() if x != 'name']
            obs_info.append(f'{o["name"]} ({k})')
        print('Observations:', ', '.join(obs_info))
