# FNIRSI FNB58 on Linux

Record voltage and current from a FNIRSI FNB58 USB power meter on a Linux PC, and get a summary: average, median and peak current,
power, mAh and bursts. Compare two recordings to see what a firmware change really does. Handy for measuring what an ESP32 board or another USB device really uses.

- 100 samples per second over the meter's USB PC port
- Needs only Python 3.9 or newer, no extra packages
- Runs without root after a one-time setup
- Uses the standard Linux HID driver and never resets the meter (see [If the meter freezes](#if-the-meter-freezes))

Based on the protocol work of [fnirsi-usb-power-data-logger](https://github.com/baryluk/fnirsi-usb-power-data-logger) by Witold Baryluk
and the freeze fix by Sabitov Kirill; see [Credits](#credits-and-licence). Unofficial project, not affiliated with FNIRSI.

## Setup (once)

```sh
git clone https://github.com/griffhun/fnirsi-fnb58-linux.git
cd fnirsi-fnb58-linux
sudo install -m 0644 udev/70-fnirsi-fnb58.rules /etc/udev/rules.d/
sudo udevadm control --reload
```

The rule gives the user logged in at the computer access to this meter only. Connect the meter **after** installing it, or unplug and
reconnect it. For use over SSH or as a service, use the group variant described in the rule file.

## Connect

```
PC or charger ──► meter input │ FNB58 │ meter output ──► device to measure
PC ◄── data cable ──► PC port of the meter
```

The cable to the PC port must carry data, not only charge. Check that the PC sees the meter:

```sh
lsusb | grep 2e3c:5558
```

## Record

```sh
./record-usb-power.py                              # 60 seconds, file name with date and time
./record-usb-power.py --seconds 300 --output my-device.txt
```

Ctrl+C stops earlier and still gives the summary. Example, an ESP32-C6 board with Wi-Fi on and an
SCD41 CO2 sensor:

```
Samples   6000 (60.0 s)
Voltage   average 4.970 V, lowest 4.910 V, highest 4.989 V
Current   average 44.1 mA, median 31.5 mA, lowest 20.0 mA
          95 % below 124.0 mA, 99 % below 140.5 mA, peak 262.5 mA
Power     average 0.219 W (1.92 kWh per year)
Used      0.736 mAh, 3.652 mWh
Bursts    above 51 mA; base current 30.9 mA
  short   118, typically 10 ms long, typically every 0.41 s
          74.9 mA on average, 2.7% of the time, adds 1.2 mA to the average
  long    12, typically 1170 ms long, typically every 4.78 s
          80.6 mA on average, 23.4% of the time, adds 11.6 mA to the average
```

Summarise an existing recording again, compressed or not. This one is included, so it works without a meter:

```sh
./analyze-usb-power.py examples/esp32-c6-wifi-60s.txt.gz
```

Add `--json` to any of the commands to use the numbers in your own scripts.

## Bursts

The base current is the level the device keeps returning to. Everything clearly above it counts as a burst: short ones (under 200 ms, for
example radio activity) and long ones are listed separately. "Adds ... to the average" shows what you could save there.

In the example, the long bursts come every 4.8 seconds, which matches the 5-second measurement interval of the CO2 sensor. They cause
about a quarter of the average current. Change the limit with `--burst-threshold 45` if it does not fit your device.

## Compare two recordings

```sh
./compare-usb-power.py before.txt after.txt
```

It shows the change in average, peak, base current and bursts, and says whether the average changed by more than it varies by itself.
That check is a rough estimate based on 10-second blocks. Record both under the same conditions, at least 30 seconds each, better 5 minutes.

## File format

One line per sample, separated by spaces, with a header line:

| Column | Meaning |
|---|---|
| `timestamp` | Unix time in seconds, set by the PC |
| `sample_in_packet` | 0 to 3; the meter sends four samples at a time |
| `voltage_V`, `current_A` | Measured values |
| `dp_V`, `dn_V` | Voltage on the USB data lines D+ and D- |
| `temp_C_ema` | Temperature reported by the meter, not smoothed here (the name is kept for compatibility) |
| `energy_Ws`, `capacity_As` | Running totals, calculated by the script. Divide by 3.6 for mWh and mAh |

The columns are the same as in [fnirsi-usb-power-data-logger](https://github.com/baryluk/fnirsi-usb-power-data-logger).

## Reading the results

- **Average current** decides battery life and energy use. Record long enough to include everything the device does.
- **Peak current** is a lower limit. There is one sample every 10 ms, so shorter peaks can be missed. Leave a margin when choosing a regulator.
- **Boards with a linear 3.3 V regulator** draw about the same current on the 3.3 V side as on the 5 V side. The power there is lower:
  measured current × 3.3 V.
- **Development boards** also power LEDs and a USB chip, so a board of your own can use less.
- **Deep sleep currents** of a few µA are too small for this meter. Use a power profiler for those.

## If the meter freezes

Some tools can freeze the FNB58: its screen stops, and commands such as `lsusb` may hang. We had this with a logger that resets the
USB connection at every start; the third start in 25 seconds also locked up the PC's USB driver. Others
[report the same](https://github.com/baryluk/fnirsi-usb-power-data-logger/issues/7).

This recorder therefore sends no USB reset, pauses between commands, and empties the meter's buffer before and after recording.
In our tests, seven short recordings in a row gave no freeze. That is not a guarantee, so:

- Stop with Ctrl+C, never with `kill -9`, and do not unplug the meter during a recording.
- Leave some seconds between recordings.
- If a recording fails, look at the meter's screen before you try again.

To recover:

1. Unplug **all** cables of the meter, so that its screen goes dark. Wait 10 seconds and reconnect it.
2. Run `lsusb`. If it hangs, or the meter does not appear, look at `journalctl -k`.
3. If the log shows `xhci` errors or `blocked for more than 122 seconds`, the USB driver is stuck and the PC needs a restart.

## Other problems

| Message | What to do |
|---|---|
| `No meter found` | Use the PC port and a cable that carries data; check `lsusb` |
| `No permission` | Install the rule, then reconnect the meter. Over SSH, use the group variant |
| `The meter stopped sending data` | See [If the meter freezes](#if-the-meter-freezes) |

## Use with Claude Code (optional)

`skills/measure-usb-power` teaches Claude Code to record safely and to test firmware changes one at a time:

```sh
mkdir -p ~/.claude/skills
ln -s "$PWD/skills/measure-usb-power" ~/.claude/skills/measure-usb-power
```

## Tested with

One FNB58 (USB ID 2e3c:5558) with firmware V1.17, on Manjaro Linux. Reports about other distributions and firmware versions are welcome.
Other FNIRSI meters are not supported.

The tests use a simulated meter, so they need no hardware:

```sh
python3 -m unittest discover tests
```

## Related projects

We have not tested these, except the first one:

- [fnirsi-usb-power-data-logger](https://github.com/baryluk/fnirsi-usb-power-data-logger): the original logger, also for FNB48 and C1
- [OpenFNB58](https://github.com/yeckel/OpenFNB58): client application for the FNB58
- [fnirsi-usb-tool](https://github.com/Randomblock1/fnirsi-usb-tool): logger with a graphical interface
- [usbmeter-utils](https://github.com/didim99/usbmeter-utils): utilities for files from the FNIRSI and WITRN meter software
- [homeassistant-fnb58](https://github.com/ZL1LAC/homeassistant-fnb58): Home Assistant integration over Bluetooth
- [fnirsi-fnb58-firmware-update-tool](https://github.com/dossalab/fnirsi-fnb58-firmware-update-tool): firmware updates on Linux and Mac

## Credits and licence

This project stands on the work of others:

- **[Witold Baryluk (baryluk)](https://github.com/baryluk)** worked out the USB protocol and wrote the original
  [fnirsi-usb-power-data-logger](https://github.com/baryluk/fnirsi-usb-power-data-logger) (MIT licence). The commands, packet layout,
  checksum and file format used here come from it.
- **[didim99](https://github.com/didim99)** added [FNB58 support](https://github.com/baryluk/fnirsi-usb-power-data-logger/pull/4) to that logger.
- **[Sabitov Kirill (sabitov-kirill)](https://github.com/sabitov-kirill)** found that short pauses between the start commands prevent the
  freezes: [pull request 26](https://github.com/baryluk/fnirsi-usb-power-data-logger/pull/26),
  [the patch itself](https://github.com/baryluk/fnirsi-usb-power-data-logger/commit/8b395d35d9399de20078a7c43fcae89215d60a3f).
- **[luismeruje](https://github.com/luismeruje)** added emptying the meter's buffer before exit:
  [pull request 15](https://github.com/baryluk/fnirsi-usb-power-data-logger/pull/15).
- Everyone who described the freezes in [issue 7](https://github.com/baryluk/fnirsi-usb-power-data-logger/issues/7).

The recorder here is a new implementation that combines these findings with the Linux hidraw driver. MIT licence, see [LICENSE](LICENSE).
If you use the original logger, consider the patch above: it is not part of its main version yet (checked 2026-12-31).
