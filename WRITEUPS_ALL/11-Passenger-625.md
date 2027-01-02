# 11 — Passenger 625 (5 bosqich, sealed vault)

| | |
|---|---|
| Fayl | `Passenger-625.zip` → `vault.py` + `01/` (48 ta glass plate: `negatives.json`, `next.vlt`) |
| Flag | `0xV01D{the_clock_kept_my_seat_900d4d7f2ae81c0eb90c2a37}` |
| Manba | `WRITEUP.md` (ildiz) — bu yerda qisqa, lekin to‘liq qadamlar bilan |

## 0. Vault mexanizmi

Har `next.vlt`: 1 qator JSON header + AEAD-shifrlangan ZIP. Kalit = `HKDF-SHA256(answer)` (`info = b"0xV01D/answer\x00" + header`), header AEAD associated data ham. Javob fayli **aniq baytlar** (newline/hex yo‘q). `python3 vault.py --check` so‘ng `python3 vault.py 01 01.bin` — muvaffaqiyatli javob keyingi katalogni ochadi.

## 1. Bosqich 1 — Foto yig‘ish (jigsaw)

Qoida: 6×8 = 48 plita, qirralar `[N,E,S,W]`, yopishqoqlik `edge_a + edge_b = 0`, `0` faqat tashqarida, burish mumkin, flip yo‘q. NW burchak — serial `45008`, saqlangan qirralar `[-5, 0, 0, 1]`, `k=2` burish → `[0, 1, -5, 0]` (N=W=0). Burish modeli: `installed[d] = original[(d - k) % 4]`.

Row-major DFS (chegara + qo‘shni cheklovlari) — aynan bitta yechim. Collector: ilon tartibi (row 0 chapdan o‘ng, row 1 o‘ngdan chap, …). Har plita: `serial.to_bytes(2, "big") + bytes([rotation])` → **144 bayt**, sha256 `7cc66518…`.

## 2. Bosqich 2 — MT19937 checkpoint tuzatish

48 strip (collector tartibida), toq burilish → stripni teskari qilish; keyin cell 0 har stripdan, cell 1 … 13 qator → 624 so‘z, 217 tasi `null`. Receiptlar `[positions, total]` — `XOR(original[p]) = total`. Ma‘lum cellar RHS ga o‘tkazilib, GF(2)^32 da Gauss eliminatsiyasi: 217 noma‘lum, 245 tenglama, rank 217 — yagona yechim. Chiqish: 624 × u32 LE + `head=592` u16 LE = **2498 bayt** (sha256 `405d15fc…`).

## 3. Bosqich 3 — Midnight service simulyatsiyasi

```python
random.Random().setstate((3, tuple(words) + (head,), None))  # head = 592
```

Faqat `getrandbits(k)` (`B(k)`); `D(n)`: `B(n.bit_length())` ni `n` dan kichik bo‘lguncha takrorlash (hatto 2 quvvatida ham ortiqcha bit). 89 stansiya, har stansiyada 88 ta bag (o‘zi bundan tashqari), 6 slot, har slot: 1) `D(len(bag))` indeks, 2) `duration = 1 + D(9)`, 3) `B(12)` nol bo‘lmasa gate mask, 4) `tone = D(4)`, 5) `ticket = B(64)`. Pack: `struct ">BBHBQ"` (13 bayt). Jami 89×6×13 = **6942 bayt**. Tekshiruv: birinchi record hex `3f010a15021496889cc31ff6f9` — aynan mos keldi.

## 4. Bosqich 4 — G‘olib sayohat

Depot 0 → exit 88, 0 daqiqadan. Slot `t` da bo‘sh bo‘lsa `mask >> (t mod 12)` bit 1. Harakat 6 = 1 daqiqa kutish. Inspectorlar `(43,1),(49,2),(40,3),(54,2),(18,3),(23,0),(30,3)`; stamp faqat poyezdda kelishda `(tone + arrival) % 4 == ink`. Holat `(station, t mod 12, stamp_mask)` (136 704 ta) + Dijkstra, xarajat `(time, action_count, action_bytes)` leksikografik. G‘olib: 88 stansiya, **85 daqiqa, 35 harakat**:

```
[0, 6, 2, 6, 6, 1, 2, 6, 2, 1, 6, 3, 4, 5, 6, 2, 0, 6, 6, 3, 0, 6, 5, 1, 6, 6, 2, 6, 4, 0, 1, 0, 2, 6, 5]
```

**35 bayt** (sha256 `f9b100e8…`).

## 5. Bosqich 5 — Merkle selective disclosure

Har harakat uchun 7 slot (0–6; 6 — kutish slot `(station, 1, 4095, 4, 0)`). Leaf: 21 bayt BE (`step u16, minute u32, station, slot, dest, duration, mask u16, tone, ticket u64`) → `SHA256(0x00 || punch.bin(16) || raw)`. Ichki tugun `SHA256(0x01 || left || right)`, split: `p = 1 << ((n-1).bit_length() - 1)` (eng katta 2 quvvati, `n` dan qat‘iy kichik), padding yo‘q. Ochiq leaf: har qatorda olingan slot + `(taken+3) % 7` (kutish yoki inspector stansiyasida). Javob: ochiq leaf bo‘lmagan maksimal subdaraxtlar hashlar, chapdan o‘ng. 245 leaf, 55 ochiq, **112 hash = 3584 bayt** (sha256 `4b70d5ec…`), root `4ca7fd00…`.

```bash
python3 vault.py 05 /tmp/05.bin   # Opened finish/flag.txt
cat finish/flag.txt               # 0xV01D{the_clock_kept_my_seat_900d4d7f2ae81c0eb90c2a37}
```
