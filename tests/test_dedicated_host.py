import unittest
from unittest import mock

from harness_lab.runtime import host_policy


class DedicatedHostTests(unittest.TestCase):
    def setUp(self):
        processes = self.enterContext(mock.patch.object(host_policy, "subprocess"))
        self.servers = processes.run.return_value
        self.servers.returncode = 1
        self.servers.stdout = ""
        self.nvidia = processes.check_output
        self.nvidia.return_value = ""

    def test_single_device_returned(self):
        self.nvidia.return_value = "GPU-abc123\n"
        self.assertEqual(host_policy.dedicated_device(), "GPU-abc123")

    def test_empty_multiple_or_malformed_devices_rejected(self):
        for output in ("", "GPU-a\nGPU-b\n", "not-a-gpu\n"):
            with self.subTest(output=output), self.assertRaises(RuntimeError):
                self.nvidia.return_value = output
                host_policy.dedicated_device()

    def test_clean_idle(self):
        host_policy.require_dedicated_idle()

    def test_owned_server_and_client_allowed(self):
        self.servers.returncode = 0
        self.servers.stdout = "1234\n"
        self.nvidia.return_value = "1234\n"
        host_policy.require_dedicated_idle(1234)

    def test_failed_process_inspection(self):
        self.servers.returncode = 2
        with self.assertRaises(RuntimeError):
            host_policy.require_dedicated_idle()

    def test_unrelated_server_without_gpu_clients(self):
        self.servers.returncode = 0
        self.servers.stdout = "1234\n"
        with self.assertRaises(RuntimeError):
            host_policy.require_dedicated_idle(9999)

    def test_malformed_or_foreign_compute_pid_rejected(self):
        for output in ("not-a-pid\n", "5678\n", "1234\n5678\n"):
            with self.subTest(output=output), self.assertRaises(RuntimeError):
                self.nvidia.return_value = output
                host_policy.require_dedicated_idle(1234)


if __name__ == "__main__":
    unittest.main()
