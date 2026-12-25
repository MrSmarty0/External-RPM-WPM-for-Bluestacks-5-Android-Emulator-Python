"""Pure ctypes Win32 MemoryEngine for BlueStacks 5 (HD-Player.exe)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import struct
from typing import Dict, Optional

from .kernel_structs import kernel_va_to_pa

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
MEM_COMMIT = 0x1000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READWRITE = 0x40

# VM / Range / Page constants
VM_CPU_COUNT = 0x3C
VM_READ_COUNTER = 0x10AFF0
VM_DIRECT_RAM_WINDOW = 0x104000
VM_DIRECT_RAM_TAG = 0x106000
VM_RAM_RANGE_MODE = 0x106019
VM_RANGE_CACHE = 0x106050
VM_RANGE_TREE_ROOT = 0x106098
VM_MMIO2_TABLE = 0x1060B0
VM_CHUNK_CACHE = 0x106860
VM_CHUNK_TREE_ROOT = 0x106C60
VM_PAGE_MAP_CACHE = 0x106C80
VM_CPU_ARRAY = 0x11FE00
EXPECTED_PVCPU_DELTA = 0x120000

RANGE_START = 0x0
RANGE_SIZE = 0x8
RANGE_HOST_BASE = 0x30
RANGE_LEFT = 0x50
RANGE_RIGHT = 0x58
RANGE_PAGE_DESC_TABLE = 0x70
RANGE_PAGE_DESC_STRIDE = 0x10
PAGE_DESC_STATE = 0x0
PAGE_DESC_INFO = 0x8

CHUNK_NODE_LEFT = 0x0
CHUNK_NODE_RIGHT = 0x8
CHUNK_NODE_KEY = 0x10
CHUNK_HOST_BASE = 0x28
MMIO_RANGE_HOST_BASE = 0x70
PAGE_MAP_CACHE_STRIDE = 0x20
PAGE_MAP_CACHED_TAG = 0x0
PAGE_MAP_HOST_BASE = 0x18

PAGE_SIZE = 0x1000
PAGE_MASK = ~0xFFF & 0xFFFFFFFFFFFFFFFF
PAGE_OFFSET_MASK = 0xFFF
LONG_MODE_PAGE_FRAME_MASK = 0x000FFFFFFFFFF000
LARGE_PAGE_MASK = 0x000FFFFFFFE00000
USER_POINTER_MIN = 0x10000
USER_POINTER_MAX = 0x00007FFFFFFFFFFF


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wt.DWORD),
        ("PartitionId", wt.WORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wt.DWORD),
        ("Protect", wt.DWORD),
        ("Type", wt.DWORD),
    ]


def _is_user_ptr(val: int) -> bool:
    return USER_POINTER_MIN <= val < USER_POINTER_MAX


class MemoryEngine:
    def __init__(self) -> None:
        self.handle: Optional[int] = None
        self.pid: int = 0
        self.pvm: int = 0
        self._gva_phys_cache: Dict[tuple[int, int], int] = {}
        self._phys_host_cache: Dict[int, int] = {}

    def clear_caches(self) -> None:
        self._gva_phys_cache.clear()
        self._phys_host_cache.clear()

    def shutdown(self) -> None:
        if self.handle:
            kernel32.CloseHandle(wt.HANDLE(self.handle))
        self.handle = None
        self.pid = 0
        self.pvm = 0
        self.clear_caches()

    def is_initialized(self) -> bool:
        return bool(self.handle and self.pvm)

    @staticmethod
    def find_process_id(target_name: str = "HD-Player.exe") -> int:
        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == -1:
            return 0
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if not kernel32.Process32FirstW(wt.HANDLE(snap), ctypes.byref(entry)):
                return 0
            while True:
                if entry.szExeFile.lower() == target_name.lower():
                    return int(entry.th32ProcessID)
                if not kernel32.Process32NextW(wt.HANDLE(snap), ctypes.byref(entry)):
                    break
            return 0
        finally:
            kernel32.CloseHandle(wt.HANDLE(snap))

    def initialize(self, process_name: str = "HD-Player.exe") -> bool:
        self.shutdown()
        pid = self.find_process_id(process_name)
        if not pid:
            return False

        access = (
            PROCESS_QUERY_INFORMATION
            | PROCESS_VM_READ
            | PROCESS_VM_WRITE
            | PROCESS_VM_OPERATION
        )
        h = kernel32.OpenProcess(access, False, pid)
        if not h:
            return False

        self.handle = h
        self.pid = pid
        self.pvm = self._locate_pvm()
        if not self.pvm:
            self.shutdown()
            return False
        return True

    def read_host(self, addr: int, size: int) -> Optional[bytes]:
        if not self.handle or not _is_user_ptr(addr) or size <= 0:
            return None
        buf = (ctypes.c_ubyte * size)()
        read_bytes = ctypes.c_size_t(0)
        ok = kernel32.ReadProcessMemory(
            wt.HANDLE(self.handle),
            ctypes.c_void_p(addr),
            buf,
            size,
            ctypes.byref(read_bytes),
        )
        if not ok or read_bytes.value != size:
            return None
        return bytes(buf)

    def write_host(self, addr: int, data: bytes) -> bool:
        if not self.handle or not _is_user_ptr(addr) or not data:
            return False
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        written = ctypes.c_size_t(0)
        ok = kernel32.WriteProcessMemory(
            wt.HANDLE(self.handle),
            ctypes.c_void_p(addr),
            buf,
            len(data),
            ctypes.byref(written),
        )
        return bool(ok and written.value == len(data))

    def read_host_u64(self, addr: int) -> Optional[int]:
        raw = self.read_host(addr, 8)
        return struct.unpack("<Q", raw)[0] if raw else None

    def read_host_u32(self, addr: int) -> Optional[int]:
        raw = self.read_host(addr, 4)
        return struct.unpack("<I", raw)[0] if raw else None

    def read_host_u8(self, addr: int) -> Optional[int]:
        raw = self.read_host(addr, 1)
        return raw[0] if raw else None

    def _locate_pvm(self) -> int:
        mbi = MEMORY_BASIC_INFORMATION()
        mbi_size = ctypes.sizeof(mbi)
        addr = 0
        while kernel32.VirtualQueryEx(
            wt.HANDLE(self.handle),
            ctypes.c_void_p(addr),
            ctypes.byref(mbi),
            mbi_size,
        ) == mbi_size:
            prot = mbi.Protect & 0xFF
            if (
                mbi.State == MEM_COMMIT
                and prot in (PAGE_READWRITE, PAGE_EXECUTE_READWRITE)
                and mbi.RegionSize >= 128 * 1024
            ):
                cand = int(mbi.BaseAddress or 0)
                cpu_count = self.read_host_u32(cand + VM_CPU_COUNT)
                cpu0 = self.read_host_u64(cand + VM_CPU_ARRAY)
                if (
                    cpu_count is not None
                    and 1 <= cpu_count <= 8
                    and cpu0 == cand + EXPECTED_PVCPU_DELTA
                ):
                    for off in (VM_READ_COUNTER, 0x10AF60, 0x10AF40):
                        rc = self.read_host_u64(cand + off)
                        if rc is not None and 0 < rc <= 1_000_000_000_000:
                            return cand
            nxt = (mbi.BaseAddress or 0) + mbi.RegionSize
            if nxt <= addr:
                break
            addr = nxt
        return 0

    def _find_physical_range(self, guest_phys: int) -> Optional[int]:
        slot = (guest_phys >> 20) & 0x7
        cached = self.read_host_u64(self.pvm + VM_RANGE_CACHE + slot * 8)
        if cached and _is_user_ptr(cached):
            start = self.read_host_u64(cached + RANGE_START)
            size = self.read_host_u64(cached + RANGE_SIZE)
            if start is not None and size is not None and start <= guest_phys < start + size:
                return cached

        node = self.read_host_u64(self.pvm + VM_RANGE_TREE_ROOT)
        for _ in range(64):
            if not node or not _is_user_ptr(node):
                break
            start = self.read_host_u64(node + RANGE_START)
            size = self.read_host_u64(node + RANGE_SIZE)
            if start is None or size is None:
                break
            if guest_phys < start:
                node = self.read_host_u64(node + RANGE_LEFT)
            elif guest_phys >= start + size:
                node = self.read_host_u64(node + RANGE_RIGHT)
            else:
                return node
        return None

    def _find_chunk_host(self, chunk_id: int) -> Optional[int]:
        slot = chunk_id & 0x3F
        node = self.read_host_u64(self.pvm + VM_CHUNK_CACHE + slot * 8)
        if node and _is_user_ptr(node):
            key = self.read_host_u32(node + CHUNK_NODE_KEY)
            if key == chunk_id:
                return self.read_host_u64(node + CHUNK_HOST_BASE)

        node = self.read_host_u64(self.pvm + VM_CHUNK_TREE_ROOT)
        for _ in range(64):
            if not node or not _is_user_ptr(node):
                break
            key = self.read_host_u32(node + CHUNK_NODE_KEY)
            if key is None:
                break
            if chunk_id < key:
                node = self.read_host_u64(node + CHUNK_NODE_LEFT)
            elif chunk_id > key:
                node = self.read_host_u64(node + CHUNK_NODE_RIGHT)
            else:
                return self.read_host_u64(node + CHUNK_HOST_BASE)
        return None

    def map_physical_to_host(self, guest_phys: int) -> Optional[int]:
        page = guest_phys & PAGE_MASK
        cached = self._phys_host_cache.get(page)
        if cached is not None:
            return cached | (guest_phys & PAGE_OFFSET_MASK)

        slot = (guest_phys >> 12) & 0xFF
        entry = self.pvm + VM_PAGE_MAP_CACHE + slot * PAGE_MAP_CACHE_STRIDE
        tag = self.read_host_u64(entry + PAGE_MAP_CACHED_TAG)
        hbase = self.read_host_u64(entry + PAGE_MAP_HOST_BASE)
        if tag == page and hbase and _is_user_ptr(hbase):
            self._phys_host_cache[page] = hbase
            return hbase | (guest_phys & PAGE_OFFSET_MASK)

        rng = self._find_physical_range(guest_phys)
        if not rng:
            return None
        rstart = self.read_host_u64(rng + RANGE_START)
        if rstart is None:
            return None
        pidx = (guest_phys - rstart) >> 12
        desc = rng + RANGE_PAGE_DESC_TABLE + pidx * RANGE_PAGE_DESC_STRIDE
        state = self.read_host_u64(desc + PAGE_DESC_STATE)
        info = self.read_host_u32(desc + PAGE_DESC_INFO)
        if state is None or info is None:
            return None

        pclass = (state >> 51) & 0x7
        kind = (state >> 48) & 0x3
        rmode = self.read_host_u8(self.pvm + VM_RAM_RANGE_MODE) or 0

        base = None
        if pclass not in (2, 3) and rmode != 0:
            rhb = self.read_host_u64(rng + RANGE_HOST_BASE)
            if rhb and _is_user_ptr(rhb):
                base = rhb + ((guest_phys - rstart) & PAGE_MASK)
        elif kind == 0:
            base = self.pvm + VM_DIRECT_RAM_WINDOW
        elif pclass in (2, 3):
            mmio_id = info >> 24
            mmio_page = info & 0x00FFFFFF
            mr = self.read_host_u64(self.pvm + VM_MMIO2_TABLE + mmio_id * 8)
            if mr and _is_user_ptr(mr):
                hb = self.read_host_u64(mr + MMIO_RANGE_HOST_BASE)
                if hb and _is_user_ptr(hb):
                    base = hb + (mmio_page << 12)
        else:
            chunk_id = info >> 9
            page_in_chunk = info & 0x1FF
            if chunk_id != 0:
                chb = self._find_chunk_host(chunk_id)
                if chb and _is_user_ptr(chb):
                    base = chb + (page_in_chunk << 12)

        if base is not None:
            self._phys_host_cache[page] = base
            return base | (guest_phys & PAGE_OFFSET_MASK)
        return None

    def read_guest_physical(self, guest_phys: int, size: int) -> Optional[bytes]:
        out = bytearray()
        copied = 0
        while copied < size:
            cur = guest_phys + copied
            chunk = min(size - copied, PAGE_SIZE - (cur & PAGE_OFFSET_MASK))
            haddr = self.map_physical_to_host(cur)
            if not haddr:
                return None
            part = self.read_host(haddr, chunk)
            if part is None:
                return None
            out.extend(part)
            copied += chunk
        return bytes(out)

    def write_guest_physical(self, guest_phys: int, data: bytes) -> bool:
        copied = 0
        size = len(data)
        while copied < size:
            cur = guest_phys + copied
            chunk = min(size - copied, PAGE_SIZE - (cur & PAGE_OFFSET_MASK))
            haddr = self.map_physical_to_host(cur)
            if not haddr:
                return False
            if not self.write_host(haddr, data[copied : copied + chunk]):
                return False
            copied += chunk
        return True

    def read_guest_kernel(self, kernel_va: int, size: int) -> Optional[bytes]:
        pa = kernel_va_to_pa(kernel_va)
        return self.read_guest_physical(pa, size) if pa is not None else None

    def read_guest_kernel_u64(self, kernel_va: int) -> Optional[int]:
        raw = self.read_guest_kernel(kernel_va, 8)
        return struct.unpack("<Q", raw)[0] if raw else None

    def read_guest_kernel_u32(self, kernel_va: int) -> Optional[int]:
        raw = self.read_guest_kernel(kernel_va, 4)
        return struct.unpack("<I", raw)[0] if raw else None

    def translate_guest_va(self, guest_cr3: int, guest_va: int) -> Optional[int]:
        canon = guest_va >> 47
        if canon not in (0, 0x1FFFF):
            return None
        key = (guest_cr3, guest_va & PAGE_MASK)
        cached = self._gva_phys_cache.get(key)
        if cached is not None:
            return cached | (guest_va & PAGE_OFFSET_MASK)

        def read_phys_u64(pa: int) -> Optional[int]:
            raw = self.read_guest_physical(pa, 8)
            return struct.unpack("<Q", raw)[0] if raw else None

        pml4e = read_phys_u64((guest_cr3 & LONG_MODE_PAGE_FRAME_MASK) + ((guest_va >> 39) & 0x1FF) * 8)
        if not pml4e or (pml4e & 1) == 0:
            return None
        pdpte = read_phys_u64((pml4e & LONG_MODE_PAGE_FRAME_MASK) + ((guest_va >> 30) & 0x1FF) * 8)
        if not pdpte or (pdpte & 1) == 0:
            return None
        if pdpte & (1 << 7):
            res = (pdpte & LARGE_PAGE_MASK) | (guest_va & 0x3FFFFFFF)
            self._gva_phys_cache[key] = res & PAGE_MASK
            return res
        pde = read_phys_u64((pdpte & LONG_MODE_PAGE_FRAME_MASK) + ((guest_va >> 21) & 0x1FF) * 8)
        if not pde or (pde & 1) == 0:
            return None
        if pde & (1 << 7):
            res = (pde & LARGE_PAGE_MASK) | (guest_va & 0x1FFFFF)
            self._gva_phys_cache[key] = res & PAGE_MASK
            return res
        pte = read_phys_u64((pde & LONG_MODE_PAGE_FRAME_MASK) + ((guest_va >> 12) & 0x1FF) * 8)
        if not pte or (pte & 1) == 0:
            return None
        res = (pte & LONG_MODE_PAGE_FRAME_MASK) | (guest_va & PAGE_OFFSET_MASK)
        self._gva_phys_cache[key] = res & PAGE_MASK
        return res

    def read_gva(self, guest_cr3: int, guest_va: int, size: int) -> Optional[bytes]:
        out = bytearray()
        copied = 0
        while copied < size:
            cur = guest_va + copied
            chunk = min(size - copied, PAGE_SIZE - (cur & PAGE_OFFSET_MASK))
            pa = self.translate_guest_va(guest_cr3, cur)
            if pa is None:
                return None
            part = self.read_guest_physical(pa, chunk)
            if part is None:
                return None
            out.extend(part)
            copied += chunk
        return bytes(out)

    def write_gva(self, guest_cr3: int, guest_va: int, data: bytes) -> bool:
        copied = 0
        size = len(data)
        while copied < size:
            cur = guest_va + copied
            chunk = min(size - copied, PAGE_SIZE - (cur & PAGE_OFFSET_MASK))
            pa = self.translate_guest_va(guest_cr3, cur)
            if pa is None:
                return False
            if not self.write_guest_physical(pa, data[copied : copied + chunk]):
                return False
            copied += chunk
        return True
