#!/usr/bin/env python3
"""Summarise a recording made with record-usb-power.py (plain text or .gz)."""
import argparse
import json

import usb_power_analysis as analysis


def print_burst_group(name, group):
    if not group["count"]:
        print(f"{name}none")
        return
    interval = group["median_interval_s"]
    every = f", typically every {interval:.2f} s" if interval is not None else ""
    print(f"{name}{group['count']}, typically {group['median_length_ms']:.0f} ms long{every}")
    print(f"          {group['average_ma']:.1f} mA on average, {group['share_of_time']:.1%} of the time, "
          f"adds {group['adds_to_average_ma']:.1f} mA to the average")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument("--burst-threshold", type=float, metavar="MA",
                        help="count current from this value as a burst (default: base current + 50 %%, at least + 20 mA)")
    args = parser.parse_args()
    try:
        result = analysis.summarize(*analysis.read(args.recording), args.burst_threshold)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Error: {error}")
    if args.json:
        print(json.dumps(analysis.rounded(result), indent=2))
        return

    voltage, current, bursts = result["voltage_v"], result["current_ma"], result["bursts"]
    print(f"Samples   {result['samples']} ({result['duration_s']:.1f} s)")
    print(f"Voltage   average {voltage['average']:.3f} V, lowest {voltage['lowest']:.3f} V, highest {voltage['highest']:.3f} V")
    print(f"Current   average {current['average']:.1f} mA, median {current['median']:.1f} mA, lowest {current['lowest']:.1f} mA")
    print(f"          95 % below {current['p95']:.1f} mA, 99 % below {current['p99']:.1f} mA, peak {current['peak']:.1f} mA")
    print(f"Power     average {result['power_w']:.3f} W ({result['power_w'] * 8.76:.2f} kWh per year)")
    print(f"Used      {result['charge_mah']:.3f} mAh, {result['energy_mwh']:.3f} mWh")
    print(f"Bursts    above {bursts['threshold_ma']:.0f} mA; base current {bursts['base_ma']:.1f} mA")
    print_burst_group("  short   ", bursts["short"])
    print_burst_group("  long    ", bursts["long"])


if __name__ == "__main__":
    main()
