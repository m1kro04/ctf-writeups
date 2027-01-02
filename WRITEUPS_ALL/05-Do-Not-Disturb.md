# 05 — Do Not Disturb

| | |
|---|---|
| Fayl | `Do Not Disturb.zip` → `NIGHT_DESK.html` (3 396 630 bayt, bitta fayl) · `work/dnd/clean.html` (23 KB, tozalangan nusxa) |
| Holat | 🔴 **Flag tasdiqlanmagan.** Quyidagi bosqichlar isbotlangan; yakuniy flag formulasi papkada saqlanmagan. |

## 1. Nima bu

Statik CCTV taxtasi: 4 ta feed (`Reception, Linen, Lift Bank, Winter Garden`), 120 soniyalik lenta, `tapes` JS obyektida barcha hodisalar. `clean.html` — katta base64 devor rasmi olib tashlangan variant.

## 2. Qadam 1 — `tapes` obyektini o‘qish

```js
const tapes = {"feeds": [...], "line": 4176, "open": 84,
  "pads": [[88, 3], [92, 1], [96, 4], [100, 4], [104, 2], [108, 5]]};
```

- `line = 4176` — AUX 04 patch kodi: `cam3` dagi formaga `4176` kiritilsa `linked=true`, `jump(84)` va pad markerlari paydo bo‘ladi.
- `open = 84` — Winter Garden faqat 84 dan keyin ochiladi.
- `pads` — 88, 92, 96, 100, 104, 108 soniyalarda pad raqamlari **3, 1, 4, 4, 2, 5** (`314425`).

## 3. Qadam 2 — Hodisalar (feeds)

Har feed: `carts: [[vaqt, id, mark], ...]` va `tests: [vaqt, ...]` (ko‘k lamp testlar). Trolley karti `SCAN` belgisi `cart[0] .. cart[0]+3` da; `cover` belgisi bo‘lgan kartalar yashirin (plitalar `48, 63, 94, 35` ikkinchi/uchinchi feedda).

## 4. Qadam 3 — Lift / servis kitobi (HTML dagi hidden bo‘limlar)

- Har mashina scanner tripidan **4 soniyadan keyin** latch bo‘ladi; brake 2 soniya, keyin har 4 soniyada bir qavat; `OPEN` — motor to‘xtash oniy.
- Qayta o‘lchash: `LATCH` → `OPEN` farqidan qavatlar soni, `LOAD kg` → `Linen weigh slips` dagi plate (karton+quti+trolley) mosligi.
- Switchboard: patch uchun **pastki qavatning TIP** + ** Yuqoridagi qavatning RING**; `FLOOR 05 TIP 82 RING 56` … `FLOOR 11 TIP 94 RING 81`.
- Kamera soatlari hotel time dan siljigan; **lamp testlar bir vaqtda yonadi** — bir xil test raqamini kameralar orasida solishtirib offset topiladi; AUX hotel time da.

## 5. Qolgan ish (flag uchun)

1. `4176` patch qilish → pad ketma-ketligi `314425` ni yozish.
2. Lift ledger + weigh slips orqali haqiqiy plate/trolley mosligini aniqlash.
3. Lamp-test offsetlari bilan kamera hodisalarini hotel time ga qaytarish.
4. Bu uch qatlamni qanday bitta flagga yig‘ilishini topshiriq matni (`README` / `NIGHT_DESK.html` bosh sahifasi) to‘liq yozmagan — papkada alohida `solve.py` yo‘q.

**Xulosa:** isbotlangan oraliq javoblar: extension `4176`, open `84`, pads `314425`. Flag — **tasdiqlanmagan**, o‘ylab topilgan flag yozilmaydi.
