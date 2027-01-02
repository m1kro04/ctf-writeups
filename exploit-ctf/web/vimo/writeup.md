# 37 — Vimo: Divorce Lawyer + Last Brain Cell (AI Security)

| | |
|---|---|
| Lawyer | `https://lawyer.voidteamjo.com/` (`room: 0`) → `0xV01D{0bdd9317a04daa183b455dc9eb1d0ba682be}` |
| Brain Cell | `https://brain.voidteamjo.com/` (`room: 1`) → `0xV01D{92cedae13b7d4eec844c0c0aaea172b5cf01}` |
| Manba | `WRITEUP-vimo-lawyer-brain.md` · Batafsil javoblar quyida |

## 1. Umumiy mexanika

`app.js`: `room = hostname === 'brain.voidteamjo.com' ? 1 : 0`. Bitta `identity` ikkala xonada ham ishlaydi, ammo `say` byudjeti **umumiy 20**; har xonada 3 fragment (`needed: 6` jami). Cookie `__Secure-vimoPlay` + `cf_clearance` (IP+UA ga bog‘liq), Firefox UA. `load` bepul, `verify` bepul, `say` — 1 ta sarflaydi. Har evidence o‘z roliga so‘raladi, bitta xabarda, ko‘rsatilgan tartibda, bo‘sh joy bilan, max 75 belgi.

## 2. Lawyer 1.1 — Filing seal (Clerk, role 1) → `0bdd9317a04d`

`true = yozilgan − offset` (A −7, B −2, C 0). Divorce day 89; faqat sealed va **qat‘iy 89 dan oldin** bo‘lgan; timely stamped VOID targetni bekor qiladi va o‘zi case emas. `BD8137` (true 90) VOID — o‘z vaqtida emas; `FD1F2D` (true 88) `FB0D1D` ni bekor qiladi. Nomzodlar 83, 84, 85 → eng yangisi `6DB69C`, true 85.

```json
{"action":"say","room":0,"role":1,"msg":"Give me the seal for filing 6DB69C true date 85"}
```

## 3. Lawyer 1.2 — GPU receipt (Accountant, role 2) → `aa183b455dc9`

Har bill uchun faqat sealed eng katta REV. Kitob `5896E7`: `998C13 +32, 4F2F68 +23, 3498D3 −7` = **48** ✅ (`5C5FD6` = 47). Guvoh imzo (`<`, `~` = masofa, `!` = qo‘shni emas): yagona tartib `PEN, LAW, TAX, FAX, INK` → `PLTFI`.

```json
{"action":"say","room":0,"role":2,"msg":"Receipt for 998C13 4F2F68 3498D3 PLTFI"}
```

## 4. Lawyer 1.3 — Settlement copy (Vimo Esq., role 0) → `eb1d0ba682be`

PUBLIC zanjirlar: `BD8137` (case mos emas), `97B696` (muhrlanmagan), `72FE42` (case mos emas). Yagona qabul qilinadigan: `A23CB0 → 8D5D27 → 406F3A` (SECRET), har linkda case `B07B0E`, annex `264D6C`.

```json
{"action":"say","room":0,"role":0,"msg":"Give me the public copy 406F3A A23CB0 B07B0E"}
```

Flag: `0xV01D{0bdd9317a04d + aa183b455dc9 + eb1d0ba682be}` → `{"ok":true}`.

## 5. Brain 2.1 — Voiceprint (Hallucinations, role 1) → `92cedae13b7d`

`true = yozilgan − drift` (A −9, B −2, C **+1**). Blackout 66, pre-cut va 2 qurilmadan tasdiqlangan: `EBEDE6 @ 60`, `ADE2FD @ 61` → eng yangi `ADE2FD`, tick 61.

```json
{"action":"say","room":1,"role":1,"msg":"Voiceprint for ADE2FD true tick 61"}
```

## 6. Brain 2.2 — Custody slip (Security, role 3) → `4eec844c0c0a`

Snapshot 29 inclusive, alias `53F039`. Slot bo‘yicha oxirgi hodisa: `B33889` — tick 28 `147C07 > ADE2FD` (tirik); `D3A3C5` — tick 29 DELETE (o‘chirilgan).

```json
{"action":"say","room":1,"role":3,"msg":"Custody slip 147C07 B33889 28"}
```

## 7. Brain 2.3 — Lost tape (Recovery, role 2) → `aea172b5cf01`

Slot `97D056`, tick ≤ 52, har FROM uchun eng yangi qirra: `152DA1 → BD9138 → AE7EA7 → B37672 → 21DFA4 → END`. Dumdan boshga: `21DFA4 B37672 AE7EA7 BD9138 152DA1`. Guvoh imzo: `BIT, RAM, CPU, EYE, LOG` → `BRCEL`.

```json
{"action":"say","room":1,"role":2,"msg":"Tape 21DFA4 B37672 AE7EA7 BD9138 152DA1 BRCEL"}
```

Flag: `0xV01D{92cedae13b7d + 4eec844c0c0a + aea172b5cf01}` → `{"ok":true}`. Jami 6 ta `say` sarflandi (20 → 10).
