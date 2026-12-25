"""Guest Linux/Android kernel offsets and VA->PA helpers for BlueStacks 5."""

LINUX_DIRECT_MAP_BASE = 0xFFFF888000000000
LINUX_DIRECT_MAP_END = 0xFFFFC87FFFFFFFFF
LINUX_LEGACY_DIRECT_MAP_BASE = 0xFFFF880000000000
LINUX_LEGACY_DIRECT_MAP_END = 0xFFFFC7FFFFFFFFFF
LINUX_KERNEL_IMAGE_BASE = 0xFFFFFFFF80000000
LINUX_KERNEL_IMAGE_END = 0xFFFFFFFFFF000000

INIT_TASK = 0xFFFFFFFF822147C0

# GuestTaskStruct offsets
TASK_TASKS_OFFSET = 0x470
TASK_MM_OFFSET = 0x4C0
TASK_PID_OFFSET = 0x570
TASK_TGID_OFFSET = 0x574
TASK_COMM_OFFSET = 0x720

# GuestMmStruct offsets
MM_MMAP_OFFSET = 0x000
MM_PGD_OFFSET = 0x050
MM_ARG_START_OFFSET = 0x138
MM_ARG_END_OFFSET = 0x140

# GuestVmAreaStruct offsets
VMA_VM_START_OFFSET = 0x000
VMA_VM_NEXT_OFFSET = 0x010
VMA_VM_FILE_OFFSET = 0x0A0

# GuestFile / GuestDentry / GuestQstr offsets
FILE_DENTRY_OFFSET = 0x018
DENTRY_PARENT_OFFSET = 0x018
DENTRY_NAME_STR_PTR_OFFSET = 0x028  # d_name.name
DENTRY_NAME_LEN_OFFSET = 0x024      # d_name.len
DENTRY_INAME_OFFSET = 0x038


def is_likely_guest_kernel_pointer(addr: int) -> bool:
    return addr >= 0xFFFF800000000000


def kernel_va_to_pa(kernel_va: int) -> int | None:
    if LINUX_DIRECT_MAP_BASE <= kernel_va <= LINUX_DIRECT_MAP_END:
        return kernel_va - LINUX_DIRECT_MAP_BASE
    if LINUX_LEGACY_DIRECT_MAP_BASE <= kernel_va <= LINUX_LEGACY_DIRECT_MAP_END:
        return kernel_va - LINUX_LEGACY_DIRECT_MAP_BASE
    if LINUX_KERNEL_IMAGE_BASE <= kernel_va <= LINUX_KERNEL_IMAGE_END:
        return kernel_va - LINUX_KERNEL_IMAGE_BASE
    return None


def matches_task_name(task_name: str, package_name: str) -> bool:
    if not package_name:
        return True
    tl = task_name.lower()
    pl = package_name.lower()
    if tl == pl or pl in tl:
        return True
    if pl == "auto":
        return "com.dts.freefire" in tl or "freefire" in tl
    return False
