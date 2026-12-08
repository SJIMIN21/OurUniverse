# Remote PM v1 · Coordinator and Worker contract

These commands run from the project root with its Python dependencies installed. Use a reachable Coordinator DNS name, a server certificate with that name in its SAN and serverAuth usage, and two distinct clientAuth certificates whose CNs match the allowed worker names. Provision keys on their respective hosts and trust the issuing CA. tests/remote_pm.py generates disposable localhost identities for integration tests.

Coordinator:

```sh
python -m distributed.remote --input results/phase-2a/run/initial.h5 \
  --output run/state.h5 --db accepted.sqlite --bind 0.0.0.0 --port 7443 \
  --cert server.pem --key server.key --ca ca.pem --workers alpha beta --timeout 30
```

Worker alpha (use beta's credentials on the second host):

```sh
python -m distributed.remote_worker --host coordinator.example.org --port 7443 \
  --cert alpha.pem --key alpha.key --ca ca.pem
```

## Wire format for independent implementations

Use TCP with mutual TLS ≥1.2, server hostname verification and a Coordinator allowlist of authenticated client CNs. One connection per worker. Every message starts with a big-endian uint32 payload byte count (maximum 96 MiB). Within that payload a second big-endian uint32 gives the UTF-8 JSON header length (maximum 16 KiB). The header is a three-element list [1, metadata object, array descriptor list]. Each descriptor is [dtype, shape]. Append C-order contiguous arrays in descriptor order with explicit little-endian float64 (“<f8”) or uint64 (“<u8”). Shapes have one to four positive dimensions. Reject length mismatches, unknown dtype and trailing bytes. The task digest covers the exact payload including its inner header length. A receiver hashes the received bytes without reserializing the JSON.

|Direction|Message|Content|
|---|---|---|
|W→C|register|Metadata {"type":"register"}, zero arrays. Identity comes from TLS.|
|C→W|lease|Metadata type, id (SHA-256 hex) and lease (random 128-bit hex); followed by the task frame.|
|C→W|task frame|Metadata engine, stage, config, a, step, kick, drift, end. Arrays x[N,3], p[N,3], ids[N], mass[N]. Drift and finish also carry two float64 force arrays [3,mesh³].|
|W→C|heartbeat|Echo id and lease, type heartbeat and no arrays, approximately once per second during long computation.|
|W→C|result|Echo id and lease, type result, compute_seconds. Deposition returns two [mesh,mesh,mesh] arrays. Drift and finish return x,p,ids,mass.|
|C→W|done|Clean completion; zero arrays.|

The task stages are deposit-start, drift, deposit-end and finish. The force field carries the same physical scaling as engine.mesh. Positions use Mpc/h, time H₀⁻¹ and canonical p=a² dx/dt. Mesh cap 96 per side. Coordinator validates returned shape, ID, mass, finite values and range. Authenticated participant results still require independent scientific verification for a future public network.

## Lease, restart and consumer semantics

A lease is bound to its socket, nonce and immutable task id. The inactivity timeout applies to receipt of a complete frame; the absolute reply deadline is four times the configured timeout. Choose a timeout longer than one result transfer and heartbeat interval. A failed connection is removed, and the missing task gets a fresh nonce on the surviving worker. SQLite commits the accepted task ID (primary key), authenticated worker name, accepting lease and result frame together. Replaying identical input reads the stored result. On coordinator restart reconnect two workers and pass the last atomically saved checkpoint (or original input) and the same database. Outstanding leases from the prior process are invalid. If both workers leave, the run stops for restart. The SQLite cache stores full result blobs and grows with accepted work.

The integration surface for Claude is the checkpoint v2 plus this task protocol. The user portal can consume the last completed checkpoint through its existing exporter. An accepted task in this database is a scheduler acceptance record; credit issuance requires the future verification layer.
