# 04 — cats ;)

| | |
|---|---|
| Fayl | `cats ;).zip` → `index.html, engine.js, ui.js, case.js, ui.css, README.md` (server yo‘q) |
| Flag | `0xV01D{de45ad14d494a0556c1058cd042fcd8f}` |
| Solver | `WRITEUPS_ALL/solve_cats.py` (har javob `case.js` dagi `checks[]` bilan tekshirildi) |

## 1. Mexanika

Terminalda `help`, `ls`, `cat <file>`, `visit <room>`, `answer <value>`, `pet`. Har javob: `SHA-256("kitten-check:" + javoblar[0..i] ":" bilan)` `checks[i]` ga teng bo‘lishi shart. Oltita javob to‘g‘ri bo‘lsa flag = `SHA-256(javoblar ":" bilan)[:32]`.

## 2. Qadam 1 — Qaysi kamera 07:20 da (shelter time) edi?

`cameras.txt`: `local time + status`; `clocks.txt`: `local-minus-shelter` offsetlar. `shelter = local − offset`:

| Kamera | Local | Offset | Shelter | Status |
|---|---|---|---|---|
| loft-1 | 07:27 | +7 | 07:20 | **DIRTY** ✗ |
| **hall-2** | 07:16 | −4 | **07:20** | **CLEAN** ✅ |
| pantry-3 | 07:24 | +2 | 07:22 | CLEAN ✗ |
| step-4 | 07:30 | +11 | 07:19 | CLEAN ✗ |

Javob: `hall-2`. Tuzoq: loft-1 ham 07:20, ammo DIRTY — faqat CLEAN guvoh bo‘ladi.

## 3. Qadam 2 — ANIMAL panjasi nima deyadi?

`paws.txt` da `hall-2` ikki yozuv bor: `STAFF == ()` (glove tray — e’tiborsiz) va `ANIMAL :3 <3 ^_ .:` . `alphabet.txt`: `:3=m, <3=o, ^_=t, .:=h` → **`moth`**.

## 4. Qadam 3 — Route

`dispatch.txt` da `moth` ikki yozuv: `canceled shelf→tunnel→porch` va `verified loft→steps→sink`. Faqat verified → `loft-steps-sink`.

## 5. Qadam 4 — Blanket tokeni

`blankets.txt` da route so‘zlari bor, lekin faqat `ANIMAL linked to verified route` yozuvlar to‘g‘ri. Route tartibida (loft, steps, sink) oxirgi harflar: `loft:match [k]`, `steps:match [4]`, `sink:match [q]` → **`k4q`**. (`loft:archive [3]`, `steps:archive [2]` — rejected sample, e’tiborsiz.)

## 6. Qadam 5 — Qaysi bowl?

`bowls.txt`: `shelter = local − camera offset`. Token `k4q` + shelter 07:20 + checked:

| Bowl | Kamera | Local | Shelter | Token | Izoh |
|---|---|---|---|---|---|
| b17 | loft-1 | 07:28 | 07:21 | k4q | return ✗ |
| **b84** | pantry-3 | 07:22 | **07:20** | **k4q** | **checked** ✅ |
| b91 | hall-2 | 07:16 | 07:20 | q4k | checked, token boshqa ✗ |
| b99 | step-4 | 07:31 | 07:20 | k4p | checked, token boshqa ✗ |

Javob: `b84`.

## 7. Qadam 6 — SAFE kitten

`rescued.txt` da `b84` ikki yozuv: `WAITING buttons` va `SAFE pipsqueak`. Faqat SAFE → **`pipsqueak`**.

## 8. Flag

```bash
python3 WRITEUPS_ALL/solve_cats.py
# hall-2 / moth / loft-steps-sink / k4q / b84 / pipsqueak — barchasi checks[] ga mos
# FLAG: 0xV01D{de45ad14d494a0556c1058cd042fcd8f}
```
