#!/usr/bin/env python3
"""Summarise a recording made with record-usb-power.py (plain text or .gz). Needs only Python."""
import argparse
import gzip
from statistics import mean

SAMPLE_TIME = 0.01  # the meter sends 100 samples per second


def read(path):
    """Return voltage (V) and current (mA) lists."""
    volts, milliamps = [], []
    with (gzip.open if path.endswith(".gz") else open)(path, "rt") as lines:
        for line in lines:
            fields = line.split()
            if len(fields) == 9 and fields[0] != "timestamp":
                volts.append(float(fields[2]))
                milliamps.append(float(fields[3]) * 1000)
    return volts, milliamps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording")
    path = parser.parse_args().recording
    volts, milliamps = read(path)
    if not milliamps:
        raise SystemExit(f"No samples in {path}")
    count, ordered = len(milliamps), sorted(milliamps)
    seconds = count * SAMPLE_TIME
    watts = mean(v * i / 1000 for v, i in zip(volts, milliamps))

    def percentile(p):
        return ordered[min(count - 1, int(count * p / 100))]

    print(f"Samples   {count} ({seconds:.1f} s)")
    print(f"Voltage   average {mean(volts):.3f} V, lowest {min(volts):.3f} V, highest {max(volts):.3f} V")
    print(f"Current   average {mean(milliamps):.1f} mA, median {percentile(50):.1f} mA, lowest {ordered[0]:.1f} mA")
    print(f"          95 % below {percentile(95):.1f} mA, 99 % below {percentile(99):.1f} mA, peak {ordered[-1]:.1f} mA")
    print(f"Power     average {watts:.3f} W ({watts * 8.76:.2f} kWh per year)")
    print(f"Used      {mean(milliamps) * seconds / 3600:.3f} mAh, {watts * seconds / 3.6:.3f} mWh")


if __name__ == "__main__":
    main()
