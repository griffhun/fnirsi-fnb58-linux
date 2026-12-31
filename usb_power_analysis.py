"""Reading and summarising recordings; shared by the command-line scripts. Needs only the Python standard library."""
import gzip
from statistics import mean, median, stdev

SAMPLE_TIME = 0.01  # the meter sends 100 samples per second
BLOCK_SAMPLES = 1000  # 10 s blocks, used to see how much the average varies by itself
MERGE_GAP = 3  # dips shorter than 30 ms do not split a burst
LONG_BURST = 20  # bursts of 200 ms or more are reported separately from short ones


def read(path):
    """Return voltage (V) and current (mA) lists from a recording, plain text or .gz."""
    volts, milliamps = [], []
    with (gzip.open if str(path).endswith(".gz") else open)(path, "rt") as lines:
        for line in lines:
            fields = line.split()
            if len(fields) == 9 and fields[0] != "timestamp":
                volts.append(float(fields[2]))
                milliamps.append(float(fields[3]) * 1000)
    if not milliamps:
        raise ValueError(f"No samples in {path}")
    return volts, milliamps


def percentile(ordered, p):
    return ordered[min(len(ordered) - 1, int(len(ordered) * p / 100))]


def find_bursts(milliamps, threshold):
    """Return (start, end) sample positions where the current is at or above the threshold."""
    bursts = []
    for i, value in enumerate(milliamps):
        if value >= threshold:
            if bursts and i - bursts[-1][1] < MERGE_GAP:
                bursts[-1][1] = i + 1
            else:
                bursts.append([i, i + 1])
    return bursts


def describe_group(milliamps, bursts, base):
    if not bursts:
        return {"count": 0}
    inside = [value for start, end in bursts for value in milliamps[start:end]]
    starts = [start for start, _ in bursts]
    return {
        "count": len(bursts),
        "median_length_ms": median(end - start for start, end in bursts) * SAMPLE_TIME * 1000,
        "median_interval_s": median(b - a for a, b in zip(starts, starts[1:])) * SAMPLE_TIME if len(starts) > 1 else None,
        "average_ma": mean(inside),
        "share_of_time": len(inside) / len(milliamps),
        "adds_to_average_ma": sum(value - base for value in inside) / len(milliamps),
    }


def describe_bursts(milliamps, threshold=None):
    """Find bursts above the base current, the level that 20 % of the samples stay below."""
    base = percentile(sorted(milliamps), 20)
    if threshold is None:
        threshold = base + max(20, base / 2)
    bursts = find_bursts(milliamps, threshold)
    return {
        "base_ma": base,
        "threshold_ma": threshold,
        "short": describe_group(milliamps, [b for b in bursts if b[1] - b[0] < LONG_BURST], base),
        "long": describe_group(milliamps, [b for b in bursts if b[1] - b[0] >= LONG_BURST], base),
    }


def summarize(volts, milliamps, burst_threshold=None):
    ordered = sorted(milliamps)
    seconds = len(milliamps) * SAMPLE_TIME
    watts = mean(v * i / 1000 for v, i in zip(volts, milliamps))
    return {
        "format_version": 1,
        "samples": len(milliamps),
        "duration_s": seconds,
        "voltage_v": {"average": mean(volts), "lowest": min(volts), "highest": max(volts)},
        "current_ma": {"average": mean(milliamps), "median": percentile(ordered, 50), "lowest": ordered[0],
                       "p95": percentile(ordered, 95), "p99": percentile(ordered, 99), "peak": ordered[-1]},
        "power_w": watts,
        "charge_mah": mean(milliamps) * seconds / 3600,
        "energy_mwh": watts * seconds / 3.6,
        "bursts": describe_bursts(milliamps, burst_threshold),
    }


def uncertainty(milliamps):
    """Rough uncertainty (mA) of the average, from how much 10 s blocks differ. None if shorter than 30 s."""
    blocks = [mean(milliamps[i:i + BLOCK_SAMPLES])
              for i in range(0, len(milliamps) - BLOCK_SAMPLES + 1, BLOCK_SAMPLES)]
    return stdev(blocks) / len(blocks) ** 0.5 if len(blocks) >= 3 else None


def rounded(value):
    """Round all numbers in a result for JSON output."""
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    return round(value, 4) if isinstance(value, float) else value
