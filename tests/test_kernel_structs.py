import unittest

from bluestacks_rpm_wpm.kernel_structs import (
    INIT_TASK,
    LINUX_DIRECT_MAP_BASE,
    LINUX_KERNEL_IMAGE_BASE,
    kernel_va_to_pa,
    matches_task_name,
)


class TestKernelStructs(unittest.TestCase):
    def test_kernel_va_to_pa(self) -> None:
        self.assertEqual(kernel_va_to_pa(LINUX_DIRECT_MAP_BASE + 0x1234), 0x1234)
        self.assertEqual(kernel_va_to_pa(INIT_TASK), INIT_TASK - LINUX_KERNEL_IMAGE_BASE)
        self.assertIsNone(kernel_va_to_pa(0x7FF00000))

    def test_matches_task_name(self) -> None:
        self.assertTrue(matches_task_name("com.dts.freefireth", "auto"))
        self.assertTrue(matches_task_name("com.dts.freefiremax", "com.dts.freefiremax"))
        self.assertFalse(matches_task_name("system_server", "com.dts.freefireth"))


if __name__ == "__main__":
    unittest.main()
