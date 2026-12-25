"""High-level BlueStacks 5 guest task & module bridge."""

from __future__ import annotations

import struct
import time
from enum import Enum
from typing import Optional

from .kernel_structs import (
    DENTRY_INAME_OFFSET,
    DENTRY_NAME_LEN_OFFSET,
    DENTRY_NAME_STR_PTR_OFFSET,
    FILE_DENTRY_OFFSET,
    INIT_TASK,
    MM_ARG_END_OFFSET,
    MM_ARG_START_OFFSET,
    MM_MMAP_OFFSET,
    MM_PGD_OFFSET,
    TASK_COMM_OFFSET,
    TASK_MM_OFFSET,
    TASK_PID_OFFSET,
    TASK_TASKS_OFFSET,
    VMA_VM_FILE_OFFSET,
    VMA_VM_NEXT_OFFSET,
    VMA_VM_START_OFFSET,
    is_likely_guest_kernel_pointer,
    kernel_va_to_pa,
    matches_task_name,
)
from .memory_engine import MemoryEngine


class EmulatorType(Enum):
    BLUESTACKS = 1


class _State:
    def __init__(self) -> None:
        self.engine = MemoryEngine()
        self.cr3: int = 0
        self.mm: int = 0
        self.package: str = ""


_STATE = _State()


def _read_guest_cstr(kernel_va: int, max_len: int = 128) -> str:
    raw = _STATE.engine.read_guest_kernel(kernel_va, max_len)
    if not raw:
        return ""
    nul = raw.find(b"\x00")
    if nul != -1:
        raw = raw[:nul]
    return raw.decode("utf-8", errors="ignore").strip()


def _find_task(package_name: str) -> Optional[tuple[int, int, str]]:
    visited = set()
    cur = INIT_TASK
    for _ in range(4096):
        if cur in visited or not is_likely_guest_kernel_pointer(cur):
            break
        visited.add(cur)

        mm = _STATE.engine.read_guest_kernel_u64(cur + TASK_MM_OFFSET) or 0
        if is_likely_guest_kernel_pointer(mm):
            comm = _read_guest_cstr(cur + TASK_COMM_OFFSET, 16)
            cmdline = ""
            arg_start = _STATE.engine.read_guest_kernel_u64(mm + MM_ARG_START_OFFSET) or 0
            arg_end = _STATE.engine.read_guest_kernel_u64(mm + MM_ARG_END_OFFSET) or 0
            if arg_start and arg_end > arg_start:
                pgd_va = _STATE.engine.read_guest_kernel_u64(mm + MM_PGD_OFFSET) or 0
                cr3 = kernel_va_to_pa(pgd_va) or 0
                if cr3:
                    raw_cmd = _STATE.engine.read_gva(cr3, arg_start, min(128, arg_end - arg_start))
                    if raw_cmd:
                        cmdline = raw_cmd.split(b"\x00", 1)[0].decode("utf-8", errors="ignore")

            if matches_task_name(cmdline, package_name) or matches_task_name(comm, package_name):
                pgd_va = _STATE.engine.read_guest_kernel_u64(mm + MM_PGD_OFFSET) or 0
                cr3 = kernel_va_to_pa(pgd_va) or 0
                if cr3:
                    pkg = cmdline or comm or package_name
                    return (mm, cr3, pkg)

        nxt = _STATE.engine.read_guest_kernel_u64(cur + TASK_TASKS_OFFSET) or 0
        if not nxt:
            break
        cur = nxt - TASK_TASKS_OFFSET
    return None


def setup(_emu: EmulatorType = EmulatorType.BLUESTACKS, package_name: str = "auto") -> bool:
    for _ in range(10):
        if _STATE.engine.initialize("HD-Player.exe"):
            found = _find_task(package_name)
            if found:
                _STATE.mm, _STATE.cr3, _STATE.package = found
                return True
        _STATE.engine.shutdown()
        time.sleep(0.5)
    return False


def shutdown() -> None:
    _STATE.engine.shutdown()
    _STATE.cr3 = 0
    _STATE.mm = 0
    _STATE.package = ""


def is_ready() -> bool:
    return _STATE.engine.is_initialized() and _STATE.cr3 != 0


def get_cr3() -> int:
    return _STATE.cr3


def get_detected_package() -> str:
    return _STATE.package


def clear_caches() -> None:
    _STATE.engine.clear_caches()


def get_module_base(module_name: str, index: int = 1) -> int:
    if not is_ready() or not _STATE.mm:
        return 0
    vma = _STATE.engine.read_guest_kernel_u64(_STATE.mm + MM_MMAP_OFFSET) or 0
    hits = 0
    for _ in range(8192):
        if not is_likely_guest_kernel_pointer(vma):
            break
        vm_file = _STATE.engine.read_guest_kernel_u64(vma + VMA_VM_FILE_OFFSET) or 0
        if is_likely_guest_kernel_pointer(vm_file):
            dentry = _STATE.engine.read_guest_kernel_u64(vm_file + FILE_DENTRY_OFFSET) or 0
            if is_likely_guest_kernel_pointer(dentry):
                name_ptr = _STATE.engine.read_guest_kernel_u64(dentry + DENTRY_NAME_STR_PTR_OFFSET) or 0
                name = _read_guest_cstr(name_ptr, 96) if is_likely_guest_kernel_pointer(name_ptr) else ""
                if not name:
                    name = _read_guest_cstr(dentry + DENTRY_INAME_OFFSET, 32)
                if name.lower() == module_name.lower():
                    hits += 1
                    if hits == index:
                        return _STATE.engine.read_guest_kernel_u64(vma + VMA_VM_START_OFFSET) or 0
        vma = _STATE.engine.read_guest_kernel_u64(vma + VMA_VM_NEXT_OFFSET) or 0
    return 0


def raw_read(addr: int, size: int) -> Optional[bytes]:
    if not is_ready() or addr <= 0x1000:
        return None
    if is_likely_guest_kernel_pointer(addr):
        return _STATE.engine.read_guest_kernel(addr, size)
    return _STATE.engine.read_gva(_STATE.cr3, addr, size)


def raw_write(addr: int, data: bytes) -> bool:
    if not is_ready() or addr <= 0x1000 or not data:
        return False
    return _STATE.engine.write_gva(_STATE.cr3, addr, data)


def read_u32(addr: int) -> Optional[int]:
    raw = raw_read(addr, 4)
    return struct.unpack("<I", raw)[0] if raw else None


def read_u64(addr: int) -> Optional[int]:
    raw = raw_read(addr, 8)
    return struct.unpack("<Q", raw)[0] if raw else None


def read_f32(addr: int) -> Optional[float]:
    raw = raw_read(addr, 4)
    return struct.unpack("<f", raw)[0] if raw else None


def write_u32(addr: int, val: int) -> bool:
    return raw_write(addr, struct.pack("<I", val))


def write_f32(addr: int, val: float) -> bool:
    return raw_write(addr, struct.pack("<f", val))
