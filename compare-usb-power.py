#!/usr/bin/env python3
"""Compare two recordings, for example before and after a firmware change."""
import argparse
import json

import usb_power_analysis as analysis

ROWS = [("Average current", "mA", 1, lambda r: r["current_ma"]["average"]),
        ("Median current", "mA", 1, lambda r: r["current_ma"]["median"]),
        ("Peak current", "mA", 1, lambda r: r["current_ma"]["peak"]),
        ("Base current", "mA", 1, lambda r: r["bursts"]["base_ma"]),
        ("Short bursts add", "mA", 1, lambda r: r["bursts"]["short"].get("adds_to_average_ma", 0.0)),
        ("Long bursts add", "mA", 1, lambda r: r["bursts"]["long"].get("adds_to_average_ma", 0.0)),
        ("Average power", "W", 3, lambda r: r["power_w"])]


def compare(before, after):
    """Compare two (volts, milliamps) recordings."""
    results = [analysis.summarize(*recording) for recording in (before, after)]
    averages = [result["current_ma"]["average"] for result in results]
    errors = [analysis.uncertainty(milliamps) for _, milliamps in (before, after)]
    change = averages[1] - averages[0]
    if None in errors:
        margin, verdict = None, "too short to judge"
    else:
        margin = 2 * (errors[0] ** 2 + errors[1] ** 2) ** 0.5
        verdict = "within normal variation" if abs(change) <= margin else "lower" if change < 0 else "higher"
    return {"format_version": 1, "average_change_ma": change,
            "average_change_percent": change / averages[0] * 100 if averages[0] else None,
            "normal_variation_ma": margin, "verdict": verdict, "before": results[0], "after": results[1]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--json", action="store_true", help="print the comparison as JSON")
    args = parser.parse_args()
    try:
        result = compare(analysis.read(args.before), analysis.read(args.after))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Error: {error}")
    if args.json:
        print(json.dumps(analysis.rounded(result), indent=2))
        return

    print(f"{'':18}{'before':>10}{'after':>10}{'change':>10}")
    print(f"{'Recording time':18}{result['before']['duration_s']:>8.0f} s{result['after']['duration_s']:>8.0f} s")
    for name, unit, digits, value in ROWS:
        old, new = value(result["before"]), value(result["after"])
        percent = f"{(new - old) / old:>+9.1%}" if old else ""
        print(f"{name:18}{old:>10.{digits}f}{new:>10.{digits}f}{new - old:>+10.{digits}f} {unit:2}{percent}")
    if result["normal_variation_ma"] is None:
        print("\nToo short to judge: record at least 30 s each, better 5 minutes.")
    elif result["verdict"] == "within normal variation":
        print(f"\nNo clear difference: the average changes by up to about {result['normal_variation_ma']:.1f} mA by itself.")
    else:
        print(f"\nThe average is {result['verdict']}, by more than its normal variation of about {result['normal_variation_ma']:.1f} mA.")


if __name__ == "__main__":
    main()
