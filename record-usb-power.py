#!/usr/bin/env python3
"""Record voltage and current from a FNIRSI FNB58 for a fixed time, then print a summary.

Uses the Linux hidraw driver. It never resets the USB device or detaches its driver: doing that can freeze the meter.
"""
import argparse
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

HID_ID = "0003:00002E3C:00005558"  # USB vendor 2e3c, product 5558
SAMPLE_TIME = 0.01  # 100 samples per second, 4 in each packet
KEEP_ALIVE_INTERVAL = 1.0
COMMAND_PAUSE = 0.05  # commands sent without a pause can freeze the meter
HEADER = "timestamp sample_in_packet voltage_V current_A dp_V dn_V temp_C_ema energy_Ws capacity_As"


class MeterError(Exception):
    pass


def checksum(data):
    crc = 0x42
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x39 if crc & 0x80 else crc << 1) & 0xFF
    return crc


def command(code):
    body = bytes([code]) + bytes(61)
    return b"\xaa" + body + bytes([checksum(body)])


def find_meter():
    for entry in sorted(Path("/sys/class/hidraw").glob("hidraw*")):
        if f"HID_ID={HID_ID}" in (entry / "device/uevent").read_text().splitlines():
            return f"/dev/{entry.name}"
    raise MeterError("No meter found. Connect the PC port of the FNB58 with a data cable and check `lsusb`.")


def send(device, code):
    os.write(device, b"\0" + command(code))  # hidraw expects the report number (0) first


def read_packet(device, timeout):
    """Return one packet, or None if nothing arrives in time."""
    if select.select([device], [], [], timeout)[0]:
        return os.read(device, 64)
    return None


def wait_until_quiet(device, quiet_time, limit):
    """Throw away waiting data. The meter can freeze if it still wants to send when nobody reads."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if read_packet(device, quiet_time) is None:
            return True
    return False


def decode(packet):
    """Return four (volt, ampere, D+, D-, temperature) samples."""
    def number(start, size):
        return int.from_bytes(packet[start:start + size], "little")

    return [(number(i, 4) / 1e5, number(i + 4, 4) / 1e5, number(i + 8, 2) / 1e3, number(i + 10, 2) / 1e3,
             number(i + 13, 2) / 10) for i in range(2, 62, 15)]


def record(device, output, seconds, stopped=lambda: False):
    """Write samples to output. Return (samples, damaged packets, meter went quiet)."""
    samples = damaged = 0
    energy = charge = 0.0
    wait_until_quiet(device, 0.3, 3)
    try:
        for code in (0x81, 0x82, 0x82):
            send(device, code)
            time.sleep(COMMAND_PAUSE)
        output.write(HEADER + "\n")
        next_keep_alive = time.monotonic() + KEEP_ALIVE_INTERVAL
        last_data = time.monotonic()
        while samples * SAMPLE_TIME < seconds and not stopped():
            packet = read_packet(device, 0.2)
            now = time.monotonic()
            if packet is None and now - last_data > 3:
                raise MeterError("The meter stopped sending data. If its screen is frozen, unplug all its cables, "
                                 "wait 10 seconds and connect it again. Do not keep retrying.")
            if packet:
                last_data = now
                if len(packet) != 64 or checksum(packet[1:63]) != packet[63]:
                    damaged += 1
                elif packet[1] == 0x04:
                    start = time.time() - 4 * SAMPLE_TIME
                    for i, (volt, ampere, dp, dn, temperature) in enumerate(decode(packet)):
                        energy += volt * ampere * SAMPLE_TIME
                        charge += ampere * SAMPLE_TIME
                        output.write(f"{start + i * SAMPLE_TIME:.3f} {i} {volt:.5f} {ampere:.5f} {dp:.3f} {dn:.3f} "
                                     f"{temperature:.3f} {energy:.6f} {charge:.6f}\n")
                    samples += 4
            if now >= next_keep_alive:
                send(device, 0x83)
                next_keep_alive = now + KEEP_ALIVE_INTERVAL
    finally:
        quiet = wait_until_quiet(device, 1, 10)
    return samples, damaged, quiet


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-s", "--seconds", type=float, default=60, help="recording time (default: 60)")
    parser.add_argument("-o", "--output", type=Path, help="output file (default: usb-power-<date>-<time>.txt)")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be greater than 0")
    path = args.output or Path(time.strftime("usb-power-%Y-%m-%d-%H%M%S.txt"))

    stop_requests = []
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop_requests.append(True))

    samples = 0
    try:
        device = os.open(find_meter(), os.O_RDWR)
        try:
            with path.open("x") as output:
                print(f"Recording {args.seconds:g} s to {path} (Ctrl+C stops earlier)", file=sys.stderr)
                samples, damaged, quiet = record(device, output, args.seconds, lambda: bool(stop_requests))
        finally:
            os.close(device)
    except FileExistsError:
        sys.exit(f"{path} already exists; choose another name")
    except PermissionError as error:
        sys.exit(f"No permission: {error.filename}. For the meter, install the udev rule (see README.md).")
    except (MeterError, OSError) as error:
        sys.exit(f"Error: {error}")
    if damaged:
        print(f"Warning: {damaged} damaged packets were skipped", file=sys.stderr)
    if not quiet:
        print("Warning: the meter was still sending at the end. Check its screen before the next recording.", file=sys.stderr)
    if not samples:
        sys.exit("No samples recorded")
    analyzer = Path(__file__).resolve().parent / "analyze-usb-power.py"
    sys.exit(subprocess.run([sys.executable, str(analyzer), str(path)] + ["--json"] * args.json).returncode)


if __name__ == "__main__":
    main()
