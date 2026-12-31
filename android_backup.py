#!/usr/bin/env python3
"""Back up Android shared storage over ADB."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Device:
    serial: str
    status: str


def parse_devices(output: str) -> list[Device]:
    devices = []
    for line in output.splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 2:
            devices.append(Device(serial=fields[0], status=fields[1]))
    return devices


def safe_folder_name(name: str) -> str:
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise ValueError(f"Invalid top-level folder name: {name!r}")
    return name


def run_adb(adb: str, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [adb, *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(detail or f"ADB command failed with exit code {result.returncode}")
    return result


def connected_devices(adb: str) -> list[Device]:
    result = run_adb(adb, "devices", "-l")
    return parse_devices(result.stdout)


def select_device(devices: list[Device], requested: str | None) -> Device:
    available = [device for device in devices if device.status == "device"]
    if requested:
        for device in available:
            if device.serial == requested:
                return device
        statuses = ", ".join(f"{d.serial} ({d.status})" for d in devices) or "none"
        raise RuntimeError(f"Device {requested!r} is not ready. ADB devices: {statuses}")

    if not available:
        statuses = ", ".join(f"{d.serial} ({d.status})" for d in devices)
        explanation = f" Detected: {statuses}." if statuses else ""
        raise RuntimeError(
            "No authorized Android device found. Connect the phone, enable USB debugging, "
            f"and accept its authorization prompt.{explanation}"
        )
    if len(available) == 1:
        return available[0]

    print("Connected devices:")
    for index, device in enumerate(available, start=1):
        print(f"  {index}. {device.serial}")
    while True:
        answer = input("Select device number: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(available):
            return available[int(answer) - 1]
        print(f"Enter a number from 1 to {len(available)}.")


def show_phone_setup_guide() -> None:
    print(
        "\nEnable USB debugging on your Android phone:\n"
        "  1. Unlock the phone and connect it to this PC with a USB data cable.\n"
        "  2. On the phone, open Settings > About phone.\n"
        "  3. Tap Build number seven times. Enter your PIN if asked.\n"
        "     (Some phones place Build number under Software information.)\n"
        "  4. Go back to Settings > System > Developer options.\n"
        "     The menu name may differ by phone manufacturer.\n"
        "  5. Turn on USB debugging and confirm the warning on the phone.\n"
        "  6. Keep the phone unlocked. When 'Allow USB debugging?' appears,\n"
        "     check the computer identity and tap Allow.\n"
        "\nOnly authorize a computer you trust. You can turn USB debugging off\n"
        "again in Developer options after the backup.\n"
    )


def select_device_with_guidance(adb: str, requested: str | None) -> Device | None:
    devices = connected_devices(adb)
    while True:
        available = [device for device in devices if device.status == "device"]
        if requested:
            matching = next((device for device in devices if device.serial == requested), None)
            if matching and matching.status == "device":
                return matching
            if not matching and available:
                return select_device(devices, requested)
        elif available:
            return select_device(devices, None)

        print("\nNo authorized Android phone is ready.")
        if devices:
            for device in devices:
                if device.status == "unauthorized":
                    print(
                        f"  {device.serial}: unlock the phone and approve the "
                        "'Allow USB debugging?' prompt."
                    )
                elif device.status == "offline":
                    print(f"  {device.serial}: reconnect the USB cable and try again.")
                else:
                    print(f"  {device.serial}: status is {device.status}.")
        else:
            print("  No phone detected. Check the USB data cable and USB debugging setting.")
        if requested and not any(device.serial == requested for device in devices):
            print(f"  Waiting for requested device: {requested}")

        print("\nChoose an option:")
        print("  1. Show step-by-step phone setup instructions")
        print("  2. Check for the phone again")
        print("  3. Exit")
        choice = input("Enter 1, 2, or 3: ").strip()
        if choice == "1":
            show_phone_setup_guide()
        elif choice == "2":
            print("Checking ADB connection...")
            devices = connected_devices(adb)
        elif choice == "3":
            print("Setup cancelled.")
            return None
        else:
            print("Please enter 1, 2, or 3.")


def list_remote_folders(adb: str, serial: str) -> list[str]:
    result = run_adb(adb, "-s", serial, "shell", "ls", "-1F", "/sdcard")
    return [
        entry[:-1]
        for entry in (line.strip() for line in result.stdout.splitlines())
        if entry.endswith("/") and entry[:-1] not in {"", ".", ".."}
    ]


def choose_folders(folders: list[str]) -> list[str]:
    if not folders:
        raise RuntimeError("No folders were found in /sdcard.")
    print("Folders in /sdcard:")
    for index, folder in enumerate(folders, start=1):
        print(f"  {index}. {folder}")
    while True:
        answer = input("Select folder numbers separated by commas: ").strip()
        try:
            indexes = [int(value.strip()) for value in answer.split(",")]
            if not indexes or any(index < 1 or index > len(folders) for index in indexes):
                raise ValueError
            return list(dict.fromkeys(folders[index - 1] for index in indexes))
        except ValueError:
            print(f"Enter one or more numbers from 1 to {len(folders)}, separated by commas.")


def choose_backup_scope(adb: str, serial: str) -> list[str] | None:
    print("\nWhat would you like to back up?")
    print("  1. All shared storage on the phone")
    print("  2. Choose specific folders")
    while True:
        choice = input("Enter 1 or 2: ").strip()
        if choice == "1":
            return None
        if choice == "2":
            return choose_folders(list_remote_folders(adb, serial))
        print("Please enter 1 or 2.")


def choose_destination() -> Path:
    print("\nWhere should the backup be saved on this PC?")
    print("  1. Use the default folder: ./android-backups")
    print("  2. Enter a different folder")
    while True:
        choice = input("Enter 1 or 2: ").strip()
        if choice == "1":
            return Path("android-backups")
        if choice == "2":
            while True:
                path = input("Enter the destination path: ").strip()
                if path:
                    return Path(path)
                print("The destination path cannot be empty.")
        print("Please enter 1 or 2.")


def make_backup_directory(destination: Path, serial: str) -> Path:
    safe_serial = re.sub(r"[^A-Za-z0-9._-]", "_", serial)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = destination.expanduser().resolve() / f"{safe_serial}_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    return backup_dir


def perform_backup(adb: str, device: Device, destination: Path, folders: list[str] | None) -> int:
    backup_dir = make_backup_directory(destination, device.serial)
    sdcard_dir = backup_dir / "sdcard"
    sdcard_dir.mkdir()
    if folders is None:
        transfers = [("/sdcard", sdcard_dir)]
    else:
        transfers = [
            (f"/sdcard/{safe_folder_name(folder)}", sdcard_dir / folder)
            for folder in folders
        ]

    print(f"Backing up from {device.serial} to {backup_dir}")
    failed = []
    for remote_path, local_path in transfers:
        print(f"\nCopying {remote_path} ...")
        result = subprocess.run(
            [adb, "-s", device.serial, "pull", remote_path, str(local_path)],
            check=False,
        )
        if result.returncode:
            print(
                f"Failed to copy {remote_path} (ADB exit code {result.returncode}).",
                file=sys.stderr,
            )
            failed.append(remote_path)
    if failed:
        print(
            f"\nBackup incomplete. Partial files, if any, are in {backup_dir}",
            file=sys.stderr,
        )
        return 1
    print(f"\nBackup complete: {backup_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Back up Android shared storage (/sdcard) to this computer using ADB."
    )
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--all", action="store_true", help="back up all of /sdcard")
    scope.add_argument(
        "--folder",
        action="append",
        metavar="NAME",
        help="back up a top-level /sdcard folder; repeat to select multiple",
    )
    parser.add_argument("--device", help="ADB device serial (needed only when choosing among devices)")
    parser.add_argument(
        "--destination",
        type=Path,
        help="parent directory for timestamped backups (default: ./android-backups)",
    )
    parser.add_argument("--list-devices", action="store_true", help="show ADB devices and exit")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    adb = shutil.which("adb")
    if not adb:
        print(
            "ADB was not found. Install Android Platform Tools and add adb to your PATH.",
            file=sys.stderr,
        )
        return 1

    try:
        if args.list_devices:
            devices = connected_devices(adb)
            if not devices:
                print("No ADB devices found.")
            for device in devices:
                print(f"{device.serial}\t{device.status}")
            return 0

        device = select_device_with_guidance(adb, args.device)
        if device is None:
            return 0
        folders = args.folder
        if folders is None and not args.all:
            folders = choose_backup_scope(adb, device.serial)
        if folders is not None:
            folders = [safe_folder_name(folder) for folder in folders]

        destination = args.destination or choose_destination()
        return perform_backup(adb, device, destination, folders)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nBackup cancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
