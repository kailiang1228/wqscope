#!/usr/bin/env python3
"""Compare a WQScope measurement with a simultaneous-arrival FIFO model."""

import argparse
import csv
import math
from pathlib import Path
from statistics import mean


def compare(path, fast_ms, slow_ms):
    with path.open(newline="", encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        raise ValueError("CSV has no jobs")

    run_id = rows[0]["run_id"]
    slow_pos = int(rows[0]["slow_pos"])
    if not run_id or not 1 <= slow_pos <= len(rows):
        raise ValueError("invalid run ID or slow job position")

    expected_start = 0.0
    first_queue = int(rows[0]["queue_ns"])
    previous_queue = first_queue
    previous_end = first_queue
    results = []

    for job, row in enumerate(rows, 1):
        job_type = "slow" if job == slow_pos else "fast"
        if (row["run_id"] != run_id or int(row["slow_pos"]) != slow_pos
                or int(row["job"]) != job or row["job_type"] != job_type):
            raise ValueError(f"job {job}: batch metadata or queue order does not match")

        queued, started, ended = (int(row[key]) for key in ("queue_ns", "start_ns", "end_ns"))
        if not previous_queue <= queued <= started <= ended or started < previous_end:
            raise ValueError(f"job {job}: timestamps do not match a FIFO batch")
        previous_queue, previous_end = queued, ended

        expected_callback = slow_ms if job_type == "slow" else fast_ms
        expected_end = expected_start + expected_callback
        measured_wait = (started - queued) / 1e6
        measured_callback = (ended - started) / 1e6
        measured_total = (ended - queued) / 1e6
        results.append((job, job_type, expected_start, measured_wait,
                        expected_callback, measured_callback, expected_end, measured_total))
        expected_start = expected_end

    print(f"run_id={run_id}  jobs={len(rows)}  slow_pos={slow_pos}")
    print("job type model_wait measured_wait wait_delta model_callback measured_callback model_total measured_total (ms)")
    for job, kind, pw, mw, pc, mc, pt, mt in results:
        print(f"{job:>3} {kind:>4} {pw:>10.3f} {mw:>13.3f} {mw-pw:>+10.3f}"
              f" {pc:>14.3f} {mc:>17.3f} {pt:>11.3f} {mt:>14.3f}")

    fast = [row for row in results if row[1] == "fast"]
    if fast:
        predicted_mean = mean(row[2] for row in fast)
        measured_mean = mean(row[3] for row in fast)
        print(f"fast_mean_wait_ms model={predicted_mean:.3f} measured={measured_mean:.3f}")
    print(f"batch_ms model={expected_start:.3f} measured={(previous_end - first_queue) / 1e6:.3f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Phase 5 measurement CSV")
    parser.add_argument("--fast-ms", type=float, default=20)
    parser.add_argument("--slow-ms", type=float, default=250)
    args = parser.parse_args()
    if not all(math.isfinite(ms) and ms > 0 for ms in (args.fast_ms, args.slow_ms)):
        parser.error("callback durations must be finite and positive")
    try:
        compare(args.csv, args.fast_ms, args.slow_ms)
    except (OSError, csv.Error, ValueError, KeyError, TypeError) as error:
        parser.error(f"{args.csv}: {error}")


if __name__ == "__main__":
    main()
