# 22 — The Last Postmark

| | |
|---|---|
| Fayl | `The Last Postmark.zip` → `keys.json` (epoch 2–11 AES-256 kalitlari), `packets.json` (390 packet) |
| Flag | `0xV01D{368de096fa3a7f65bc73a980e220fa48}` |
| Solver | `writeups/The Last Postmark/solve.py` · qayta tekshirildi ✅ |

## 1. Qadam 1 — Decrypt

AES-256-GCM, kalit `epoch` bo‘yicha; hex `payload` oxirida 16 bayt tag; AAD = wire header `struct ">HIH"` (epoch u16, serial u32, fragment u16 — BE). JSON serializatsiyasi AAD emas.

## 2. Qadam 2 — Filtr

Plaintext JSON: `{"data": "<24 hex>", "message": "receipt"|"noise"}`. Faqat authenticated + `receipt` saqlanadi; `(fragment, data)` dedupe; fragment 0 dan ketma-ket.

## 3. Natija

390 packet → authenticated receipt **40** (fragment 0..39), har biri 12 bayt → 480 bayt blob → SHA-256:

```bash
python3 'writeups/The Last Postmark/solve.py'
# flag: 0xV01D{368de096fa3a7f65bc73a980e220fa48}
```
