# Phase 6 performance report

Measurements use the local Python TestClient with disposable SQLite and local document storage. They include HTTP serialization and application execution. Browser paint, an external delivery service and internet latency are outside this sample. Real provider timings are shown separately. [Raw API timings](audit-evidence/api-timings.json) · [Provider timings](audit-evidence/live-phase5/runtime/browser-provider.jsonl)

| Workload | Samples | Median | Maximum | Comparison |
| --- | ---: | ---: | ---: | --- |
| Golden workspace read | 1 | 35.9 ms | 35.9 ms | Under the 3 s local target in one API sample |
| Preview for five synthetic suppliers | 1 | 11.9 ms | 11.9 ms | Under 5 s in one API sample |
| Publication requests, including negative requests | 22 | 14.6 ms | 43.2 ms | Under 5 s in these samples |
| Simulated dispatch requests, including replay and injected failures | 11 | 30.9 ms | 98.6 ms | Under 10 s in these samples |
| Stored original download | 15 | 6.4 ms | 9.6 ms | Local package-object read and integrity check |
| Repeated 50-line workspace reads | 8 | 8.1 ms | 8.7 ms | All lines and all five invitations retained |
| Repeated 100-line workspace reads | 8 | 9.4 ms | 10.3 ms | All lines and all five invitations retained |

The 50- and 100-line fixtures completed publication and simulated dispatch, and an independently downloaded XLSX retained a 2,680-character technical specification. The workbook has default narrow unwrapped columns, so the text is retrievable but difficult to read on first open. [Defect register](PHASE_6_DEFECT_REGISTER.md#p2-improvements)

The audit established neither sustained throughput nor a service latency percentile. A synchronous database transaction currently packages and stores each batch, so a larger workload may hold a SQLite writer lock for longer. Multi-recipient external providers, sustained concurrency, browser interactivity under load and long-running soak tests remain unmeasured. Fresh unit and browser replays support the functional audit rather than a production capacity claim.
