# exploit_ctf — Barcha topshiriqlar: Writeup indeksi

> Papka: `/home/mikro/taskcha/exploit_ctf` · Yozilgan sana: 2027-01-02 (UTC) · Har bir fayl alohida, qadamma-qadam batafsil.
> `✅` = flag tekshirildi · `🟡` = yechim bor, lekin server/Wine/real apparat kerak · `🔴` = haligacha yopiq.

## Jadval

| # | Topshiriq | Holat | Flag |
|---|---|---|---|
| 01 | [ACG](01-ACG.md) | 🟡 local `FLAG{wine_test_123}`; remote flag serverda | `FLAG{wine_test_123}` (local) |
| 02 | [After the Last Commit](02-After-the-Last-Commit.md) | ✅ yangi solver | `0xV01D{0829d0d84110ecbe51558bce4fea56c2}` |
| 03 | [Carbon Copy](03-Carbon-Copy.md) | ✅ | `0xV01D{P4P3R_TR41L_93K7_W6F2_C8X5}` |
| 04 | [cats ;)](04-cats.md) | ✅ yangi solver | `0xV01D{de45ad14d494a0556c1058cd042fcd8f}` |
| 05 | [Do Not Disturb](05-Do-Not-Disturb.md) | 🔴 extension/pads topildi, flag tasdiqlanmagan | — |
| 06 | [Ghost Floor](06-Ghost-Floor.md) | ✅ | `0xV01D{151ab273897df1cb19f9e1382814f5c5}` |
| 07 | [Guardian Angel](07-Guardian-Angel.md) | 🟡 cfg offline ochildi, flag C2 serverda | — |
| 08 | [Marionette](08-Marionette.md) | 🟡 protokol tayyor, flag serverda | — |
| 09 | [Night Shift (8 qism)](09-Night-Shift.md) | 🟡 1/8 ✅, 2–8 qoidalari yozilgan | 1: `0xV01D{9\|19748\|21:00:10.000}` |
| 10 | [Overclock Circuit](10-Overclock-Circuit.md) | ✅ | `0xV01D{703e78f1310408728cd98eb6d4a38ad9}` |
| 11 | [Passenger 625 (5 bosqich)](11-Passenger-625.md) | ✅ | `0xV01D{the_clock_kept_my_seat_900d4d7f2ae81c0eb90c2a37}` |
| 12 | [Quorum at Midnight](12-Quorum-at-Midnight.md) | ✅ | `0xV01D{09377b3d6e71ac7a337932b19e2cd339}` |
| 13 | [Sector 33 Is Missing](13-Sector-33.md) | ✅ | `0xV01D{16c8344d1ed6b826b7a5b39ce71c6d6a}` |
| 14 | [The Silent Frequency](14-Silent-Frequency.md) | ✅ | `0xV01D{b3l0w_th3_v1s1bl3_5p3ctrum}` |
| 15 | [The Blind Loom (binary)](15-Blind-Loom.md) | ✅ | `0xV01D{eiysYngdaRhtHWTBVzCjLkqQDMuNoFvEbPcJwUfKSXmGxprA}` |
| 16 | [The Loom (loom.png)](16-Loom-image.md) | ✅ | `0xV01D{th3_l00m_r3m3mb3rs_th1s_d4wn}` |
| 17 | [The Blind Mosaic](17-Blind-Mosaic.md) | ✅ | `0xV01D{0beb089d49cd286870310d87a5a9a119}` |
| 18 | [The Broken Game](18-Broken-Game.md) | 🟡 nomzod, blob farqi ochiq | `0xV01D{Rxf4_Kd3_Bf1_Kc3}` (nomzod) |
| 19 | [The Glass Relay](19-Glass-Relay.md) | ✅ | `0xV01D{3c3f7e9d0e4997aae888e2384ef8f451}` |
| 20 | [The Last Choir](20-Last-Choir.md) | ✅ | `0xV01D{QWJ33nW3WJtpWt3JWWt7QJQWJ3J3nnn37QJ3p3pnJQpJ777WnppJQ3W7nWJ7ppQpQnQnWJ37JpQ7tpt}` |
| 21 | [The Last Night Bus](21-Last-Night-Bus.md) | ✅ | `0xV01D{1fcd6efb707b35d1e292868d8dfed73a}` |
| 22 | [The Last Postmark](22-Last-Postmark.md) | ✅ | `0xV01D{368de096fa3a7f65bc73a980e220fa48}` |
| 23 | [The Misfiled Dispatch](23-Misfiled-Dispatch.md) | ✅ yangi solver | `0xV01D{ff6295b2fe3eef9c6715a2697769044e}` |
| 24 | [The Morrow Annex](24-Morrow-Annex.md) | ✅ yangi solver | `0xV01D{a33392f45b995a93e5966963bbdabf4b}` |
| 25 | [The Salt Cathedral (5 bosqich)](25-Salt-Cathedral.md) | ✅ | `0xV01D{the_bells_below_the_tide_3ff04ea03de2a0ec5690cb55}` |
| 26 | [The Unreliable Archive](26-Unreliable-Archive.md) | ✅ | `0xV01D{22d3cd9ca1d662ee21693c932558c1ab}` |
| 27 | [VOID (VOIDUAF)](27-VOID.md) | 🟡 exploit tayyor, flag `environ` da | — |
| 28 | [VOIDBREAKER](28-VOIDBREAKER.md) | ✅ | `0xV01D{c0r3_br34ch_n0_c0d3_t00_d33p}` |
| 29 | [Vault Gate](29-Vault-Gate.md) | 🔴 haligacha yopiq | — |
| 30 | [Vaultline Authenticator](30-Vaultline.md) | ✅ **to‘g‘rilandi** | `0xV01D{E9FXoZ09}` (eski writeupdagi `XLskcnYT` noto‘g‘ri) |
| 31 | [voidKernelDriver](31-voidKernelDriver.md) | 🔴 `secrets.txt` bo‘sh | — |
| 32 | [Zugzwang](32-Zugzwang.md) | ✅ | `0xV01D{zugzwang_statickey_pawn}` |
| 33 | [IDK THE NAME BUT TRY](33-IDK.md) | 🔴 jonli sessiya kerak | — |
| 34 | [Kebab FM (web)](34-Kebab-FM.md) | ✅ | `0xV01D{f74ad3a5c46ca97b43438b409b3e65ac5a11}` |
| 35 | [Spin Cycle 404 (web)](35-Spin-Cycle-404.md) | ✅ | `0xV01D{d2bec8f5067882472d8d89a8f509c5dd0c36}` |
| 36 | [The Pigeon Post (web)](36-Pigeon-Post.md) | ✅ | `0xV01D{262942754a2eed96f26af05c11c0c6160310}` |
| 37 | [Vimo: Lawyer + Brain Cell](37-Vimo.md) | ✅ | `0xV01D{0bdd9317a04daa183b455dc9eb1d0ba682be}` / `0xV01D{92cedae13b7d4eec844c0c0aaea172b5cf01}` |
| 38 | [The Last Groove](38-Last-Groove.md) | 🔴 usul aniq, PCM → flag ochiq | — |
| 39 | [Rasmlar / PDF lar](39-Misc-images.md) | 🔴 alohida yechim fayli topilmadi | — |

## Yangi solverlar (bu papkada)

```bash
python3 WRITEUPS_ALL/solve_aftercommit.py   # 0829d0d8...
python3 WRITEUPS_ALL/solve_misfiled.py      # ff6295b2...
python3 WRITEUPS_ALL/solve_morrow.py        # a33392f4...
python3 WRITEUPS_ALL/solve_cats.py          # de45ad14...
```

## Umumiy flag qoidasi

Ko‘pchilik topshiriqlarda javob: kanonik matn → `SHA-256` → birinchi 32 ta kichik hex → `0xV01D{...}`.
Isti‘no: Carbon Copy, Choir, Loom, Zugzwang, Vaultline, Salt, Passenger, Vimo, Kebab/Spin/Pigeon (server javobi) — flag to‘g‘ridan-to‘g‘ri matn.

## Eslatma

- `writeups/`, `WRITEUP*.md`, `*_work/` dagi eski writeuplar saqlandi; bu papka ularni bir joyga yig‘ib, yetishmayotganlarini qo‘shdi.
- Vaultline: `vl_work/WRITEUP.md` va `vl_work/solve.py` hali eski `XLskcnYT` ni chiqaradi (Vigenère mod-26 xato talqini). To‘g‘ri usul — [30-Vaultline.md](30-Vaultline.md) §5.
