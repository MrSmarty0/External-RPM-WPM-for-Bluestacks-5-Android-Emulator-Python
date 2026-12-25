import sys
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


def main() -> None:
    package = sys.argv[1] if len(sys.argv) > 1 else "auto"
    print(f"[*] Attaching to BlueStacks 5 (HD-Player.exe), package={package}...")

    if not setup(EmulatorType.BLUESTACKS, package):
        print("[-] Failed to attach. Run as Administrator with BlueStacks 5 + target app open.")
        return

    print("[+] Connected!")
    print(f"    Package : {get_detected_package()}")
    print(f"    CR3     : 0x{get_cr3():X}")

    il2cpp = get_module_base("libil2cpp.so", 1)
    print(f"    libil2cpp.so : 0x{il2cpp:X}")

    if il2cpp:
        elf = raw_read(il2cpp, 4)
        if elf:
            print(f"    ELF Magic    : {[hex(b) for b in elf]}")
        word = read_u32(il2cpp)
        if word is not None:
            print(f"    First u32    : 0x{word:08X}")

    shutdown()
    print("[*] Cleanly detached.")


if __name__ == "__main__":
    main()
