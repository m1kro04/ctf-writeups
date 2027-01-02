# 28 — VOIDBREAKER

| | |
|---|---|
| Fayl | `VOIDBREAKER.zip` → `voidbreaker.exe` (Windows x64, 29 696 bayt) |
| Flag | `0xV01D{c0r3_br34ch_n0_c0d3_t00_d33p}` |
| Solver | `solve/patch.py`, `solve/decrypt.py` · `solve/README.md` |

## 1. Qadam 1 — Nega o‘yin yutqazadi

`init_game` (`0x1400016d0`) CORE HP = `0x7fffffff` ni XOR-obfuscatsiya bilan ikki marta saqlaydi: `0x14000b0ac = HP ^ 0x5f3759df`, `0x14000b0a8 = HP ^ 0x1b873593`. Har CORE hit (`0x140002a34`) ikkala dekodning mosligini tekshiradi (mos kelmasa `TAMPER DETECTED`, HP `0x7ffffffe` ga qaytariladi) va 1 kamaytiradi. Bir o‘q = bitta hit — 2¹³¹ o‘q kerak.

## 2. Qadam 2 — Patch (ikkala kodlash birgalikda)

```bash
python3 solve/patch.py /tmp/vb/voidbreaker.exe voidbreaker_patched.exe
wine voidbreaker_patched.exe   # SPACE 3 marta
```

- HP `0x7fffffff → 1` ikkala kodlashda (file `0xbd9`, `0xbe3`).
- Bullet `vx 192 → 0` (to‘g‘ri yuqoriga, file `0x15a8`).
- Ship init `350 → 340.0` (bullet x=400 — VOID ustuni 378..442 ichida, file `0xbf7`).
- O‘qlar row 5, row 4, keyin VOID (HP 1 → 0) ni yo‘qotadi → vault ochiladi.

## 3. Qadam 3 — O‘yinsiz

```bash
python3 solve/decrypt.py /tmp/vb/voidbreaker.exe   # → flag
```

TEA-variant decrypt (`0x140002a91`): bloklar `.rdata 0x6180`, kalit = `0x6220` dagi byte-swapped dwordlar, birinchi blok `ecx` seed `0x6403632a`, chiqish qwordlari byte-reversed, oxirgi plaintext bayt = pad uzunligi.

Dalil: `solve/BREACH7.png` (ekranda flag).
