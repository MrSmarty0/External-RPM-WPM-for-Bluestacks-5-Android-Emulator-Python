<div align="center">

# External RPM/WPM for BlueStacks 5 (Python)

**Zero-dependency, pure Python (`ctypes` + `kernel32.dll`) external Read/Write Process Memory (`RPM/WPM`) bridge for BlueStacks 5 (`HD-Player.exe`).**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0078D6?style=flat-square&logo=windows&logoColor=white)](https://github.com/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python/releases)
[![Release](https://img.shields.io/github/v/release/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python?style=flat-square&color=38bdf8)](https://github.com/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square)](LICENSE)

[Overview](#overview) • [How It Works](#how-it-works) • [Quick Start](#quick-start) • [Examples](#examples) • [API Reference](#api-reference) • [Troubleshooting](#troubleshooting) • [Credits](#credits--contributors)

</div>

---

## Overview

`bluestacks-rpm-wpm` is a standalone pure Python library and CLI example for reading and writing Android guest memory inside **BlueStacks 5 (`HD-Player.exe`)** from an external Windows usermode process using only Python's standard library `ctypes` — zero external `pip` packages required.

It locates guest RAM regions on the host, walks Android guest kernel structures to recover the target app's page directory (`PGD` / `CR3`), and translates **Guest Virtual Addresses (`GVA`) → Guest Physical Addresses (`GPA`) → Host Virtual Addresses (`HVA`)**.

### Key Highlights

- **Zero Dependencies (`ctypes` + `kernel32.dll`)** — uses `OpenProcess`, `VirtualQueryEx`, `ReadProcessMemory`, and `WriteProcessMemory`.
- **Guest Virtual-to-Host Translation** — full 4-level `GVA → GPA → HVA` page-table walk with translation caching.
- **Auto Package & CR3 Resolution** — attaches to `HD-Player.exe` and resolves `"auto"` or an explicit Android package (`com.dts.freefireth`, etc.).
- **Guest Module Enumeration** — resolves loaded `.so` libraries (`libil2cpp.so`, `libunity.so`, etc.) inside the Android guest.
- **Clean Typed & Raw Primitives** — `read_u32`, `read_u64`, `read_f32`, `write_u32`, `write_f32`, `raw_read`, and `raw_write`.

---

## How It Works

```text
+-------------------------------------------------------------------------+
|  1. Host Process Discovery                                              |
|     Open HD-Player.exe -> locate PVM via VirtualQueryEx                 |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|  2. Guest Kernel Walk (bluestacks_rpm_wpm/bluestacks.py)                |
|     Walk Android init_task / task_struct list -> match package name     |
|     Extract target mm_struct -> PGD (CR3) & VMA module list             |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|  3. Address Translation (GVA -> GPA -> HVA)                             |
|     Walk guest page tables using CR3 (with translation cache)           |
|     Map Guest Physical Address (GPA) to Host Virtual Address (HVA)      |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|  4. External RPM / WPM                                                  |
|     read_u32(gva) / write_u32(gva, val) / raw_read(gva, size)           |
+-------------------------------------------------------------------------+
```

---

## Repository Layout

```text
External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python/
├── LICENSE
├── README.md
├── pyproject.toml
├── main.py                     # Standalone CLI / PyInstaller EXE entrypoint
├── build_exe.ps1               # Build script for standalone bluestacks-rpm-wpm.exe
├── bluestacks_rpm_wpm/
│   ├── __init__.py             # Public package exports
│   ├── bluestacks.py           # Guest task, CR3, module enumeration & RPM/WPM API
│   ├── cli.py                  # Interactive REPL & CLI flags (--read-u32, --write-u32, etc.)
│   ├── kernel_structs.py       # Linux/Android guest struct offsets & VA->PA helpers
│   └── memory_engine.py        # Pure ctypes Win32 MemoryEngine & page-table walker
├── examples/
│   └── basic_rpm_wpm.py        # Standalone attach, CR3, module base & ELF read demo
└── tests/
    └── test_kernel_structs.py  # Unit tests for VA->PA & task matching
```

---

## Quick Start

### Prerequisites

- **OS:** Windows 10 / 11 (x64)
- **Python:** Python `3.10+` (64-bit)
- **Emulator:** BlueStacks 5 (`HD-Player.exe`) running with your target Android app open
- **Privileges:** **Administrator** terminal (required to open `HD-Player.exe` memory)

### Run Tests & Example

```powershell
git clone https://github.com/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python.git
cd External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python

# Run unit tests
python -m unittest discover -s tests -v

# Run example as Administrator (auto-detect package, or pass package name)
python examples/basic_rpm_wpm.py
python examples/basic_rpm_wpm.py com.dts.freefireth

# Run interactive CLI / REPL
python main.py
python main.py -p com.dts.freefireth -m libil2cpp.so

# Build standalone Windows x64 .exe (PyInstaller, UAC admin manifest)
pip install pyinstaller
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1
.\dist\bluestacks-rpm-wpm.exe
```

### Standalone `.exe` Usage

Download `bluestacks-rpm-wpm.exe` from [Releases](https://github.com/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python/releases/latest) or build it locally with `build_exe.ps1`:

- **Double-click** `bluestacks-rpm-wpm.exe` -> attaches to `HD-Player.exe` and opens an interactive shell (`mod`, `r32`, `r64`, `rf32`, `rb`, `w32`, `wf32`, `wb`, `status`, `clear`, `exit`).
- **CLI mode:**
  ```powershell
  bluestacks-rpm-wpm.exe -p auto -m libil2cpp.so --no-interactive
  bluestacks-rpm-wpm.exe --read-u32 0x70000000
  bluestacks-rpm-wpm.exe --write-u32 0x70000000 0x12345678
  ```

---

## Examples

### 1. Attach, Resolve `libil2cpp.so`, and Read ELF Header

```python
from bluestacks_rpm_wpm import (
    EmulatorType,
    get_cr3,
    get_detected_package,
    get_module_base,
    raw_read,
    read_u32,
    setup,
    shutdown,
)

if not setup(EmulatorType.BLUESTACKS, "auto"):
    raise SystemExit("Failed to attach. Run as Administrator with BlueStacks 5 open.")

print("Package      :", get_detected_package())
print("CR3          :", hex(get_cr3()))

il2cpp = get_module_base("libil2cpp.so", 1)
print("libil2cpp.so :", hex(il2cpp))

if il2cpp:
    print("ELF Magic    :", raw_read(il2cpp, 4))
    print("First u32    :", hex(read_u32(il2cpp) or 0))

shutdown()
```

### 2. Typed Read & Write

```python
from bluestacks_rpm_wpm import read_f32, write_f32

addr = il2cpp + 0x1234
old_val = read_f32(addr)
if old_val is not None:
    print("Old float:", old_val)
    write_f32(addr, 1.0)
```

---

## API Reference

| Function | Signature | Description |
|---|---|---|
| `setup` | `(EmulatorType, str) -> bool` | Attaches to `HD-Player.exe` and resolves guest package (`"auto"` or package ID) |
| `is_ready` | `() -> bool` | Returns `True` when bridge and guest `CR3` are initialized |
| `get_cr3` | `() -> int` | Returns resolved guest `PGD` (`CR3`) |
| `get_detected_package` | `() -> str` | Returns matched Android package name |
| `get_module_base` | `(str, int) -> int` | Resolves guest `.so` base address (`index=1` for primary mapping) |
| `read_u32` | `(int) -> int \| None` | Reads little-endian `uint32` from guest VA |
| `read_u64` | `(int) -> int \| None` | Reads little-endian `uint64` from guest VA |
| `read_f32` | `(int) -> float \| None` | Reads IEEE-754 `float32` from guest VA |
| `write_u32` | `(int, int) -> bool` | Writes little-endian `uint32` to guest VA |
| `write_f32` | `(int, float) -> bool` | Writes IEEE-754 `float32` to guest VA |
| `raw_read` | `(int, int) -> bytes \| None` | Reads `size` bytes from guest VA |
| `raw_write` | `(int, bytes) -> bool` | Writes `bytes` to guest VA |
| `clear_caches` | `() -> None` | Flushes cached page-table translations |
| `shutdown` | `() -> None` | Closes host handle and resets bridge state |

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `setup()` returns `False` | Not running as Administrator, 32-bit Python, or `HD-Player.exe` closed | Use **64-bit Python** from an **Administrator** terminal while BlueStacks 5 + app are open |
| `get_module_base("libil2cpp.so", 1)` returns `0` | App still loading or wrong package matched | Wait until app loads, or pass explicit package name to `setup()` |
| Stale reads after app restart | Cached `CR3` / page translations from previous guest PID | Call `shutdown()` then `setup(...)` again (or `clear_caches()`) |

---

## Credits & Contributors

- **[@Xanderca](https://github.com/Xanderca)** — Original C++ BlueStacks 5 external RPM/WPM reference ([External-RPM-WPM-for-Bluestacks-5-Android-Emulator](https://github.com/Xanderca/External-RPM-WPM-for-Bluestacks-5-Android-Emulator))
- **[@MrSmarty0](https://github.com/MrSmarty0)** — Pure Python `ctypes` implementation & release packaging

## Disclaimer

Provided for systems engineering, emulator memory-bridge research, and interoperability testing on your own local environment.

## License

MIT — see [LICENSE](LICENSE).
