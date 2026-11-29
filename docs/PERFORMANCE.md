# Performance targets and measurement protocol

Status: **no AirBoard benchmark has been run**. No source/inference loop exists in
Phase 0. The host inventory is not a performance result.

## Targets, not measured claims

| Metric | Initial target or policy | State |
| --- | --- | --- |
| Hand inference throughput | >=30 FPS when hardware supports the workload | Not measured |
| Steady-state software interaction latency | p95 <100 ms, capture-return -> completed paint | Not measured |
| Physical hand-to-display latency | Aim <100 ms; includes exposure/capture/display effects | Not measured |
| Gesture activation | Explicit 60/100/180 ms entry gates plus processing; report separately | Designed |
| Stale observation cutoff | 150 ms plus next UI watchdog tick (target <=25 ms overhead) | Designed, untested |
| Transport bounds | One pending frame; 64 ordered packets; one preview; one pending config | Designed, untested |
| Shutdown | Cooperative 2 s deadline then owned worker termination if needed | Designed, untested |
| Constant-workload memory | No unbounded growth; investigate >10% RSS increase after warmup over 60 min | Not measured |

The palm's 180 ms intentional entry gate is longer than the steady-state latency
target. Do not hide it in average latency or claim every activation is <100 ms.
Capture timestamps taken after `read()` underestimate sensor-to-application delay;
physical latency needs a separate hardware measurement.

## Instrumentation

Use `perf_counter_ns` timestamps for capture return, inference begin/end, mapping/
classification/FSM end, UI receipt, command application and completed paint. Carry
frame/interaction IDs through the pipeline. Measure capture FPS, inference FPS,
render FPS, dropped frames/packets, stale rejections, queue high-water marks,
p50/p95/p99 intervals, and stage times separately. Keep metrics in bounded rolling
buffers (initially 600 samples), not one log row per frame forever.

Sample process-tree CPU and RSS (GUI + vision process) with Windows performance
counters or a reviewed benchmark-only helper. State whether CPU percent is
normalized to one core or all logical processors. Include camera backend, actual
resolution/FPS, preview state, model digest, process count, machine power mode,
Python/dependency locks and tested commit. No extra runtime telemetry dependency
is justified until the measurement need is demonstrated.

## Repeatable workload plan

1. Warm up for 10 s; collect 120 s per run, repeat three times. Begin with 640x480
   at requested 30 FPS, CPU inference, one active hand, and preview on/off variants.
2. Run a synthetic pipeline fixture to isolate algorithm/IPC/render overhead.
   It does not establish model FPS. Run a controlled local input sequence through
   the real SDK separately; identify its source and keep personal data out of Git.
3. Run camera hardware trials for real capture and observed physical latency.
   A high-speed external recording method requires separate user permission to
   record; do not collect camera footage merely to fill a benchmark table.
4. Stress 60 min with fixed document size/history and repeated draw/undo/clear
   cycles so expected document growth does not masquerade as a memory leak.
5. Stress camera loss, worker stall, queue overflow and close/reopen while measuring
   responsiveness and leaked handles/processes. Repeat camera-open checks.

Report medians across runs and per-run p95/p99; disclose outliers and exclusions.
Persist only sanitized metrics/metadata under `benchmarks/results/` when actually
generated. CI timing on shared runners is diagnostic; deterministic resource-bound
assertions are the portable gate. Hardware comparisons require like-for-like setup.

## Optimization order

Measure before tuning: stale frames and driver buffering -> unnecessary copies/
preview work -> inference resolution/model settings -> painting invalid regions/
stroke simplification -> process transport overhead. Shared memory, GPU delegates
or additional libraries need evidence and a recorded decision. Preserve gesture
safety, coordinate correctness and offline operation while optimizing.
