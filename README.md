# CTF Writeups

A structured archive of Capture The Flag (CTF) writeups, solver scripts, and challenge artifacts by [`@m1kro04`](https://github.com/m1kro04).

Each competition lives in its own top-level directory with a dedicated `README.md`, organized internally by official challenge category (`crypto/`, `forensics/`, `hardware/`, `misc/`, `osint/`, `pwn/`, `reverse/`, `steganography/`, `web/`, etc.).

---

## Competitions

| Competition | Date | Solved Tasks | Total Points | Categories Covered | Directory |
| --- | :---: | :-: | :-: | --- | --- |
| **Bypass CTF 2026** (AIT Pune) | 2026 | 29 | 4,600 | Cryptography, Forensics, Hardware, Miscellaneous, OSINT, Pwn, Reverse Engineering, Steganography, Web | [`bypass-ctf-2026/`](bypass-ctf-2026/README.md) |

---

## Repository Layout

```text
ctf-writeups/
├── README.md
└── <ctf-event-slug>/
    ├── README.md                  # Event overview, scoreboard & task index
    └── <category>/
        └── <challenge-slug>/
            ├── writeup.md         # Detailed step-by-step analysis, tools, reasoning & flag
            ├── challenge/         # Original challenge file(s)
            ├── solve/             # Solver scripts (Python/C/C++) & helpers
            └── assets/            # Extracted forensic/visual evidence (where applicable)
```

---

## Latest Event Highlight — [Bypass CTF 2026](bypass-ctf-2026/README.md)

| Category | Challenges |
| --- | --- |
| **Cryptography** | [The Vaccine Courier](bypass-ctf-2026/crypto/the-vaccine-courier/writeup.md) (100), [The Broken Compass](bypass-ctf-2026/crypto/the-broken-compass/writeup.md) (150), [Forbidden Signal](bypass-ctf-2026/crypto/forbidden-signal/writeup.md) (150), [VANTAGE](bypass-ctf-2026/crypto/vantage/writeup.md) (200) |
| **Forensics** | [Quarantine Ward Six](bypass-ctf-2026/forensics/quarantine-ward-six/writeup.md) (100), [WLF Courier Intercept](bypass-ctf-2026/forensics/wlf-courier-intercept/writeup.md) (100), [Firefly Radio Silence](bypass-ctf-2026/forensics/firefly-radio-silence/writeup.md) (150), [FEDRA Blackout Logs](bypass-ctf-2026/forensics/fedra-blackout-logs/writeup.md) (150) |
| **Hardware** | [Feral Circuit](bypass-ctf-2026/hardware/feral-circuit/writeup.md) (200), [The Last Witness](bypass-ctf-2026/hardware/the-last-witness/writeup.md) (250) |
| **Miscellaneous** | [Seraphite Headcount](bypass-ctf-2026/misc/seraphite-headcount/writeup.md) (100), [Firefly Infected Trials](bypass-ctf-2026/misc/firefly-infected-trials/writeup.md) (150), [WLF Roll Call](bypass-ctf-2026/misc/wlf-roll-call/writeup.md) (150), [Cordyceps Census](bypass-ctf-2026/misc/cordyceps-census/writeup.md) (200) |
| **OSINT** | [The Forgotten Supply Cache](bypass-ctf-2026/osint/the-forgotten-supply-cache/writeup.md) (150) |
| **Pwn** | [Cuttlefish](bypass-ctf-2026/pwn/cuttlefish/writeup.md) (100), [Reliquary](bypass-ctf-2026/pwn/reliquary/writeup.md) (150) |
| **Reverse Engineering** | [Emergency Interlock](bypass-ctf-2026/reverse/emergency-interlock/writeup.md) (100), [Saint Mary's Circuit](bypass-ctf-2026/reverse/saint-marys-circuit/writeup.md) (150), [Hollow Automaton](bypass-ctf-2026/reverse/hollow-automaton/writeup.md) (200), [tweaked](bypass-ctf-2026/reverse/tweaked/writeup.md) (200), [Clockwork Requiem](bypass-ctf-2026/reverse/clockwork-requiem/writeup.md) (250), [The Machine That Never Ran](bypass-ctf-2026/reverse/the-machine-that-never-ran/writeup.md) (250) |
| **Steganography** | [The Last Exposure](bypass-ctf-2026/steganography/the-last-exposure/writeup.md) (100), [The Colours We Lost](bypass-ctf-2026/steganography/the-colours-we-lost/writeup.md) (150), [The Drawer Ledger](bypass-ctf-2026/steganography/the-drawer-ledger/writeup.md) (150), [Butter+Flyyy](bypass-ctf-2026/steganography/butter-flyyy/writeup.md) (150), [Dead Air Hymn](bypass-ctf-2026/steganography/dead-air-hymn/writeup.md) (200) |
| **Web** | [Build Games](bypass-ctf-2026/web/build-games/writeup.md) (100) |
