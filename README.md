# CTF Writeups

A structured archive of Capture The Flag (CTF) writeups, solver scripts, and challenge artifacts by [`@m1kro04`](https://github.com/m1kro04).

Each competition lives in its own top-level directory with a dedicated `README.md`, organized internally by challenge category (`crypto/`, `forensics/`, `hardware/`, `misc/`, `pwn/`, `reverse/`, `steganography/`, `web/`, etc.).

---

## Competitions

| Competition | Date | Solved Tasks | Total Points | Categories Covered | Directory |
| --- | :---: | :-: | :-: | --- | --- |
| **Bypass CTF 2026** (AIT Pune) | 2026 | 16 | 2,300 | Crypto, Forensics, Hardware, Misc, Reverse, Steganography | [`bypass-ctf-2026/`](bypass-ctf-2026/README.md) |

---

## Repository Layout

```text
ctf-writeups/
├── README.md
└── <ctf-event-slug>/
    ├── README.md                  # Event overview, scoreboard & task index
    └── <category>/
        └── <challenge-slug>/
            ├── writeup.md         # Detailed step-by-step analysis & flag
            ├── challenge/         # Original challenge file(s)
            ├── solve/             # Solver scripts (Python/C/C++) & helpers
            └── assets/            # Extracted forensic/visual evidence (optional)
```

---

## Latest Event Highlight — [Bypass CTF 2026](bypass-ctf-2026/README.md)

| Category | Challenges |
| --- | --- |
| **Crypto** | [The Broken Compass](bypass-ctf-2026/crypto/the-broken-compass/writeup.md) (150), [The Vaccine Courier](bypass-ctf-2026/crypto/the-vaccine-courier/writeup.md) (100) |
| **Forensics** | [Dead Air Hymn](bypass-ctf-2026/forensics/dead-air-hymn/writeup.md) (200), [Firefly Radio Silence](bypass-ctf-2026/forensics/firefly-radio-silence/writeup.md) (150), [Quarantine Ward Six](bypass-ctf-2026/forensics/quarantine-ward-six/writeup.md) (100), [The Last Exposure](bypass-ctf-2026/forensics/the-last-exposure/writeup.md) (100), [WLF Courier Intercept](bypass-ctf-2026/forensics/wlf-courier-intercept/writeup.md) (100) |
| **Hardware** | [Feral Circuit](bypass-ctf-2026/hardware/feral-circuit/writeup.md) (200), [Saint Mary's Circuit](bypass-ctf-2026/hardware/saint-marys-circuit/writeup.md) (150), [Emergency Interlock](bypass-ctf-2026/hardware/emergency-interlock/writeup.md) (100) |
| **Misc** | [Cordyceps Census](bypass-ctf-2026/misc/cordyceps-census/writeup.md) (200), [Seraphite Headcount](bypass-ctf-2026/misc/seraphite-headcount/writeup.md) (100) |
| **Reverse** | [Hollow Automaton](bypass-ctf-2026/reverse/hollow-automaton/writeup.md) (200), [Firefly Infected Trials](bypass-ctf-2026/reverse/firefly-infected-trials/writeup.md) (150) |
| **Steganography** | [The Colours We Lost](bypass-ctf-2026/steganography/the-colours-we-lost/writeup.md) (150), [The Drawer Ledger](bypass-ctf-2026/steganography/the-drawer-ledger/writeup.md) (150) |
