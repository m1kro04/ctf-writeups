import json, hashlib, hmac, base64, zlib, struct, os

SCRATCH = os.path.dirname(os.path.abspath(__file__))
LEDGER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Marlenes_Ledger.json")
ANS_PATH = os.path.join(SCRATCH, 'answers.json')

with open(LEDGER_PATH) as f:
    LEDGER = json.load(f)

SALT = bytes.fromhex(LEDGER['notebook']['salt'])
PAGES = {p['number']: p for p in LEDGER['notebook']['pages']}

def load_answers():
    if os.path.exists(ANS_PATH):
        with open(ANS_PATH) as f:
            return json.load(f)
    return {
        '0': 'f7ddea4dabbab952353ab272d44057c3f9c67275041c56f4ec23fd01524f3cc2',
        '1': 'J52ZABIUTI4SH3SRSNDIXLZW6APPWUL45NX2LINI52TDRJ3D4V6S4SOXDSAPGZMAGDFUH3VBY4QXV4|K05,K10,K18,K23,K25,K26,K27,K30,K35',
    }

def save_answer_and_unlock(page_num, ans):
    answers = load_answers()
    answers[str(page_num)] = ans
    nxt = page_num + 1
    pt = decrypt_page(ans, nxt)
    with open(ANS_PATH, 'w') as f:
        json.dump(answers, f, indent=2)
    with open(os.path.join(SCRATCH, f'page{nxt}.json'), 'w') as f:
        f.write(pt)
    return pt

def decrypt_page(prev_ans, num):
    page = PAGES[num]
    key = hashlib.sha256(prev_ans.encode('utf-8') + SALT).digest()
    ct = base64.b64decode(page['body'])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, struct.pack('>HI', num, ctr), hashlib.sha256).digest())
        ctr += 1
    raw = bytes(a ^ b for a, b in zip(ct, ks))
    pt = zlib.decompress(raw)
    h = hashlib.sha256(pt).hexdigest()
    assert h == page['sha256'], f'Page {num} sha256 mismatch: {h} != {page["sha256"]}'
    return pt.decode('utf-8')
