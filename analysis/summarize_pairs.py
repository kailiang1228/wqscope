#!/usr/bin/env python3
"""Reproduce the Phase 6 paired comparison from its CSV archive."""

import argparse
import csv
import io
import re
import tarfile
from pathlib import Path
from statistics import mean, stdev


def read_runs(path):
    runs = []
    with tarfile.open(path, "r:gz") as archive:
        for item in archive.getmembers():
            name = re.fullmatch(r"results/(phase6_pos(1|10)_(\d{8}_\d{6}))\.csv", item.name)
            if not item.isfile() or not name:
                raise ValueError(f"Unexpected archive entry: {item.name}")
            run_id, pos, _ = name.groups()
            pos = int(pos)
            with io.TextIOWrapper(archive.extractfile(item), encoding="utf-8-sig", newline="") as source:
                rows = list(csv.DictReader(source))
            if len(rows) != 10:
                raise ValueError(f"{run_id}: expected 10 jobs")
            waits = []
            first_queue = int(rows[0]["queue_ns"])
            previous_queue = previous_end = first_queue
            for index, row in enumerate(rows, 1):
                expected_type = "slow" if index == pos else "fast"
                if (row["run_id"], int(row["slow_pos"]), int(row["job"]), row["job_type"]) != (
                    run_id, pos, index, expected_type
                ):
                    raise ValueError(f"{run_id}: invalid job metadata")
                q, start, end = (int(row[k]) for k in ("queue_ns", "start_ns", "end_ns"))
                if not (previous_queue <= q <= start < end and previous_end <= start):
                    raise ValueError(f"{run_id}: timestamps do not match an ordered batch")
                waits.append((start - q) / 1e6)
                previous_queue, previous_end = q, end
            fast_wait = mean(wait for index, wait in enumerate(waits, 1) if index != pos)
            runs.append((first_queue, run_id, pos, fast_wait, waits[pos - 1], (previous_end - first_queue) / 1e6))
    runs.sort()
    if len({r[1] for r in runs}) != len(runs) or [r[2] for r in runs] != [1, 10] * 10:
        raise ValueError("Expected 10 unique chronological pairs ordered pos1 then pos10")
    return list(zip(runs[::2], runs[1::2]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        pairs = read_runs(args.archive)
    except (ValueError, KeyError, TypeError, OverflowError, OSError, tarfile.TarError) as error:
        parser.error(str(error))
    print("Pair  Fast wait saved   Slow wait added    Batch change  (ms)")
    for index, (head, tail) in enumerate(pairs, 1):
        print(f"{index:>4}  {head[3] - tail[3]:>15.2f}   {tail[4] - head[4]:>15.2f}   {tail[5] - head[5]:>+13.2f}")
    print("Metric                 Head mean   Tail mean   Tail − head  (ms)")
    for field, label in [(3, "Fast jobs' mean wait"), (4, "Slow job's wait"), (5, "Batch makespan")]:
        head = mean(a[field] for a, _ in pairs)
        tail = mean(b[field] for _, b in pairs)
        print(f"{label:<22} {head:>10.2f}  {tail:>10.2f}  {tail-head:>12.2f}")
    head_avg = mean(a[3] for a, _ in pairs)
    tail_avg = mean(b[3] for _, b in pairs)
    print(f"Fast mean wait reduction: {100*(1-tail_avg/head_avg):.2f}%")
    print(f"Paired fast-wait difference sample SD: {stdev(a[3]-b[3] for a,b in pairs):.2f} ms")


if __name__ == "__main__":
    main()
