# WQScope

基於 eBPF 之 Linux Workqueue 排程延遲追蹤與分析系統。

## 專題目標

利用 eBPF 追蹤 Linux Workqueue 的工作入列、開始執行及完成事件，分析排隊延遲、回呼耗時及總延遲。

透過互動式模擬器預測不同工作負載與提交順序的影響，並使用真實 Linux Kernel 實驗驗證預測結果。

## 開發環境

- Ubuntu 22.04.5 LTS
- Linux Kernel 6.6.0
- C / Python
- eBPF / BCC

## 開發進度

目前處於初期開發階段。

## 參考專案

- [BCC](https://github.com/iovisor/bcc)
- [Linux Workqueue Documentation](https://docs.kernel.org/core-api/workqueue.html)
