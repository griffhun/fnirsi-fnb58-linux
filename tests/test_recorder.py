"""Tests with a simulated meter; no hardware needed. Run: python3 -m unittest discover tests"""
import importlib.util
import io
import socket
import threading
import time
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("recorder", Path(__file__).parents[1] / "record-usb-power.py")
recorder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recorder)


def packet(kind=4):
    sample = (497000).to_bytes(4, "little") + (4480).to_bytes(4, "little") + bytes(4) + b"\x01" + (284).to_bytes(2, "little")
    body = bytes([kind]) + sample * 4 + b"\0"
    return b"\xaa" + body + bytes([recorder.checksum(body)])


class FakeMeter(threading.Thread):
    """Streams after the start commands, and only for 1.5 s after the last command."""

    def __init__(self, silent=False, damage_first=False):
        super().__init__(daemon=True)
        self.pc, self.meter = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.meter.settimeout(0.04)
        self.silent, self.damage = silent, damage_first
        self.commands = []

    def run(self):
        while True:
            try:
                data = self.meter.recv(100)
                if not data:
                    return
                self.commands.append((time.monotonic(), data))
            except socket.timeout:
                pass
            except OSError:
                return
            if not self.silent and len(self.commands) >= 3 and time.monotonic() - self.commands[-1][0] < 1.5:
                data = packet()
                if self.damage:
                    data, self.damage = data[:-1] + bytes([data[-1] ^ 1]), False
                try:
                    self.meter.send(data)
                except OSError:
                    return


class RecorderTest(unittest.TestCase):
    def run_recorder(self, seconds, stopped=lambda: False, **options):
        meter = FakeMeter(**options)
        meter.start()
        self.addCleanup(meter.meter.close)
        self.addCleanup(meter.pc.close)
        output = io.StringIO()
        return meter, output, recorder.record(meter.pc.fileno(), output, seconds, stopped)

    def test_commands_match_the_known_protocol(self):
        for code, check in ((0x81, 0x8E), (0x82, 0x96), (0x83, 0x9E)):
            self.assertEqual(recorder.command(code), bytes([0xAA, code]) + bytes(61) + bytes([check]))

    def test_records_and_ends_quietly(self):
        meter, output, (samples, damaged, quiet) = self.run_recorder(2)
        self.assertEqual((samples, damaged, quiet), (200, 0, True))
        fields = output.getvalue().splitlines()[1].split()
        self.assertEqual(fields[2:4] + [fields[6]], ["4.97000", "0.04480", "28.400"])
        self.assertEqual([c[1][:3] for c in meter.commands[:4]], [b"\0\xaa\x81", b"\0\xaa\x82", b"\0\xaa\x82", b"\0\xaa\x83"])
        starts = [c[0] for c in meter.commands[:3]]
        self.assertTrue(all(b - a > 0.03 for a, b in zip(starts, starts[1:])))

    def test_stops_early_and_skips_damaged_packets(self):
        end = time.monotonic() + 1
        _, _, (samples, damaged, quiet) = self.run_recorder(60, lambda: time.monotonic() > end, damage_first=True)
        self.assertTrue(0 < samples < 200)
        self.assertEqual((damaged, quiet), (1, True))

    def test_silent_meter_gives_an_error(self):
        with self.assertRaises(recorder.MeterError):
            self.run_recorder(5, silent=True)


if __name__ == "__main__":
    unittest.main()
