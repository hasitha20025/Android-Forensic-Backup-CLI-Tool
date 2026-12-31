# Android USB Backup CLI

A small Python command-line tool that copies shared storage (`/sdcard`) from an Android phone to your PC using Android Debug Bridge (ADB).

It can back up all shared storage or selected top-level folders such as `DCIM`, `Documents`, and `Download`. It does not back up private app data, phone settings, or the Android operating system.

## Requirements

- Python 3.10 or newer
- Android Platform Tools (`adb`) installed and available on your `PATH`
- USB debugging enabled on the phone
- The phone connected over USB, unlocked, and authorized for USB debugging

## Usage

Run the interactive tool:

```bash
python android_backup.py
```

The interactive tool guides you through connecting your phone. If it is not detected, choose **1** to see USB-debugging instructions, then choose **2** to check the connection again. When a phone is ready, use **1** to back up all shared storage or **2** to choose folders.

### Prepare your Android phone

1. Connect the unlocked phone to your PC with a USB cable that supports data.
2. On the phone, open **Settings > About phone** and tap **Build number** seven times. You may need to enter your PIN. Some phones list Build number under **Software information**.
3. Go back to Settings and open **System > Developer options** (the menu names vary by manufacturer).
4. Turn on **USB debugging** and confirm the warning.
5. Run `python android_backup.py`. When the phone asks **Allow USB debugging?**, check that the computer is yours and tap **Allow**.
6. If the phone is still not detected, choose **2** in the CLI to check again.

Only authorize a computer you trust. You can turn USB debugging off in Developer options after the backup.

List connected ADB devices:

```bash
python android_backup.py --list-devices
```

Back up all shared storage:

```bash
python android_backup.py --all --destination ./backups
```

Back up selected folders (repeat `--folder` for more than one):

```bash
python android_backup.py --folder DCIM --folder Documents --destination ./backups
```

Choose a specific device when more than one is connected:

```bash
python android_backup.py --device DEVICE_SERIAL --all
```

Each run creates a timestamped backup directory inside the destination. A folder backup keeps the original top-level folder names under `sdcard/`.

If a device shows as `unauthorized`, unlock it and accept the USB debugging authorization prompt. If it shows as `offline`, reconnect it and try again.

## Tests

Run the standard-library test suite:

```bash
python -m unittest discover -s tests
```
