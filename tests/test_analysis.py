"""Tests with calculated recordings. Run: python3 -m unittest discover tests"""
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
import usb_power_analysis as analysis  # noqa: E402

spec = importlib.util.spec_from_file_location("comparer", ROOT / "compare-usb-power.py")
comparer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparer)
EXAMPLE = str(ROOT / "examples/esp32-c6-wifi-60s.txt.gz")


def recording(base=30.0, long=80.0, seconds=60):
    """A 1 s burst every 5 s and a 10 ms spike of 100 mA every second in between."""
    current = []
    for i in range(seconds * 100):
        place = i % 500
        current.append(long if place < 100 else 100.0 if place % 100 == 50 else base)
    return [5.0] * len(current), current


class AnalysisTest(unittest.TestCase):
    def test_separates_short_and_long_bursts(self):
        result = analysis.summarize(*recording())
        long, short = result["bursts"]["long"], result["bursts"]["short"]
        self.assertEqual((long["count"], long["median_length_ms"], long["median_interval_s"]), (12, 1000, 5))
        self.assertEqual((short["count"], short["median_length_ms"]), (48, 10))
        self.assertAlmostEqual(long["adds_to_average_ma"], 10)
        self.assertAlmostEqual(30 + 10 + short["adds_to_average_ma"], result["current_ma"]["average"])
        self.assertAlmostEqual(result["power_w"], result["current_ma"]["average"] * 0.005)

    def test_constant_current_has_no_bursts(self):
        bursts = analysis.summarize([5.0] * 6000, [30.0] * 6000)["bursts"]
        self.assertEqual((bursts["short"]["count"], bursts["long"]["count"]), (0, 0))

    def test_compare(self):
        self.assertEqual(comparer.compare(recording(), recording(base=20))["verdict"], "lower")
        self.assertEqual(comparer.compare(recording(), recording(long=120))["verdict"], "higher")
        self.assertEqual(comparer.compare(recording(), recording())["verdict"], "within normal variation")
        self.assertEqual(comparer.compare(recording(), recording(seconds=20))["verdict"], "too short to judge")

    def test_commands_print_valid_json(self):
        for arguments in (["analyze-usb-power.py", EXAMPLE], ["compare-usb-power.py", EXAMPLE, EXAMPLE]):
            out = subprocess.run([sys.executable, str(ROOT / arguments[0]), *arguments[1:], "--json"],
                                 capture_output=True, text=True, check=True).stdout
            self.assertEqual(json.loads(out)["format_version"], 1)


if __name__ == "__main__":
    unittest.main()
