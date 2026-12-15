#!/usr/bin/env python3
"""Trace one batch from the WQScope ordered workqueue module."""

import argparse
import csv
import sys
import time


BPF_SOURCE = r"""
enum stat_id {
    QUEUED, STARTED, ENDED, DUPLICATE, INVALID, MAP_ERROR, SUBMIT_ERROR, STAT_COUNT
};

struct timing {
    u64 queue_ns;
    u64 start_ns;
    u64 end_ns;
};

BPF_HASH(active, u64, struct timing, 128);
BPF_ARRAY(stats, u64, STAT_COUNT);
BPF_PERF_OUTPUT(samples);

static __always_inline void count_stat(int id)
{
    u64 *value = stats.lookup(&id);
    if (value)
        __sync_fetch_and_add(value, 1);
}

TRACEPOINT_PROBE(workqueue, workqueue_queue_work)
{
    const char target[] = "wqscope_demo";
    char name[sizeof(target)] = {};
    u32 location = args->data_loc_workqueue;
    u32 offset = location & 0xffff;

    if ((location >> 16) != sizeof(target))
        return 0;
    if (bpf_probe_read_str(name, sizeof(name), (const char *)args + offset) != sizeof(name))
        return 0;

#pragma unroll
    for (int i = 0; i < sizeof(name); i++) {
        if (name[i] != target[i])
            return 0;
    }

    u64 work = (u64)args->work;
    struct timing sample = {.queue_ns = bpf_ktime_get_ns()};
    count_stat(QUEUED);
    if (active.lookup(&work)) {
        count_stat(DUPLICATE);
        return 0;
    }
    if (active.update(&work, &sample))
        count_stat(MAP_ERROR);
    return 0;
}

TRACEPOINT_PROBE(workqueue, workqueue_execute_start)
{
    u64 work = (u64)args->work;
    struct timing *sample = active.lookup(&work);
    if (!sample)
        return 0;
    if (sample->start_ns) {
        count_stat(INVALID);
        return 0;
    }
    sample->start_ns = bpf_ktime_get_ns();
    count_stat(STARTED);
    return 0;
}

TRACEPOINT_PROBE(workqueue, workqueue_execute_end)
{
    u64 work = (u64)args->work;
    struct timing *sample = active.lookup(&work);
    if (!sample)
        return 0;

    struct timing result = {
        .queue_ns = sample->queue_ns,
        .start_ns = sample->start_ns,
        .end_ns = bpf_ktime_get_ns(),
    };
    count_stat(ENDED);
    if (active.delete(&work))
        count_stat(MAP_ERROR);
    if (!result.start_ns || result.start_ns < result.queue_ns || result.end_ns < result.start_ns) {
        count_stat(INVALID);
        return 0;
    }
    if (samples.perf_submit(args, &result, sizeof(result)))
        count_stat(SUBMIT_ERROR);
    return 0;
}
"""

STAT_NAMES = ("queued", "started", "ended", "duplicate", "invalid", "map_error", "submit_error")
TIMING_COLUMNS = ("job", "queue_ns", "start_ns", "end_ns", "wait_ms", "callback_ms", "total_ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, required=True, choices=range(1, 11))
    parser.add_argument("--timeout", type=int, default=120, metavar="SECONDS")
    parser.add_argument("--csv", action="store_true", help="write a verified batch as CSV to stdout")
    parser.add_argument("--run-id", help="identifier to include in the CSV")
    parser.add_argument("--slow-pos", type=int, help="1-based slow job position for the CSV")
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error("--timeout must be at least one second")
    if args.csv and not args.run_id:
        parser.error("--csv requires --run-id")
    if args.csv and (args.slow_pos is None or not 1 <= args.slow_pos <= args.jobs):
        parser.error("--csv requires --slow-pos between 1 and --jobs")

    from bcc import BPF

    bpf = BPF(text=BPF_SOURCE)
    samples = bpf["samples"]
    timings = []
    perf_lost = 0
    status = sys.stderr if args.csv else sys.stdout

    def receive(_cpu, data, _size):
        event = bpf["samples"].event(data)
        timings.append((event.queue_ns, event.start_ns, event.end_ns))

    def record_loss(count):
        nonlocal perf_lost
        perf_lost += count

    samples.open_perf_buffer(receive, lost_cb=record_loss)
    print(f"READY queue=wqscope_demo expected={args.jobs} timeout={args.timeout}s", file=status, flush=True)
    deadline = time.monotonic() + args.timeout
    try:
        while len(timings) < args.jobs and time.monotonic() < deadline:
            bpf.perf_buffer_poll(timeout=100)
    except KeyboardInterrupt:
        print("INTERRUPTED", file=status)

    stats = bpf["stats"]
    counts = {name: stats[index].value for index, name in enumerate(STAT_NAMES)}
    unfinished = sum(1 for _ in bpf["active"])

    complete = all(counts[name] == args.jobs for name in STAT_NAMES[:3])
    clean = not (any(counts[name] for name in STAT_NAMES[3:]) or perf_lost or unfinished)
    passed = complete and clean and len(timings) == args.jobs

    rows = []
    for job, (queued, started, ended) in enumerate(sorted(timings), 1):
        rows.append((job, queued, started, ended, f"{(started - queued) / 1e6:.6f}",
                     f"{(ended - started) / 1e6:.6f}", f"{(ended - queued) / 1e6:.6f}"))

    if args.csv:
        if passed:
            writer = csv.writer(sys.stdout, lineterminator="\n")
            writer.writerow(("run_id", "slow_pos", "job_type", *TIMING_COLUMNS))
            for row in rows:
                job_type = "slow" if row[0] == args.slow_pos else "fast"
                writer.writerow((args.run_id, args.slow_pos, job_type, *row))
    else:
        print(*TIMING_COLUMNS)
        for row in rows:
            print(*row)

    counters = " ".join(f"{name}={value}" for name, value in counts.items())
    print(f"{'PASS' if passed else 'FAIL'} expected={args.jobs} received={len(timings)} "
          f"unfinished={unfinished} perf_lost={perf_lost} {counters}", file=status)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
