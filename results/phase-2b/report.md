# Phase 2B network validation

The transport and two independent executables were tested on one macOS arm64 host using loopback TCP and mutual TLS. No second physical machine was available. Cross-hardware floating point reproducibility, WAN throughput, NAT traversal and deployment across real networks remain unmeasured.

The reference case uses the Phase 2A 32³-particle, 64³-mesh checkpoint and its 20-step schedule. At each step tests/remote_pm.py compares epoch, IDs, mass, minimum-image displacement, canonical momentum and all populated power shells with the serial integrator. Limits are 1e−10 for x/p, 1e−9 for relative shell power and 1e−12 for relative deposited mass. The original Phase 2A process-kill and normal regressions were rerun separately. See loopback.json (one row of errors per step) and phase2a-regression.txt.

The impairment suite uses two steps with 8³ particles and a 16³ mesh. A wrapper adds 15 ms per outbound message and paces one worker's outbound stream in 16 KiB blocks at 4 MiB/s. Other runs close the connection, stall transmission for two seconds against a 0.5-second inactivity lease, resend an accepted reply, or delay a task long enough to exercise heartbeat. These are controlled impairments on real TLS sockets, not measurements of physical link bandwidth. A duplicate is presented during the next lease and rejected by identity/nonce. Revocation closes that socket; further late traffic cannot enter the acceptance path. A separate CLI integration checks checkpoint persistence, two named clients and SQLite row count. The replay test reopens SQLite in a fresh coordinator object and reproduces a full step using eight accepted results with no connected workers.

Timing columns are sums across workers, so they can overlap in wall time. compute_worker_seconds measures the authenticated worker's timed kernel call including input-state construction, excluding result serialization. transport_and_wait_worker_seconds measures accepted lease round-trip minus reported compute and includes framing, TLS, scheduling, waiting and packing/unpacking on the worker. Coordinator task encoding before dispatch and SQLite commits are outside that window. reduce_fft_seconds measures both coordinator reductions and FFT solves. Successful/failed application bytes count the protocol frames and exclude TCP/TLS overhead. Failed lease time and partial bytes appear separately. These telemetry values are unsuitable for contribution accounting.

Field reuse was tested separately by retaining both end-of-step meshes on the Phase 2A path and skipping the next starting solve. The last kick updates momentum while leaving positions fixed. At identical configuration, ID ordering, masses, positions, reduction order and interlacing offsets the final x and p were bitwise equal to the network baseline. This saves 19 of 40 two-grid solves in this 20-step trajectory; the network default still recomputes them. A future cache must invalidate on changed position/mass/config or an incompatible restart.

Tests: python -m tests.remote_pm, python -m tests.remote_cli and python -m tests.distributed_pm. Two-host instructions and the language-independent frame contract are in docs/remote-pm.md.

|Loopback case|Accepted bytes sent + received|Worker compute (s)|Other accepted lease time (s)|Failed lease time (s)|Reassignments|Maximum x/p/P error|
|---|---:|---:|---:|---:|---:|---:|
|normal|1593945194|2.9734|2.8342|0.0000|0|0|
|limited|2500919|0.0074|0.2517|0.0000|0|0|
|disconnect|2500922|0.0066|0.0080|0.0010|1|0|
|stall|2500919|0.0096|0.0120|0.5013|1|0|
|duplicate|2500919|0.0090|0.0116|0.0003|1|0|
|heartbeat|2501214|0.0242|2.4304|0.0000|0|0|
