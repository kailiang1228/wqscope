# WQScope

基於 eBPF 的 Linux Workqueue 排程延遲追蹤與分析系統。以自製核心模組控制提交順序，在 ordered workqueue 中比較一筆慢工作的擺放位置。追蹤器以工作指標配對入列、開始與結束事件，輸出逐筆 CSV。

[English](README.en.md)

## Workqueue 與量測原理

驅動程式可以把適合延後處理的工作交給 Workqueue。例如，中斷處理函式可先確認中斷並提交工作，再由核心的 `kworker` 於可睡眠的執行環境執行回呼。WQScope 用 `insmod` 觸發受控負載，讓每輪都能精確控制工作筆數與提交順序。

1. [`kernel/wq_demo.c`](kernel/wq_demo.c) 為每筆工作初始化一個 `work_struct`，用 `queue_work()` 逐筆提交到 `wqscope_demo`。`alloc_ordered_workqueue()` 保證這條佇列同時最多執行一筆。回呼用 `msleep()` 模擬不同耗時，包含睡眠的經過時間會計入回呼耗時。
2. [`tracer/wqtrace.py`](tracer/wqtrace.py) 用 BCC 掛上三個 workqueue tracepoint。入列時篩選佇列名稱，用工作指標在 BPF map 建立時間記錄。開始與結束時用同一個指標找回該筆記錄，透過 `bpf_ktime_get_ns()` 取時間。
3. 回呼結束後，eBPF 把完整時間戳透過 perf buffer 送給 Python。Python 驗證筆數與遺失狀態，再計算入列至開始、開始至結束、入列至結束三段時間。網頁用 CSV 顯示這三個事件，並提供 FIFO 模型對照。

## 實測結果

在 Ubuntu 22.04.5 VM、Linux 6.6.0 與 BCC 0.18.0 上，每輪提交九筆 20 ms 快工作與一筆 250 ms 慢工作。每對固定先量置前，再量置尾，共十對、二百筆工作。

| 指標 | 置前 | 置尾 |
| --- | ---: | ---: |
| 快工作平均排隊等待 | 347.46 ms | 93.77 ms |
| 慢工作自身等待 | 0.15 ms | 213.61 ms |
| 整批完成時間 | 462.49 ms | 470.32 ms |

快工作平均等待下降 73.0%。每對少等時間的樣本標準差為 6.15 ms。這組比較的適用範圍是受控的依序佇列，且工作允許重新排序。固定量測先後可能帶入順序效應。

## 直接看 DEMO

用瀏覽器開啟 [dashboard/index.html](dashboard/index.html)。選擇慢工作的位置即可查看 FIFO 預測；選置前或置尾可查看內建的 20 輪實測。匯入追蹤器輸出的 CSV，可並排對照新情境的理論與實測時間軸。

## 在 VM 重跑第 8 筆

需求為對應運行核心的 headers、Kbuild、BCC 的 Python 綁定，以及載入核心模組和 eBPF 的權限。以下命令從專案根目錄執行。

```bash
uname -r
/usr/bin/python3 -c 'from bcc import BPF'
make -C "/lib/modules/$(uname -r)/build" M="$PWD/kernel" modules
mkdir -p results
```

終端 A 啟動追蹤，使用新的實驗 ID。

```bash
run_id="demo_pos8_$(date +%Y%m%d_%H%M%S)"
out="results/${run_id}.csv"
sudo /usr/bin/python3 -u tracer/wqtrace.py --jobs 10 --csv \
  --run-id "$run_id" --slow-pos 8 > "$out.tmp" &&
mv -- "$out.tmp" "$out"
```

終端 B 在 A 顯示 `READY` 後載入。模組初始化時提交本輪工作，等佇列排空再返回。若前一輪仍載著 `wq_demo`，先在 B 執行 `sudo rmmod wq_demo`，再開始新一輪。

```bash
sudo insmod ./kernel/wq_demo.ko jobs=10 slow_pos=8
```

A 顯示 `PASS` 後確認結果，把 CSV 匯入展示頁。保存本輪資料後，在 B 卸載模組。

```bash
python3 analysis/compare_fifo.py "$out"
```

```bash
sudo rmmod wq_demo
```

## 重算正式比較

```bash
python3 analysis/summarize_pairs.py results/phase6_runs.tar.gz
```

等待、回呼、總延遲分別由 T₁−T₀、T₂−T₁、T₂−T₀ 算出。整批耗時從該輪第一筆入列算到最後一筆回呼結束。回呼的設定耗時和實際耗時都保留各自的用途：前者輸入理想模型，後者用實測時間戳計算。

## 參考

- [Linux Workqueue 文件](https://www.kernel.org/doc/html/v6.6/core-api/workqueue.html)
- [Linux v6.6 Workqueue tracepoints](https://github.com/torvalds/linux/blob/v6.6/include/trace/events/workqueue.h)
- [BCC](https://github.com/iovisor/bcc)
