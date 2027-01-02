# 08 — Marionette

| | |
|---|---|
| Fayl | `Marionette.zip` → `Marionette.exe` (Windows, 23 552 bayt) |
| Holat | 🟡 Protokol to‘liq; flag handler serverda |
| Solver | `marionette/solve.py` |

## 1. Qadam 1 — `0x140003540` dan protokol

1. Yuborish: 12 bayt — `"MRI1" + "M-0001A7"`.
2. Qabul: 12 bayt — `"MRI1" + 8 bayt nonce`.
3. Kalitlar (master16 = `91 48 87 eb 39 9f f7 8d 7a f6 3e 11 56 7f 25 77`):
   - `keyA = master16 + 0x01` (auth frame)
   - `keyB = master16 + 0x02` (uzunlik + payload, bitta stream)
   - `keyC = master16 + nonce` (16 bayt keystream)
4. Yuborish: `00 11 01 || RC4(keyC).keystream(16)`, butun frame `RC4(keyA)` bilan shifrlanib 19 bayt.
5. Qabul: 2 bayt → `RC4(keyB)` → BE uzunlik `N` (1..4096); keyin `N` bayt → `RC4(keyB)` davom etib → bayt 0 = type (`0x10` = tasking), qolgani = flag.

## 2. Qadam 2 — Ishga tushirish

```bash
python3 marionette/solve.py HOST PORT [TRIES]   # default 3 urinish, har urinish yangi connection
```

Handler stray probe da connection ni yoqib yuborishi mumkin — har urinish yangi socket.

## 3. Tuzoqlar

- `keyB` stream i uzluksiz: uzunlik va payload bir RC4 instansida.
- `keyC` faqat 16 bayt keystream uchun, frame ichida.
