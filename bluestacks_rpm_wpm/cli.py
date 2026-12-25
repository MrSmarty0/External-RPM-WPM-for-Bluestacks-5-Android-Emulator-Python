import argparse
import ctypes
import shlex
import sys
from typing import Optional

from .bluestacks import (
    EmulatorType,
    clear_caches,
    get_cr3,
    get_detected_package,
    get_module_base,
    is_ready,
    raw_read,
    raw_write,
    read_f32,
    read_u32,
    read_u64,
    setup,
    shutdown,
    write_f32,
    write_u32,
)


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _parse_int(token: str) -> int:
    token = token.strip()
    return int(token, 16) if token.lower().startswith("0x") else int(token, 10)


def _print_banner() -> None:
    print("============================================================")
    print("  BlueStacks 5 External RPM/WPM Bridge (Python / ctypes)")
    print("============================================================")


def _run_interactive(default_module: str) -> None:
    base = get_module_base(default_module, 1)
    if base:
        print(f"    {default_module:<14}: 0x{base:X}")
    else:
        print(f"    {default_module:<14}: not found")

    print("\nInteractive commands: help | mod <name> | r32 <addr> | r64 <addr> | rf32 <addr> | rb <addr> <len> | w32 <addr> <val> | wf32 <addr> <val> | wb <addr> <hex> | clear | exit")
    while True:
        try:
            line = input("\nbs5> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            print(f"[-] Parse error: {exc}")
            continue

        cmd = parts[0].lower()
        args = parts[1:]

        if cmd in ("exit", "quit", "q"):
            break
        elif cmd == "help":
            print("  mod <name>         - Resolve module base (e.g. mod libil2cpp.so)")
            print("  r32 <addr>         - Read uint32 at guest VA (hex 0x... or dec)")
            print("  r64 <addr>         - Read uint64 at guest VA")
            print("  rf32 <addr>        - Read float32 at guest VA")
            print("  rb <addr> <len>    - Read <len> raw bytes (hex dump)")
            print("  w32 <addr> <val>   - Write uint32 at guest VA")
            print("  wf32 <addr> <val>  - Write float32 at guest VA")
            print("  wb <addr> <hex>    - Write raw hex bytes (e.g. wb 0x1234 \"90 90\")")
            print("  clear              - Clear translation/page caches")
            print("  status             - Print connection status & CR3")
            print("  exit               - Detach and exit")
        elif cmd == "status":
            print(f"  ready={is_ready()} package={get_detected_package()} cr3=0x{get_cr3():X}")
        elif cmd == "clear":
            clear_caches()
            print("[+] Caches cleared.")
        elif cmd in ("mod", "module") and len(args) >= 1:
            addr = get_module_base(args[0], 1)
            print(f"  {args[0]} = 0x{addr:X}" if addr else f"[-] Module '{args[0]}' not found.")
        elif cmd == "r32" and len(args) >= 1:
            addr = _parse_int(args[0])
            val = read_u32(addr)
            print(f"  [0x{addr:X}] u32 = 0x{val:08X} ({val})" if val is not None else "[-] Read failed.")
        elif cmd == "r64" and len(args) >= 1:
            addr = _parse_int(args[0])
            val = read_u64(addr)
            print(f"  [0x{addr:X}] u64 = 0x{val:016X} ({val})" if val is not None else "[-] Read failed.")
        elif cmd == "rf32" and len(args) >= 1:
            addr = _parse_int(args[0])
            val = read_f32(addr)
            print(f"  [0x{addr:X}] f32 = {val}" if val is not None else "[-] Read failed.")
        elif cmd == "rb" and len(args) >= 2:
            addr = _parse_int(args[0])
            size = max(1, min(4096, _parse_int(args[1])))
            data = raw_read(addr, size)
            if data is not None:
                print("  " + " ".join(f"{b:02X}" for b in data))
            else:
                print("[-] Read failed.")
        elif cmd == "w32" and len(args) >= 2:
            addr = _parse_int(args[0])
            val = _parse_int(args[1]) & 0xFFFFFFFF
            ok = write_u32(addr, val)
            print("[+] Write OK." if ok else "[-] Write failed.")
        elif cmd == "wf32" and len(args) >= 2:
            addr = _parse_int(args[0])
            val = float(args[1])
            ok = write_f32(addr, val)
            print("[+] Write OK." if ok else "[-] Write failed.")
        elif cmd == "wb" and len(args) >= 2:
            addr = _parse_int(args[0])
            raw_hex = "".join(args[1:]).replace(" ", "")
            ok = raw_write(addr, bytes.fromhex(raw_hex))
            print("[+] Write OK." if ok else "[-] Write failed.")
        else:
            print("[-] Unknown or incomplete command. Type 'help'.")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bluestacks-rpm-wpm",
        description="External RPM/WPM bridge for BlueStacks 5 (HD-Player.exe)",
    )
    parser.add_argument("-p", "--package", default="auto", help="Android package name (default: auto)")
    parser.add_argument("-m", "--module", default="libil2cpp.so", help="Module name to resolve (default: libil2cpp.so)")
    parser.add_argument("--read-u32", metavar="ADDR", help="Read uint32 at guest VA (hex/dec) and exit")
    parser.add_argument("--read-f32", metavar="ADDR", help="Read float32 at guest VA (hex/dec) and exit")
    parser.add_argument("--write-u32", nargs=2, metavar=("ADDR", "VAL"), help="Write uint32 at guest VA and exit")
    parser.add_argument("--write-f32", nargs=2, metavar=("ADDR", "VAL"), help="Write float32 at guest VA and exit")
    parser.add_argument("--no-interactive", action="store_true", help="Print info and exit without interactive shell")
    parser.add_argument("--no-pause", action="store_true", help="Do not pause before exiting on error/completion")
    args = parser.parse_args(argv)

    interactive = (
        not args.no_interactive
        and args.read_u32 is None
        and args.read_f32 is None
        and args.write_u32 is None
        and args.write_f32 is None
    )

    _print_banner()
    if not _is_admin():
        print("[!] Warning: process is not elevated. Administrator privileges are required for HD-Player.exe.")

    print(f"[*] Attaching to BlueStacks 5 (HD-Player.exe), package={args.package}...")
    if not setup(EmulatorType.BLUESTACKS, args.package):
        print("[-] Failed to attach. Ensure BlueStacks 5 + target app are running as Administrator.")
        if interactive and not args.no_pause:
            input("\nPress Enter to exit...")
        return 1

    try:
        print("[+] Connected!")
        print(f"    Package       : {get_detected_package()}")
        print(f"    CR3           : 0x{get_cr3():X}")

        if args.read_u32 is not None:
            addr = _parse_int(args.read_u32)
            val = read_u32(addr)
            if val is None:
                print(f"[-] Failed to read u32 at 0x{addr:X}")
                return 2
            print(f"    [0x{addr:X}] u32 = 0x{val:08X} ({val})")
            return 0

        if args.read_f32 is not None:
            addr = _parse_int(args.read_f32)
            val = read_f32(addr)
            if val is None:
                print(f"[-] Failed to read f32 at 0x{addr:X}")
                return 2
            print(f"    [0x{addr:X}] f32 = {val}")
            return 0

        if args.write_u32 is not None:
            addr = _parse_int(args.write_u32[0])
            val = _parse_int(args.write_u32[1]) & 0xFFFFFFFF
            if not write_u32(addr, val):
                print(f"[-] Failed to write u32 at 0x{addr:X}")
                return 2
            print(f"[+] Wrote 0x{val:08X} to 0x{addr:X}")
            return 0

        if args.write_f32 is not None:
            addr = _parse_int(args.write_f32[0])
            val = float(args.write_f32[1])
            if not write_f32(addr, val):
                print(f"[-] Failed to write f32 at 0x{addr:X}")
                return 2
            print(f"[+] Wrote {val} to 0x{addr:X}")
            return 0

        if args.no_interactive:
            mod_base = get_module_base(args.module, 1)
            print(f"    {args.module:<14}: 0x{mod_base:X}" if mod_base else f"    {args.module:<14}: not found")
            if mod_base:
                elf = raw_read(mod_base, 4)
                if elf:
                    print(f"    ELF Magic     : {[hex(b) for b in elf]}")
            return 0

        _run_interactive(args.module)
        return 0
    finally:
        shutdown()
        print("[*] Cleanly detached.")
