# WQScope

An eBPF workqueue latency tracing and analysis system. A controlled Linux kernel module submits the same workload in two orders to an ordered workqueue. The tracer matches enqueue, callback start and callback completion by work pointer and exports per-job measurements as CSV.

[繁體中文](README.md)

## How it works

Linux workqueues let drivers defer callbacks to kernel worker threads, where the callbacks can sleep. For example, an interrupt handler can acknowledge the interrupt and queue work for later processing. This project triggers a controlled workload when the demo module loads.

1. [`kernel/wq_demo.c`](kernel/wq_demo.c) initializes one `work_struct` per job and submits it with `queue_work()`. The ordered queue runs at most one callback at a time. Each callback uses `msleep()` to create its configured duration.
2. [`tracer/wqtrace.py`](tracer/wqtrace.py) attaches eBPF programs to the enqueue, execute-start and execute-end tracepoints via BCC. It filters the queue by name at enqueue and uses the work pointer as the key for all three timestamps in a BPF map.
3. The end probe sends completed records to Python through a perf buffer. Python checks event counts and losses before exporting per-job wall-clock durations. The offline dashboard plots the CSV alongside the FIFO model.

## Results

Ubuntu 22.04.5 VM, Linux 6.6.0, BCC 0.18.0. Each trial used nine 20 ms fast jobs and one 250 ms slow job. Ten pairs were collected, each running head-first placement before tail placement.

| Metric | Slow job first | Slow job last |
| --- | ---: | ---: |
| Mean queue wait of the nine fast jobs | 347.46 ms | 93.77 ms |
| Queue wait of the slow job | 0.15 ms | 213.61 ms |
| Batch completion time | 462.49 ms | 470.32 ms |

Mean fast-job wait decreased by 73.0% under this workload. The sample standard deviation of the paired reduction was 6.15 ms. A fixed measurement order may introduce order effects.

## Reproduce

Open [dashboard/index.html](dashboard/index.html) in a browser for offline FIFO predictions and the 20 recorded trials. Use the [Chinese README](README.md#在-vm-重跑第-8-筆) for the exact two-terminal instructions to build the module, start the tracer and collect a new CSV. Import the CSV to compare predicted and measured timelines.

Recompute the main paired comparison:

```bash
python3 analysis/summarize_pairs.py results/phase6_runs.tar.gz
```

The model assumes simultaneous arrival, a serial workqueue and callback durations equal to their configured values. Measured queue wait is callback start minus enqueue. Measured callback duration runs from callback start to callback completion.

## References

- [Linux 6.6 workqueue documentation](https://www.kernel.org/doc/html/v6.6/core-api/workqueue.html)
- [Linux 6.6 workqueue tracepoints](https://github.com/torvalds/linux/blob/v6.6/include/trace/events/workqueue.h)
- [BCC](https://github.com/iovisor/bcc)
