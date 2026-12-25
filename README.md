<div align="center">

# External RPM/WPM for BlueStacks 5 (Python)

**Zero-dependency pure Python (`ctypes` + `kernel32.dll`) external Read/Write Process Memory (`RPM/WPM`) bridge for BlueStacks 5 (`HD-Player.exe`).**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0078D6?style=flat-square&logo=windows&logoColor=white)](https://github.com/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Python)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square)](LICENSE)

</div>

---

## Overview

A pure Python port of the [Rust BlueStacks 5 RPM/WPM bridge](https://github.com/MrSmarty0/External-RPM-WPM-for-Bluestacks-5-Android-Emulator-Rust) using standard-library `ctypes` (`OpenProcess`, `VirtualQueryEx`, `ReadProcessMemory`, `WriteProcessMemory`) — zero `pip` packages required.

- Resolves `HD-Player.exe` → `PVM` → Android guest `CR3`
- Translates `GVA → GPA → HVA` via cached 4-level guest page-table walk
- Enumerates guest `.so` modules (`get_module_base("libil2cpp.so", 1)`)
- Exposes `read_u32`, `read_u64`, `read_f32`, `write_u32`, `write_f32`, `raw_read`, `raw_write`

---

## Quick Start

> **Note:** Run from an **Administrator** terminal while BlueStacks 5 (`HD-Player.exe`) and your target app are running.

```powershell
# Run unit tests
python -m unittest discover -s tests -v

# Run example (auto-detect package or pass package name)
python examples/basic_rpm_wpm.py
python examples/basic_rpm_wpm.py com.dts.freefireth
```

---

## Credits

- **[@Xanderca](https://github.com/Xanderca)** — Original reference ([External-RPM-WPM-for-Bluestacks-5-Android-Emulator](https://github.com/Xanderca/External-RPM-WPM-for-Bluestacks-5-Android-Emulator))
- **[@MrSmarty0](https://github.com/MrSmarty0)** — Pure Python `ctypes` port

## License

MIT — see [LICENSE](LICENSE).
