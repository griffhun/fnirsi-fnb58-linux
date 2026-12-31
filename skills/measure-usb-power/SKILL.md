---
name: measure-usb-power
description: Measure the real current and power of a USB-powered device (ESP32 board, sensor, gadget) with a FNIRSI FNB58 meter on Linux, find what uses the energy, and compare firmware versions before and after a change. Use when the user wants to measure consumption, mentions the FNB58, or wants to reduce the power use of firmware.
---

# Measure USB power with the FNB58

The scripts are in the repository that contains this skill, two folders up from the real path of this file:
`REPO=$(realpath <this skill's folder>/../..)` (resolve symbolic links first). Setup and troubleshooting: `$REPO/README.md`.

## Before recording
1. `lsusb | grep 2e3c:5558` must find the meter. The device must be powered through the meter; ask the user to connect it if not.
2. Ask the user whether the meter's screen is updating if anything looks wrong. You cannot see it.

## Commands
- Record: `$REPO/record-usb-power.py --seconds 300 --output <name>.txt --json`. Longer than about 90 s: run it in the background.
- Summarise: `$REPO/analyze-usb-power.py <file> --json`
- Compare: `$REPO/compare-usb-power.py <before> <after> --json`

## Safety rules: the meter can freeze and take the PC's USB driver with it
- One recording at a time, at least 10 s between them. Never start recordings in a tight loop.
- Never use `kill -9` on a recording; Ctrl+C or SIGTERM ends it cleanly.
- After an error: stop. Do not retry before the user has checked the meter's screen. Look at `journalctl -k` for USB errors.
- Never use tools that reset the USB device.

## Measure-and-improve loop
1. Agree on what may change and get permission to flash. Record a baseline of 300 s once the device has settled (at least 1 minute after start).
2. Change **one** thing, flash, wait until the device has settled, and record for the same time under the same conditions.
3. Compare. Trust a difference only if the verdict is `lower` or `higher`; it says nothing about slow changes such as temperature or Wi-Fi quality.
4. Check that the device still does its job, then keep or undo the change. Log setting, average and verdict in the project.

## Reading the result
- `bursts.long.adds_to_average_ma` and `bursts.short.adds_to_average_ma` show how much could be saved there; the rest is base current.
- Match the burst interval with known timers in the firmware before naming a cause. The current alone does not prove it.
- Do not use this meter for µA sleep currents. Peaks shorter than 10 ms can be missed.
- Linear regulator: power on the 3.3 V side is about measured current × 3.3 V.
