# 34 — Kebab FM (web)

| | |
|---|---|
| Target | `https://kebab.voidteamjo.com` (`room: 2`) |
| Flag | `0xV01D{f74ad3a5c46ca97b43438b409b3e65ac5a11}` |
| Solver | `Kebab_FM/solve.py` + `state.json` |

## 1. Qadam 1 — Ma’lumot olish

```bash
curl -X POST https://kebab.voidteamjo.com/api/midnight -H 'Content-Type: application/json' \
  -d '{"room":2,"action":"load","lang":"en"}'
```

7×7 Latin kvadrat (har qator/ustunda 1–7 aynan bir marta). Har qator/ustun ikki uchdan broadcast qilinadi: `ko‘rinadigan sonlar / ko‘rinadigan balandliklar yig‘indisi` (faqat avvalgisidan balandroq skewerlar ko‘rinadi).

## 2. Qadam 2 — Buzuq tarozilar

Ikki balandlik yig‘indida almashtirilgan (ko‘rinish haqiqiy balandlikda). 21 ta mumkin bo‘lgan almashtirishni sinab, har biri uchun qator nomzodlarini sanash: faqat **3 ↔ 7** da har qator nomzodi bor.

## 3. Qadam 3 — Backtracking

Bir qator 4–70 nomzod (4-qator 13, 6-qator 4). Ustun dublikatlar + ustun o‘qishlar (bitta ustunda o‘qishlar almashtirilgan) + 4 ta DJ diagonali: `sum (i+1) × grid[i][(k + d·i) mod 7]` uchun `(k,d) = (0,+1), (2,−1), (4,+1), (6,−1)` → `107, 148, 86, 121`. Bitta grid qoldi:

```
4236517
6753124
5621743
1372465
7164352
2547631
3415276
```

## 4. Qadam 4 — Yuborish

```bash
curl -X POST https://kebab.voidteamjo.com/api/midnight -H 'Content-Type: application/json' \
  -d '{"room":2,"id":"bc9f441d2008","action":"verify","msg":"37 4236517 6753124 5621743 1372465 7164352 2547631 3415276","teamName":"","lang":"en"}'
```

`python3 Kebab_FM/solve.py` (yoki `--fetch` / `--submit`).
