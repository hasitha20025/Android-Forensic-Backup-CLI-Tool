from subprocess import CompletedProcess
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from android_backup import (
    Device,
    list_remote_folders,
    parse_devices,
    safe_folder_name,
    select_device,
    select_device_with_guidance,
)


class ParseDevicesTests(unittest.TestCase):
    def test_parses_device_states_and_ignores_header(self):
        output = (
            "List of devices attached\n"
            "device-123 device product:phone model:Phone\n"
            "device-456 unauthorized usb:1-1\n"
            "device-789 offline\n"
        )

        self.assertEqual(
            parse_devices(output),
            [
                Device("device-123", "device"),
                Device("device-456", "unauthorized"),
                Device("device-789", "offline"),
            ],
        )

    def test_selects_requested_authorized_device(self):
        devices = [Device("one", "device"), Device("two", "device")]

        self.assertEqual(select_device(devices, "two"), Device("two", "device"))

    def test_rejects_unavailable_requested_device(self):
        with self.assertRaisesRegex(RuntimeError, "not ready"):
            select_device([Device("one", "unauthorized")], "one")


class DeviceGuidanceTests(unittest.TestCase):
    def test_option_two_rechecks_until_device_is_authorized(self):
        device = Device("phone", "device")
        with (
            patch(
                "android_backup.connected_devices",
                side_effect=[[], [Device("phone", "unauthorized")], [device]],
            ) as get_devices,
            patch("builtins.input", side_effect=["2", "2"]),
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(select_device_with_guidance("adb", None), device)

        self.assertEqual(get_devices.call_count, 3)

    def test_option_one_shows_phone_setup_instructions(self):
        with (
            patch("android_backup.connected_devices", return_value=[]),
            patch("builtins.input", side_effect=["1", "3"]),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertIsNone(select_device_with_guidance("adb", None))

        self.assertIn("Build number", output.getvalue())


class SafeFolderNameTests(unittest.TestCase):
    def test_accepts_top_level_folder(self):
        self.assertEqual(safe_folder_name("Download"), "Download")

    def test_rejects_paths_and_traversal(self):
        for name in ("", ".", "..", "../private", "DCIM/photos", r"DCIM\\photos"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_folder_name(name)


class ListRemoteFoldersTests(unittest.TestCase):
    def test_lists_directories_and_ignores_files(self):
        with patch(
            "android_backup.run_adb",
            return_value=CompletedProcess(
                args=[],
                returncode=0,
                stdout="Alarms/\nDCIM/\nnotes.txt\n",
                stderr="",
            ),
        ):
            self.assertEqual(list_remote_folders("adb", "device"), ["Alarms", "DCIM"])


if __name__ == "__main__":
    unittest.main()
